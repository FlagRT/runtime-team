"""ESMM / DLRM single-device comparisons using the team's unmodified training modules."""
import argparse
import csv
import json
import math
import random
import sys
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from importlib import metadata
from itertools import islice
from pathlib import Path
from time import perf_counter

import torch
from torch import nn
from torch.nn import functional as F

import flagrt_adapter as fa

# The image runner can mount these two read-only files beside this example.
here = Path(__file__).resolve().parent
shared = here.parent.parent / "communication" / "training"
if not (here / "tabular_case.py").is_file() and shared.is_dir():
    sys.path.insert(0, str(shared))
from tabular_case import DLRM, ESMM, samples
from tabular_validation import auc

ALI_SMALL = "71ff8163daf53d67b3d5a5f62cef739af285d336efc026578d949fa732597bb8"


def rows(name, path):
    if name == "dlrm":
        with path.open() as stream:
            reader = csv.reader(stream)
            header = next(reader, [])
            if header and header[0] == "label":
                if header != ["label"] + [f"I{i}" for i in range(1, 14)] + [f"C{i}" for i in range(1, 27)]:
                    raise ValueError("unexpected Criteo header")
                for row in reader:
                    if len(row) != 40 or row[0] not in ("0", "1"):
                        raise ValueError("invalid Criteo row")
                    dense = [math.log1p(max(0., float(v or 0))) for v in row[1:14]]
                    fields = [int(v, 16) % 255 + 1 if v else 0 for v in row[14:]]
                    yield dense + fields, [float(row[0])]
                return
    yield from samples(name, path, None)


def split(name, path, held, count, queries):
    stream = rows(name, path)
    if (name == "esmm" and held is None and path.stat().st_size == 95255
            and sha256(path.read_bytes()).hexdigest() == ALI_SMALL):
        # The ten-row extract groups the only two clicks near the start.
        data = list(stream)
        stream = iter(random.Random(1203).sample(data, len(data)))
    train = list(islice(stream, count))
    seen = {tuple(x) for x, _ in train}
    held_stream = rows(name, held) if held else stream
    valid = list(islice((row for row in held_stream if tuple(row[0]) not in seen), queries))
    if len(train) != count or len(valid) != queries:
        raise ValueError("insufficient distinct train/validation examples")
    return tuple(torch.tensor(v, dtype=torch.float32) for part in (train, valid) for v in zip(*part))


class Task(nn.Module):
    """Expose ESMM's two functional sigmoids at the loss boundary, not globally."""
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.net = ESMM() if name == "esmm" else DLRM()
        if name == "esmm":
            self.sigmoid = nn.Sigmoid()

    def forward(self, x, y=None, *, original=False):
        if y is not None and (original or self.name == "dlrm"):
            return self.net.loss(x, y)
        if self.name == "dlrm":
            return self.net(x).sigmoid().unsqueeze(1)
        ctr, cvr = self.net(x)
        sigmoid = torch.sigmoid if original else self.sigmoid
        click = sigmoid(ctr)
        joint = click * sigmoid(cvr)
        if y is None:
            return torch.stack((click, joint), dim=1)
        return (F.binary_cross_entropy_with_logits(ctr, y[:, 0])
                + F.binary_cross_entropy(joint.clamp(1e-7, 1 - 1e-7), y[:, 1]))


