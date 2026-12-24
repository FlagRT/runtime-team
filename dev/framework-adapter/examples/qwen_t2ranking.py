"""Offline local Qwen3-Embedding/T2Ranking training, ranking and routing comparison."""
import argparse
from collections import Counter
from contextlib import nullcontext
from dataclasses import replace
from hashlib import blake2b
from importlib import metadata, util
import json
import math
import os
from pathlib import Path
import re
from statistics import median
from time import perf_counter

import pyarrow.parquet as pq
import torch
from torch.nn import functional as F
import transformers
from transformers import AutoModel, AutoTokenizer

import flagrt_adapter as fa

if __package__:
    from .adapter_policy import configure
else:
    from adapter_policy import configure


DEVICES = {"cpu": "cpu", "ascend": "npu", "kunlun": "cuda", "ppu": "cuda"}


def check_chip(backend, name, host):
    if backend == "ascend" and name.startswith("Ascend910"):
        return name
    if backend == "ppu" and name.startswith("PPU-"):
        return name
    if backend == "kunlun":
        if "P800" in name.upper():
            return name
        # XPytorch can report just "GPU". Require the launcher's mapping plus
        # independent vendor markers, never infer Kunlun from torch.cuda alone.
        proof = host.get("chip_evidence", {})
        if (name == "GPU" and host.get("backend") == backend and isinstance(proof, dict)
                and proof.get("chip") == "P800"
                and type(host.get("physical_device")) is int
                and host["physical_device"] >= 0
                and type(proof.get("smi_index")) is int
                and proof.get("smi_index") == host["physical_device"]
                and re.fullmatch(r"0000:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]", proof.get("pci_bus", ""))
                and re.fullmatch(r"/dev/xpu[0-7]", proof.get("device_node", ""))
                and re.fullmatch(r"[0-9a-f]{64}", proof.get("resource_sha256", ""))
                and util.find_spec("torch_xmlir") and Path("/proc/kunlun").is_dir()):
            return "P800"
    raise ValueError(f"cannot verify {backend} from {name!r}; check device mapping and --host-info")


def select_device(args):
    backend = args.device
    kind = DEVICES[backend]
    info = dict(backend=backend, device=kind)
    if backend == "cpu":
        return None, info
    host = {}
    if args.host_info:
        host = json.loads(args.host_info.read_text())
        if (host.get("backend") != backend or not re.fullmatch(r"sha256:[a-f0-9]{64}", host.get("image_id", ""))
                or (args.image_id and args.image_id != host["image_id"])
                or type(host.get("physical_device")) is not int or host["physical_device"] < 0
                or not isinstance(host.get("driver_id"), str) or not host["driver_id"].strip()):
            raise ValueError("launcher device, driver or image mismatch")
        info.update(physical_device=host["physical_device"], driver_id=host["driver_id"])
    if backend == "ascend":
        import torch_npu
        info["torch_npu"] = str(torch_npu.__version__)
    import runtime
    runtime.use(backend)
    selected = runtime.current()
    if (selected.name, selected.device_type) != (backend, kind):
        raise RuntimeError("runtime backend or device namespace mismatch")
    if runtime.device_count() != 1:
        raise RuntimeError("expose exactly one assigned device")
    runtime.set_device(0)
    api = getattr(torch, kind)
    if api.current_device() != 0:
        raise RuntimeError("failed to bind logical device 0")
    name = api.get_device_name(0)
    info.update(device_name=name, chip=check_chip(backend, name, host),
                device_context=runtime.__component_version__, image_id=host.get("image_id", args.image_id))
    print("device", info, flush=True)
    return runtime, info


def batches(args, tokenizer):
    """Match FlagScale's query-level 18/1/1 split. Ignore the test bucket."""
    train, valid, seen = [], [], set()
    wanted = args.steps * args.batch
    for part in pq.ParquetFile(args.shard).iter_batches(256):
        for row in part.to_pylist():
            q = row["anchor"]
            if not q or q in seen:
                continue
            bucket = int.from_bytes(blake2b(q.encode(), digest_size=8).digest(), "big") % 20
            if bucket == 19:
                continue
            dest, limit, n = (valid, args.queries, 15) if bucket == 18 else (train, wanted, 3)
            if len(dest) >= limit:
                continue
            texts = [q, row["positive"]] + [row[f"negative_{i}"] for i in range(1, n+1)]
            if not all(texts) or len(set(texts[1:])) != n+1:
                continue
            seen.add(q)
            dest.append(texts)
        if len(train) == wanted and len(valid) == args.queries:
            break
    if len(train) != wanted or len(valid) != args.queries:
        raise ValueError("not enough distinct labeled queries in this shard")

    def encode(groups):
        return tokenizer([s for row in groups for s in row],
                         padding="max_length" if args.device != "cpu" else True,
                         truncation=True, max_length=args.length, return_tensors="pt")

    return ([encode(train[i:i + args.batch]) for i in range(0, wanted, args.batch)],
            [encode([row]) for row in valid])


