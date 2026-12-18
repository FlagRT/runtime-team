"""torchrun: compare both reduced rank gradients and updates to a CPU global batch."""
import argparse
from copy import deepcopy
from datetime import timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import sys

import torch
import torch.distributed as dist

from deepfm_train import bind_runtime_device
from tabular_case import DLRM, ESMM, PLE, samples


def fingerprint(params):
    flat = torch.cat([p.detach().cpu().flatten() for p in params]).contiguous()
    return hashlib.sha256(bytes(flat.view(torch.uint8).tolist())).hexdigest()


def run(args):
    rank = int(os.environ["RANK"])
    if int(os.environ["WORLD_SIZE"]) != 2 or int(os.environ["LOCAL_RANK"]) != rank or rank not in (0, 1):
        raise ValueError("two local workers required")
    if args.steps < 1 or args.batch < 4 or args.batch % 2:
        raise ValueError("positive step count and even global batch >= 4 required")
    torch.set_num_threads(1)
    torch.manual_seed(1203)
    routes = {"cpu": "gloo", "ascend": "hccl", "kunlun": "flagcx", "ppu": "nccl"}
    backend = args.collective or routes[args.platform]
    # The P800 image dispatches the nccl API to XCCL. Request this control
    # explicitly: never silently retry a failed FlagCX run on another backend.
    if backend != routes[args.platform] and (args.platform, backend) not in {
        ("ascend", "flagcx"), ("kunlun", "nccl")
    }:
        raise ValueError("unsupported platform / collective pair")
    if args.platform == "cpu":
        device, chip = torch.device("cpu"), "CPU"
    else:
        sys.path.insert(0, str(args.runtime_root.resolve()))
        import runtime
        device = bind_runtime_device(runtime, args.platform, rank)
        if runtime.device_count() != 2:
            raise ValueError("isolate the selected pair before launching")
        vendor = getattr(torch, device.type)
        chip = vendor.get_device_name(rank)
        if args.platform == "kunlun" and backend == "nccl":
            from p800_pair import checked_chip
            chip = checked_chip(vendor)
        if args.platform == "ascend":
            torch.npu.matmul.allow_hf32 = False
            if backend == "flagcx":
                import flagcx  # register the locked c10d extension
    rows = list(samples(args.model, args.data, args.steps * args.batch))
    if len(rows) != args.steps * args.batch:
        raise ValueError("not enough real training examples")
    x, y = (torch.tensor(seq, dtype=torch.float32) for seq in zip(*rows))
    xdev, ydev = x.to(device), y.to(device)
    ref = {"ple": PLE, "esmm": ESMM, "dlrm": DLRM}[args.model]()
    model = deepcopy(ref).to(device)
    held=None
    if args.held_data:
        from tabular_validation import held_rows, evaluate
        vx,vy=held_rows(args.model,args.held_data,rows,args.held_rows)
        initial_metrics,_=evaluate(model,args.model,vx,vy,device)
    lr = {"ple": .01, "esmm": .001, "dlrm": .1}[args.model]
    optim = torch.optim.Adam if args.model == "esmm" else torch.optim.SGD
    opt, refopt = [optim(m.parameters(), lr=lr, foreach=False) for m in (model, ref)]
    initial = fingerprint(model.parameters())
    gmax = pmax = 0.
    norms, losses = [], []
    dist.init_process_group(backend, timeout=timedelta(seconds=45))
    try:
        for i in range(args.steps):
            start = i * args.batch
            whole = slice(start, start + args.batch)
            local = slice(start + rank * args.batch // 2, start + (rank + 1) * args.batch // 2)
            opt.zero_grad(set_to_none=True)
            refopt.zero_grad(set_to_none=True)
            loss = model.loss(xdev[local], ydev[local])
            loss.backward()
            ref.loss(x[whole], y[whole]).backward()
            params = list(model.parameters())
            packed = torch.cat([p.grad.reshape(-1) for p in params])
            if device.type != "cpu":
                vendor.synchronize()
            dist.all_reduce(packed)
            if device.type != "cpu":
                vendor.synchronize()
            packed.div_(2)
            host = packed.detach().cpu()
            expect = torch.cat([p.grad.flatten() for p in ref.parameters()])
            torch.testing.assert_close(host, expect, atol=3e-4, rtol=1e-3)
            norms.append(float(host.norm()))
            gmax = max(gmax, float((host - expect).abs().max()))
            for p, grad in zip(params, packed.split([p.numel() for p in params])):
                p.grad.copy_(grad.view_as(p))
            opt.step()
            refopt.step()
            values = torch.cat([p.detach().cpu().flatten() for p in params])
            expected_values = torch.cat([p.detach().flatten() for p in ref.parameters()])
            torch.testing.assert_close(values, expected_values, atol=3e-4, rtol=1e-3)
            pmax = max(pmax, float((values - expected_values).abs().max()))
            losses.append(float(loss.detach().cpu()))
        final = fingerprint(model.parameters())
        if args.held_data:
            dev_metrics,pdev=evaluate(model,args.model,vx,vy,device)
            cpu_metrics,pcpu=evaluate(ref,args.model,vx,vy,torch.device("cpu"))
            torch.testing.assert_close(pdev,pcpu,atol=3e-4,rtol=1e-3)
            held=dict(rows=len(vx),initial=initial_metrics,final=dev_metrics,cpu_global_batch=cpu_metrics,
                      max_prediction_error=float((pdev-pcpu).abs().max()))
        if initial == final or not all(map(math.isfinite, losses + norms)):
            raise AssertionError("invalid loss/gradient or unchanged model")
    finally:
        dist.destroy_process_group()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.save_final and rank == 0:
        with (args.out/"final.pt").open("xb") as f:
            torch.save(values, f)
    with (args.out / f"rank-{rank}.json").open("x") as f:
        json.dump(dict(model=args.model, platform=args.platform, chip=chip, backend=backend,
                       rank=rank, samples=len(rows), steps=args.steps, batch=args.batch, torch=str(torch.__version__),
                       label_totals=y.sum(0).tolist(), recipe={"optimizer":optim.__name__, "learning_rate":lr, "warmup":0, "scheduler":"constant",
                               "early_stop":False, "weight_decay":0, "grad_clip":None},
                       scope="bounded communication qualification; not paper accuracy or convergence",
                       max_gradient_error=gmax, max_parameter_error=pmax, max_grad_norm=max(norms),
                       first_local_loss=losses[0], last_local_loss=losses[-1],
                       initial_sha256=initial, final_sha256=final, held_out=held, closed=True), f)


def summary(out):
    a, b = [json.loads((out / f"rank-{i}.json").read_text()) for i in (0, 1)]
    if ([a["rank"], b["rank"]] != [0, 1] or not all(r["closed"] for r in (a, b)) or
        not all(a[k] == b[k] for k in ("model", "platform", "chip", "backend", "steps", "batch", "samples",
                                        "recipe", "initial_sha256", "final_sha256")) or
        a["initial_sha256"] == a["final_sha256"] or a.get("held_out")!=b.get("held_out")):
        raise ValueError("rank receipts do not agree")
    return {**{k: a[k] for k in ("model", "platform", "chip", "backend", "steps", "batch", "samples",
                                  "torch", "scope", "recipe", "final_sha256")},
            **({"held_out":a["held_out"]} if a.get("held_out") else {}),
            "max_gradient_error":max(a["max_gradient_error"], b["max_gradient_error"]),
            "max_parameter_error":max(a["max_parameter_error"], b["max_parameter_error"]),
            "ranks":2, "closed":True}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run")
    r.add_argument("--model", choices=("ple", "esmm", "dlrm"), required=True)
    r.add_argument("--platform", choices=("cpu", "ascend", "kunlun", "ppu"), required=True)
    r.add_argument("--collective", choices=("hccl", "flagcx", "nccl", "gloo"))
    r.add_argument("--runtime-root", type=Path, default=Path("dev/device-context/prototype"))
    r.add_argument("--data", type=Path, required=True)
    r.add_argument("--steps", type=int, default=50)
    r.add_argument("--batch", type=int, default=32)
    r.add_argument("--save-final", action="store_true", help="private cross-run numerical comparison")
    r.add_argument("--held-data",type=Path,help="Census archive (test split), separate Ali-CCP test CSV or held-out Criteo rows")
    r.add_argument("--held-rows",type=int,default=8192)
    for sp in (r, sub.add_parser("verify")):
        sp.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.action == "run":
        run(a)
    else:
        print(json.dumps(summary(a.out), indent=2))