def trial_config(model, batch, identity, library):
    """Qualify pairs on a separate real batch. Local to this model and process."""
    observed = {}
    def capture(m, args, out):
        op = "relu" if type(m) is nn.ReLU else "sigmoid"
        record = [args[0].detach().clone()]
        observed.setdefault(op, []).append(record)
        out.register_hook(lambda dy: record.append(dy.detach().clone()))

    probe = deepcopy(model)
    hooks = [m.register_forward_hook(capture) for m in probe.modules()
             if type(m) in (nn.ReLU, nn.Sigmoid) and not getattr(m, "inplace", False)]
    try:
        probe(*batch).backward()
    finally:
        for h in hooks:
            h.remove()
    if set(observed) != ({"relu", "sigmoid"} if model.name == "esmm" else {"relu"}):
        raise RuntimeError("unexpected activation inventory")
    entries, reasons, rules = {}, {}, []
    for op, values in observed.items():
        try:
            fn = fa.paired_activation(op, library)
        except ValueError:
            reasons[op] = "missing_pair"
            continue
        for x, dy in values:
            x.requires_grad_(True)
            y = fn(x)
            ref = getattr(torch, op)(x)
            dx = torch.autograd.grad(y, x, dy)[0]
            expected = torch.autograd.grad(ref, x, dy)[0]
            try:
                torch.testing.assert_close(y, ref)
                torch.testing.assert_close(dx, expected)
            except AssertionError:
                reasons[op] = "mismatch"
                break
        else:
            entries[op] = fn
            widths = [x.shape[-1] for x, _ in values]
            rules.append(fa.Capability(identity, op, (torch.float32,), (values[0][0].ndim,),
                                       (min(widths), max(widths)), max(x.numel() for x, _ in values),
                                       backward=True, prefer_native=True))
    name = "aten_pair_control" if identity.backend == "cpu" else "flag_gems_pair"
    provider = fa.Provider(name, "unified", identity.provider_version, entries)
    return fa.Config(identity.chip, identity.image, tuple(rules), name, providers=(provider,),
                     opt_in=tuple(entries)), reasons


def measure(initial, data, batch, runtime, config):
    model = deepcopy(initial)
    original = config is None
    x, y, vx, vy = data
    esmm = model.name == "esmm"
    opt = (torch.optim.Adam if esmm else torch.optim.SGD)(
        model.parameters(), lr=.001 if esmm else .1, foreach=False)

    def scope(phase):
        return nullcontext() if original else fa.attach(model, runtime=runtime, phase=phase, config=config)

    def stamp():
        if runtime is not None:
            runtime.synchronize(0)
        return perf_counter()

    losses = []
    model.train()
    with scope("train") as tr:
        start = stamp()
        for bx, by in zip(x.split(batch), y.split(batch)):
            opt.zero_grad(set_to_none=True)
            loss = model(bx, by, original=original)
            loss.backward()
            opt.step()
            losses.append(loss.detach())
        train_ms = (stamp() - start) * 1000 / len(losses)
    model.eval()
    with torch.inference_mode(), scope("inference") as inf:
        start = stamp()
        pred = torch.cat([model(b, original=original) for b in vx.split(batch)])
        infer_ms = (stamp() - start) * 1000 / len(vx)
    if pred.shape != vy.shape or any("forward" in vars(m) for m in model.modules()):
        raise RuntimeError("prediction shape or binding restoration failed")
    traces = dict(loss=torch.stack(losses).cpu(), predictions=pred.cpu(),
                  final_grad=torch.cat([p.grad.flatten() for p in model.parameters()]).cpu(),
                  update=torch.cat([(p.detach() - p0.detach()).flatten()
                                    for p, p0 in zip(model.parameters(), initial.parameters())]).cpu())
    if not all(torch.isfinite(t).all() for t in traces.values()) or not traces["update"].any():
        raise RuntimeError("nonfinite values or no update")
    metrics = {}
    for i, label in enumerate(("click", "joint_purchase") if esmm else ("click",)):
        target = vy[:, i].cpu().tolist()
        metrics[label] = dict(positives=int(sum(target)), auc=(
            auc(target, traces["predictions"][:, i].tolist()) if len(set(target)) == 2 else None))
    return traces, dict(loss=traces["loss"].tolist(), metrics=metrics, train_ms=train_ms,
                        inference_ms=infer_ms, train=tr.report() if tr else None,
                        inference=inf.report() if inf else None)