def vectors(model, batch, group_size):
    hidden = model(**batch, use_cache=False).last_hidden_state
    last = batch["attention_mask"].sum(1) - 1
    pooled = hidden[torch.arange(len(last), device=last.device), last]
    return F.normalize(pooled.float(), dim=1).reshape(-1, group_size, hidden.size(-1))


def step(model, batch, optimizer):
    optimizer.zero_grad(set_to_none=True)
    z = vectors(model, batch, 5)
    docs = z[:, 1:].flatten(0, 1)
    scores = z[:, 0] @ docs.T / 0.05
    labels = torch.arange(len(z), device=z.device) * 4
    loss = F.cross_entropy(scores, labels)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
    optimizer.step()
    return loss.detach()


def score(model, batch):
    z = vectors(model, batch, 17)[0]
    return z[1:] @ z[0]


def norm_control():
    """ATen-only fixture. No historical FlagGems RMSNorm grant (FA-028)."""
    stack = fa.cpu_control().rules[0].stack
    rule = fa.Capability(stack, "rms_norm", (torch.float32,), (3, 4),
                         (128, 1024), 17 * 48 * 16 * 128, backward=True, prefer_native=True)
    return fa.Config("cpu", "local", (rule,), "aten_control", qwen3_rms_norm=True)


def measure(args, model, training, validation, route, runtime, config):
    def scope(phase):
        if config is None:
            return nullcontext()
        return fa.attach(model, runtime=runtime, phase=phase, config=config)

    def stamp():
        # Drain only at measurement boundaries, never per operator or per step.
        if runtime is not None:
            runtime.synchronize(0)
        return perf_counter()

    torch.manual_seed(42)
    train_ms, tr, values = None, None, []
    if not args.inference_only:
        model.train()
        params = [p for p in model.parameters() if p.requires_grad]
        optimizer = torch.optim.AdamW(params, lr=2e-5, weight_decay=0.01, foreach=False)
        losses = []
        with scope("train") as tr:
            for i, batch in enumerate(training):
                if i == args.warmup:
                    start = stamp()
                losses.append(step(model, batch, optimizer))
            train_ms = (stamp() - start) * 1000 / (len(training) - args.warmup)
        values = torch.stack(losses).cpu().tolist()
        if not all(map(math.isfinite, values)):
            raise FloatingPointError("nonfinite loss")
        optimizer.zero_grad(set_to_none=True)

    model.eval()
    with scope("inference") as inf, torch.inference_mode():
        for i in range(args.infer_warmup):
            score(model, validation[i % len(validation)])
        start = stamp()
        scores = [score(model, batch) for batch in validation]
        infer_ms = (stamp() - start) * 1000 / len(validation)
    matrix = torch.stack(scores).cpu()
    if not torch.isfinite(matrix).all():
        raise FloatingPointError("nonfinite ranking scores")
    # First document is labeled positive. Count ties against it, not in input order.
    ranks = (1 + (matrix[:, 1:] >= matrix[:, :1]).sum(1)).tolist()
    return dict(route=route, loss=values, train_ms=train_ms, infer_ms=infer_ms, ranks=ranks,
                mrr10=sum(1/r for r in ranks if r <= 10) / len(ranks),
                hit1=ranks.count(1) / len(ranks),
                train=tr.report() if tr else None, inference=inf.report() if inf else None)


def profile_native(args, model, training, validation, params):
    """Separate diagnostic process: no adapter and no latency measurement."""
    from torch_npu import profiler

    def trace(phase, batches, run):
        # The last model warm-up also warms the profiler. Step past the last
        # active batch to save explicitly before leaving the context.
        torch.npu.synchronize()
        results = []
        with profiler.profile(
            activities=[profiler.ProfilerActivity.CPU, profiler.ProfilerActivity.NPU],
            schedule=profiler.schedule(wait=0, warmup=1, active=len(batches)-1, repeat=1),
            experimental_config=profiler._ExperimentalConfig(
                profiler_level=profiler.ProfilerLevel.Level1,
                aic_metrics=profiler.AiCMetrics.AiCoreNone),
            record_shapes=True,
            on_trace_ready=profiler.tensorboard_trace_handler(str(args.profile_dir / phase)),
        ) as prof:
            for i, batch in enumerate(batches):
                results.append(run(batch))
                if i == 0 or i == len(batches) - 1:
                    torch.npu.synchronize()
                prof.step()
        return results[1:]

    args.profile_dir.mkdir(parents=True, exist_ok=False)
    torch.manual_seed(42)
    model.train()
    optimizer = torch.optim.AdamW(params, lr=2e-5, weight_decay=0.01, foreach=False)
    for batch in training[:args.warmup - 1]:
        step(model, batch, optimizer)
    losses = trace("train", training[args.warmup - 1:],
                   lambda batch: step(model, batch, optimizer))
    values = torch.stack(losses).cpu()
    if not torch.isfinite(values).all():
        raise FloatingPointError("nonfinite loss")
    print("profiled training losses", values.tolist(), flush=True)
    optimizer.zero_grad(set_to_none=True)

    model.eval()
    with torch.inference_mode():
        for i in range(args.infer_warmup - 1):
            score(model, validation[i % len(validation)])
        last_warmup = validation[(args.infer_warmup - 1) % len(validation)]
        scores = trace("inference", [last_warmup, *validation],
                       lambda batch: score(model, batch))
    matrix = torch.stack(scores).cpu()
    if not torch.isfinite(matrix).all():
        raise FloatingPointError("nonfinite ranking scores")
    print("profiled ranks", (1 + (matrix[:, 1:] >= matrix[:, :1]).sum(1)).tolist(), flush=True)


def route_plan(args):
    """Return the comparison arms before loading any weights or opening a device."""
    if args.native_pair or args.profile_dir:
        return {"bare": None, "bare_repeat": None}, {"operator": None}
    if os.getenv("FLAGRT_ADAPTER_MODE", "runtime") != "runtime":
        raise ValueError("benchmark requires runtime mode, not audit")
    enabled = os.getenv("FLAGRT_ADAPTER_ENABLED", "1")
    if enabled not in ("0", "1"):
        raise ValueError("FLAGRT_ADAPTER_ENABLED must be 0 or 1")

    request = (args.opt_in,) if args.opt_in else ()
    native = (args.force_native,) if args.force_native else ()
    from_env = fa.Config().requested()
    if from_env and (native or request):
        raise ValueError("do not mix CLI and FLAGRT_ADAPTER_OPT_IN")
    selected = request or native or from_env or ("silu",)
    if len(selected) != 1 or selected[0] not in ("silu", "rms_norm"):
        raise ValueError("Qwen benchmark selects one family: silu or rms_norm")
    op = selected[0]
    if args.device == "cpu":
        base = norm_control() if op == "rms_norm" else fa.cpu_control(transformers_silu=True)
    else:
        # No approved Qwen hardware rules in this release. Observe the whole family
        # without importing FlagGems or treating a command-line request as approval.
        base = fa.Config(transformers_silu=op == "silu", qwen3_rms_norm=op == "rms_norm")
    active, settings = configure(args.device, base, opt_in=request, force_native=native)
    routes = {"bare": None, "fallback": active}
    if enabled == "0":
        skip = "disabled"
    elif settings[op] in ("blocked", "native"):
        skip = settings[op]
    elif not any(rule.op == op for rule in active.rules):
        skip = "no_capability"
    else:
        skip = None
        routes["fallback"] = replace(active, rules=())
        routes["opt_in" if op == "rms_norm" else "control"] = active
    return routes, dict(operator=op, settings=settings, requested=active.requested(),
                        enabled=enabled == "1", provider=base.provider, candidate_skipped=skip)