def compare(args):
    if min(args.steps, args.queries, args.batch) < 1 or args.queries % args.batch:
        raise ValueError("positive sizes and full evaluation batches required")
    allowed = ("0.5.0", "0.6.0", "0.7.0") if args.device == "cpu" else ("0.5.0",)
    if fa.__version__ not in allowed:
        raise RuntimeError(f"{args.device} requires the isolated build: {allowed}")
    torch.set_num_threads(1)
    torch.manual_seed(1203)
    runtime, device = None, "cpu"
    info = dict(backend="cpu", chip="cpu", device="cpu", image_id="local")
    version = str(torch.__version__)
    if args.device != "cpu":
        if not args.host_info or not args.image_id:
            raise ValueError("use the host launcher with an isolated device")
        if __package__:
            from .qwen_t2ranking import select_device
        else:
            from qwen_t2ranking import select_device
        runtime, info = select_device(args)
        device = info["device"] + ":0"
        stack = next(s["env"] for s in fa.load_matrix()["stacks"]
                     if s["name"] == "kunlun-operator-runtime/v2")
        version = metadata.version("flag_gems")
        if (info["chip"] != "P800" or info["image_id"] != stack["image_id"]
                or str(torch.__version__) != stack["torch"] or version != stack["flag_gems"]
                or info["device_context"] != "0.4.0"):
            raise RuntimeError("unexpected P800 environment")
    identity = fa.Stack(args.device, info["device"], info["chip"], info["image_id"],
                        str(torch.__version__), version)
    data = tuple(v.to(device) for v in split(args.model, args.data, args.held_data,
                                             args.steps * args.batch, args.queries))
    initial = Task(args.model).to(device)
    report = dict(model=args.model, device=info, adapter=fa.__version__, torch=str(torch.__version__),
                  provider_version=version, steps=args.steps, batch=args.batch, queries=args.queries,
                  runs={}, skipped={}, status="native_only")
    ref, report["runs"]["bare"] = measure(initial, data, args.batch, runtime, None)
    def check(route, cfg):
        actual, row = measure(initial, data, args.batch, runtime, cfg)
        row["max_abs"] = {}
        for key, value in actual.items():
            torch.testing.assert_close(value, ref[key], atol=3e-4, rtol=1e-3)
            row["max_abs"][key] = (value - ref[key]).abs().max().item()
        for phase, count in (("train", args.steps), ("inference", args.queries // args.batch)):
            session = row[phase]
            expected = {"relu": 3} if args.model == "dlrm" else {"relu": 6, "sigmoid": 2}
            if session["failed"] or session["mode"] != "runtime" or not session["enabled"]:
                raise RuntimeError("unexpected mode or failed binding")
            for op, n in expected.items():
                target = op in cfg.opt_in
                reason = "prefer_native" if any(r.op == op for r in cfg.rules) else "no_capability"
                if session["ops"].get(op) != dict(target=n*count if target else 0, errors=0,
                                                    native={} if target else {reason:n*count}):
                    raise RuntimeError(f"unexpected {phase} routing for {op}")
        report["runs"][route] = row
    check("fallback", fa.Config())
    if args.trial:
        if runtime is None:
            library = torch.ops.aten
        else:
            import flag_gems as library
        cfg, report["skipped"] = trial_config(initial, [v[:args.batch] for v in data[:2]], identity, library)
        if cfg.rules:
            check("prefer_native", replace(cfg, opt_in=()))
            check(cfg.provider, cfg)
            report["status"] = "cpu_control" if runtime is None else "trial_only"
    return report


def parser():
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--model", required=True, choices=("esmm", "dlrm"))
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--held-data", type=Path)
    p.add_argument("--device", choices=("cpu", "kunlun"), default="cpu")
    p.add_argument("--host-info", type=Path)
    p.add_argument("--image-id")
    p.add_argument("--trial", action="store_true", help="test paired calls locally; never publishes a rule")
    for key in ("batch", "steps", "queries"):
        p.add_argument("--" + key, type=int, required=True)
    p.add_argument("--out", type=Path)
    return p


if __name__ == "__main__":
    args = parser().parse_args()
    if args.out and args.out.exists():
        raise FileExistsError(args.out)
    payload = json.dumps(compare(args), allow_nan=False)
    if args.out:
        with args.out.open("x") as f:
            print(payload, file=f)
    else:
        print(payload)