def validate_calls(row, info, policy, layers, train_count, inference_count):
    if row["route"] in ("bare", "bare_repeat"):
        return
    op = policy["operator"]
    modules = 4 * layers + 1 if op == "rms_norm" else layers
    target = row["route"] != "fallback"
    reason = "no_capability" if policy["enabled"] else "disabled"
    decision = ("opt_in" if op == "rms_norm" else "recommended") if target else reason
    for phase, count in (("train", train_count), ("inference", inference_count)):
        report = row[phase]
        if phase == "train" and train_count == 0 and report is None:
            continue
        n = modules * count
        expected = dict(target=n if target else 0, errors=0, native={} if target else {reason: n})
        if (report["failed"] or report["mode"] != "runtime"
                or report["enabled"] != policy["enabled"] or report["phase"] != phase
                or report["backend"] != info["backend"] or report["device"] != info["device"]
                or report["policy"].get(op) != decision or report["modules"].get(op) != modules
                or report["summary"]["calls"] != n or report["ops"].get(op) != expected):
            raise RuntimeError(f"unexpected {phase} binding: {report}")


def summarize(rows, routes, native_pair):
    """Only complete comparisons get timing statistics; pair by round, not order."""
    def compare(field):
        times = {k: median(r[field] for r in rows if r["route"] == k) for k in routes}
        result = dict(median_ms=times)
        if native_pair:
            result["native_drift_pct"] = (times["bare_repeat"] / times["bare"] - 1) * 100
        else:
            result["overhead_pct"] = (times["fallback"] / times["bare"] - 1) * 100
            if "opt_in" in times:
                result["opt_in_vs_native_pct"] = (times["opt_in"] / times["bare"] - 1) * 100
        return result

    trained = rows[0]["train_ms"] is not None
    paired = []
    for i in range(0, len(rows), len(routes)):
        group = {r["route"]: r for r in rows[i:i+len(routes)]}
        a = group["bare"]
        for label, b in group.items():
            if label != "bare":
                paired.append(dict(
                    round=a["round"], route=label, same_ranks=a["ranks"] == b["ranks"],
                    max_loss_delta=max(abs(x-y) for x, y in zip(a["loss"], b["loss"])) if trained else None,
                    mrr10_delta=b["mrr10"]-a["mrr10"], hit1_delta=b["hit1"]-a["hit1"],
                    train_pct=100*(b["train_ms"]/a["train_ms"]-1) if trained else None,
                    inference_pct=100*(b["infer_ms"]/a["infer_ms"]-1)))
    return dict(train=compare("train_ms") if trained else None, inference=compare("infer_ms"), paired=paired)


def compare_routes(args, model, training, validation, runtime, params, routes, report, progress):
    initial = [p.detach().clone() for p in params]
    rows = report["runs"]
    order = list(routes)
    for pair in range(args.rounds):
        for route in order:
            report["current"] = dict(round=pair + 1, route=route)
            progress(report["current"])
            with torch.no_grad():
                for p, value in zip(params, initial):
                    p.copy_(value)
            row = measure(args, model, training, validation, route, runtime, routes[route])
            row["round"] = pair + 1
            if not all(not torch.equal(p, x) for p, x in zip(params, initial)):
                raise RuntimeError("one or more Q/V weights did not change")
            validate_calls(row, report, report["routing"], model.config.num_hidden_layers,
                           len(training), len(validation) + args.infer_warmup)
            if rows and runtime is None:
                torch.testing.assert_close(torch.tensor(row["loss"]), torch.tensor(rows[0]["loss"]))
                if row["ranks"] != rows[0]["ranks"]:
                    raise AssertionError("ranking changed in CPU control")
            rows.append(row)
            progress(dict(completed=row))
            del report["current"]
            print(row["round"], route, None if args.inference_only else round(row["train_ms"], 2),
                  round(row["infer_ms"], 2),
                  "MRR@10", round(row["mrr10"], 4), flush=True)
        order = order[1:] + order[:1]
    report.update(summarize(rows, routes, args.native_pair))


def run_model(args, runtime, routes, report, progress):
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    tokenizer.padding_side = "right"
    training, validation = batches(args, tokenizer)
    model = AutoModel.from_pretrained(args.model, local_files_only=True, dtype=torch.float32)
    if runtime is not None:
        device = report["device"] + ":0"
        model.to(device)
        training = [batch.to(device) for batch in training]
        validation = [batch.to(device) for batch in validation]
    model.requires_grad_(False)
    params = []
    if not args.inference_only:
        for name, p in model.named_parameters():
            if name.endswith(("q_proj.weight", "v_proj.weight")):
                params.append(p.requires_grad_(True))
        if len(params) != 2 * model.config.num_hidden_layers:
            raise RuntimeError("unexpected Qwen Q/V projection layout")
    if args.profile_dir:
        return profile_native(args, model, training, validation, params)

    report.update(layers=model.config.num_hidden_layers, trainable=sum(p.numel() for p in params),
                  module_inventory=dict(Counter(
                      type(m).__name__ for m in model.modules()
                      if type(m).__name__ in ("Linear", "Embedding", "SiLU", "SiLUActivation", "Qwen3RMSNorm")
                  )))
    compare_routes(args, model, training, validation, runtime, params, routes, report, progress)


def main(args):
    if min(args.queries, args.batch, args.rounds, args.length, args.threads, args.infer_warmup) < 1:
        raise ValueError("positive counts required")
    if args.inference_only:
        if args.profile_dir or args.steps is not None or args.warmup is not None:
            raise ValueError("--inference-only excludes training steps, training warmup and profiling")
        args.steps = args.warmup = 0
    else:
        args.steps = 8 if args.steps is None else args.steps
        args.warmup = 1 if args.warmup is None else args.warmup
        if not 0 < args.warmup < args.steps:
            raise ValueError("0 < warmup < steps required")
    if args.device == "npu":
        args.device = "ascend"
    if args.profile_dir and (args.device != "ascend" or args.out or args.rounds != 1):
        raise ValueError("profiling requires --device ascend --rounds 1 and no --out")
    routes, policy = route_plan(args)
    if args.out and (args.out.exists() or args.out.is_symlink()):
        raise FileExistsError(args.out)
    log = args.out.with_name(args.out.name + ".jsonl").open("x") if args.out else nullcontext()
    with log as stream:
        def progress(event):
            if stream:
                print(json.dumps(event, allow_nan=False), file=stream, flush=True)

        report = dict(status="incomplete", backend=args.device, routing=policy, routes=list(routes),
                      adapter=metadata.version("flagrt-framework-adapter"), torch=str(torch.__version__),
                      transformers=transformers.__version__, model=args.model.name, shard=args.shard.name,
                      settings={k:v for k,v in vars(args).items() if type(v) is int},
                      inference_only=args.inference_only, validation="sampled 1+15", runs=[])
        progress(report)
        try:
            torch.set_num_threads(args.threads)
            runtime, info = select_device(args)
            report.update(info)
            progress(info)
            run_model(args, runtime, routes, report, progress)
        except BaseException as exc:
            report["error"] = type(exc).__name__
            progress(dict(status="incomplete", error=report["error"]))
            if args.out:
                with args.out.open("x") as f:
                    json.dump(report, f, indent=2, allow_nan=False)
            raise
        if args.profile_dir:
            return
        report["status"] = "complete"
        encoded = json.dumps(report, indent=2, allow_nan=False)
        if args.out:
            with args.out.open("x") as f:
                f.write(encoded + "\n")
            progress(dict(status="complete"))
        else:
            print(encoded)
        print(report["train"], report["inference"], flush=True)


def parser_for_run():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--shard", type=Path, required=True)
    parser.add_argument("--out", type=Path, help="New summary path; PATH.jsonl records each completed arm.")
    parser.add_argument("--device", choices=(*DEVICES, "npu"), default="cpu",
                        help="Backend name, not the torch namespace. npu aliases ascend.")
    parser.add_argument("--host-info", type=Path, help="Launcher host.json, required for a generic P800 GPU name.")
    parser.add_argument("--image-id", help="Image digest from the launcher.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--opt-in", choices=("silu", "rms_norm"),
                        help="Request a family, without overriding eligibility or blacklists.")
    action.add_argument("--force-native", choices=("silu", "rms_norm"),
                        help="Keep this family on the original implementation.")
    action.add_argument("--rms-norm", dest="opt_in", action="store_const", const="rms_norm",
                        help="Alias for --opt-in rms_norm. CPU control only; no hardware approval.")
    action.add_argument("--native-pair", action="store_true",
                        help="Compare two uninstrumented native runs; no adapter binding.")
    action.add_argument("--profile-dir", type=Path,
                        help="Collect separate native NPU training and ranking traces once.")
    parser.add_argument("--infer-warmup", type=int, default=1)
    parser.add_argument("--inference-only", action="store_true",
                        help="Rank held-out queries with frozen input weights, without a training phase.")
    parser.add_argument("--steps", type=int, help="Training steps, including warmup (default: 8).")
    parser.add_argument("--warmup", type=int, help="Untimed training steps (default: 1).")
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--queries", type=int, default=12)
    parser.add_argument("--length", type=int, default=48)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    return parser


if __name__ == "__main__":
    main(parser_for_run().parse_args())
