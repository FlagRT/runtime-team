"""Offline local Qwen3-Embedding/T2Ranking training, ranking and routing comparison."""
import argparse
from collections import Counter
from contextlib import nullcontext
from dataclasses import replace
from hashlib import blake2b
import json
import math
import os
from pathlib import Path
from statistics import median
from time import perf_counter

import pyarrow.parquet as pq
import torch
from torch.nn import functional as F
import transformers
from transformers import AutoModel, AutoTokenizer

import flagrt_adapter as fa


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
                         padding="max_length" if args.device == "npu" else True,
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


def norm_config(args, model):
    """Only this sample opts in to the measured 910C stack, never the package default."""
    if (model.config.model_type, model.config.hidden_size, model.config.head_dim,
            model.config.num_attention_heads, model.config.num_key_value_heads,
            model.config.num_hidden_layers, model.config.rms_norm_eps) != (
            "qwen3", 1024, 128, 16, 8, 28, 1e-6):
        raise ValueError("unreviewed Qwen3 architecture for the RMSNorm comparison")
    if args.device == "cpu":
        stack = fa.cpu_control().rules[0].stack
        chip, image, provider = "cpu", "local", "aten_control"
    else:
        import torch_npu
        stack = fa.Stack("ascend", "npu", "Ascend910_9382",
                         "sha256:e13a15d0d02b86e9cd7b1656df3c6b52838c258f270b6b894a91c2b074da5f15",
                         "2.10.0+cpu", "0.0.0+f7ae8e6b934a")
        chip, image, provider = torch.npu.get_device_name(0), args.image_id, "flag_gems"
        if ((chip, image) != (stack.chip, stack.image) or str(torch_npu.__version__) != "2.10.0"
                or transformers.__version__ != "5.5.3" or args.batch != 1 or args.length != 48):
            raise ValueError("NPU comparison requires the reviewed stack and replay dimensions")
    # B and C share the very same capability. Only C requests the slower route.
    rule = fa.Capability(stack, "rms_norm", (torch.float32,), (3, 4),
                         (128, 1024), 17 * 48 * 16 * 128, backward=True, prefer_native=True)
    return fa.Config(chip, image, (rule,), provider, qwen3_rms_norm=True)


def measure(args, model, training, validation, route, runtime):
    def scope(phase):
        if route in ("bare", "bare_repeat"):
            return nullcontext()
        if args.rms_norm:
            config = norm_config(args, model)
            if route == "opt_in":
                config = replace(config, opt_in=("rms_norm",))
            return fa.attach(model, runtime=runtime, phase=phase, config=config)
        if runtime is not None:
            # B is enabled, but the NPU has no approved third-party kernels.
            return fa.attach(model, runtime=runtime, phase=phase, mode="runtime",
                             enabled=True, config=fa.Config(transformers_silu=True))
        return fa.attach(model, phase=phase, enabled=route == "control",
                         config=fa.cpu_control(transformers_silu=True))

    def stamp():
        # Drain only at measurement boundaries, never per operator or per step.
        if runtime is not None:
            torch.npu.synchronize()
        return perf_counter()

    torch.manual_seed(42)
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


def main(args):
    if args.rms_norm and any(key in os.environ for key in
                             ("FLAGRT_ADAPTER_OPT_IN", "FLAGRT_ADAPTER_ENABLED",
                              "FLAGRT_ADAPTER_MODE")):
        raise ValueError("unset adapter overrides before running the fixed three-way comparison")
    if min(args.queries, args.batch, args.rounds, args.length, args.threads, args.infer_warmup) < 1 or not (
            0 < args.warmup < args.steps):
        raise ValueError("positive counts and 0 < warmup < steps required")
    if args.profile_dir and (args.device != "npu" or args.out or args.rounds != 1):
        raise ValueError("profiling requires --device npu --rounds 1 and no --out")
    torch.set_num_threads(args.threads)
    runtime = None
    if args.device == "npu":
        import torch_npu
        import runtime
        runtime.use("ascend")
        runtime.set_device(0)
        if (runtime.current().name, runtime.current().device_type) != ("ascend", "npu"):
            raise RuntimeError("expected an Ascend device context")
        print("device", torch.npu.get_device_name(0), torch_npu.__version__, flush=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    tokenizer.padding_side = "right"
    training, validation = batches(args, tokenizer)
    model = AutoModel.from_pretrained(args.model, local_files_only=True, dtype=torch.float32)
    if runtime is not None:
        model.to("npu:0")
        training = [batch.to("npu:0") for batch in training]
        validation = [batch.to("npu:0") for batch in validation]
    model.requires_grad_(False)
    for name, p in model.named_parameters():
        if name.endswith(("q_proj.weight", "v_proj.weight")):
            p.requires_grad_(True)
    params = [p for p in model.parameters() if p.requires_grad]
    if len(params) != 2 * model.config.num_hidden_layers:
        raise RuntimeError("unexpected Qwen Q/V projection layout")
    if args.profile_dir:
        return profile_native(args, model, training, validation, params)
    initial = [p.detach().clone() for p in params]
    rows = []
    routes = ["bare", "fallback"] if runtime is not None else ["bare", "fallback", "control"]
    if args.rms_norm:
        norm_config(args, model)
        routes = ["bare", "fallback", "opt_in"]
    elif args.native_pair:
        routes = ["bare", "bare_repeat"]
    for pair in range(args.rounds):
        for route in routes:
            with torch.no_grad():
                for p, value in zip(params, initial):
                    p.copy_(value)
            r = measure(args, model, training, validation, route, runtime)
            r["round"] = pair + 1
            if not all(not torch.equal(p, x) for p, x in zip(params, initial)):
                raise RuntimeError("one or more Q/V weights did not change")
            if route in ("fallback", "control", "opt_in"):
                reason = "prefer_native" if args.rms_norm else (
                    "no_capability" if runtime is not None else "disabled")
                op = "rms_norm" if args.rms_norm else "silu"
                layers = model.config.num_hidden_layers
                modules = 4 * layers + 1 if args.rms_norm else layers
                policy = {"control": "recommended", "opt_in": "opt_in"}.get(route, reason)
                for phase, calls in (("train", len(training)),
                                     ("inference", len(validation) + args.infer_warmup)):
                    n = modules * calls
                    actual = r[phase]["ops"][op]
                    if (r[phase]["failed"] or r[phase]["mode"] != "runtime"
                            or r[phase]["enabled"] != (reason != "disabled" or route == "control")
                            or r[phase]["phase"] != phase
                            or r[phase]["device"] != args.device
                            or r[phase]["policy"].get(op) != policy
                            or r[phase]["modules"].get(op) != modules
                            or r[phase]["summary"]["calls"] != n):
                        raise RuntimeError(f"unexpected binding: {r[phase]}")
                    expected = ({"target": n, "errors": 0, "native": {}} if route != "fallback"
                                else {"target": 0, "errors": 0, "native": {reason: n}})
                    if actual != expected:
                        raise RuntimeError(f"unexpected {phase}: {actual}")
            if rows and runtime is None and not args.rms_norm:
                torch.testing.assert_close(torch.tensor(r["loss"]), torch.tensor(rows[0]["loss"]))
                if r["ranks"] != rows[0]["ranks"]:
                    raise AssertionError("ranking changed in CPU control")
            print(r["round"], route, round(r["train_ms"], 2), round(r["infer_ms"], 2),
                  "MRR@10", round(r["mrr10"], 4), flush=True)
            rows.append(r)
        routes = routes[1:] + routes[:1]

    def compare(field):
        times = {k: median(r[field] for r in rows if r["route"] == k) for k in routes}
        if args.native_pair:
            drift = (times["bare_repeat"] / times["bare"] - 1) * 100
            return dict(median_ms=times, native_drift_pct=drift)
        delta = (times["fallback"] / times["bare"] - 1) * 100
        result = dict(median_ms=times, overhead_pct=delta)
        if args.rms_norm:
            result["opt_in_vs_native_pct"] = 100 * (times["opt_in"] / times["bare"] - 1)
        return result

    report = dict(device=args.device, torch=torch.__version__, transformers=transformers.__version__,
                  model=args.model.name, shard=args.shard.name, layers=model.config.num_hidden_layers,
                  settings={k:v for k,v in vars(args).items() if type(v) is int},
                  trainable=sum(p.numel() for p in params), validation="sampled 1+15",
                  train=compare("train_ms"), inference=compare("infer_ms"), runs=rows)
    if runtime is not None:
        report["torch_npu"] = torch_npu.__version__
        report["device_name"] = torch.npu.get_device_name(0)
    if args.rms_norm:
        report["comparison"] = "qwen3_rms_norm"
        # Static discovery only. A module in the model is not a target invocation.
        report["module_inventory"] = dict(Counter(
            type(m).__name__ for m in model.modules()
            if type(m).__name__ in ("Linear", "Embedding", "SiLU", "SiLUActivation", "Qwen3RMSNorm")
        ))
        report["provider"] = "aten_control" if runtime is None else "flag_gems"
        report["image_id"] = args.image_id if runtime is not None else None
        report["paired"] = []
        for i in range(0, len(rows), 3):
            triple = {r["route"]: r for r in rows[i:i+3]}
            a = triple["bare"]
            for label in ("fallback", "opt_in"):
                b = triple[label]
                report["paired"].append(dict(
                    round=a["round"], route=label, same_ranks=a["ranks"] == b["ranks"],
                    max_loss_delta=max(abs(x-y) for x, y in zip(a["loss"], b["loss"])),
                    mrr10_delta=b["mrr10"]-a["mrr10"], hit1_delta=b["hit1"]-a["hit1"],
                    train_pct=100*(b["train_ms"]/a["train_ms"]-1),
                    inference_pct=100*(b["infer_ms"]/a["infer_ms"]-1)))
    elif runtime is not None:
        report["paired"] = []
        for i in range(0, len(rows), 2):
            a, b = sorted(rows[i:i+2], key=lambda r: r["route"])
            report["paired"].append(dict(
                round=a["round"], same_ranks=a["ranks"] == b["ranks"],
                max_loss_delta=max(abs(x-y) for x, y in zip(a["loss"], b["loss"])),
                train_pct=100*(b["train_ms"]/a["train_ms"]-1),
                inference_pct=100*(b["infer_ms"]/a["infer_ms"]-1)))
    if args.rms_norm or runtime is not None:
        print(report["train"], report["inference"], flush=True)
    encoded = json.dumps(report, indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x") as f:
            f.write(encoded + "\n")
    else:
        print(encoded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--shard", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--device", choices=("cpu", "npu"), default="cpu")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--rms-norm", action="store_true",
                        help="Compare native, auto/native and explicit Qwen3 RMSNorm.")
    parser.add_argument("--image-id", help="Actual immutable image ID from the NPU launcher.")
    action.add_argument("--native-pair", action="store_true",
                        help="Compare two uninstrumented native runs; no adapter binding.")
    action.add_argument("--profile-dir", type=Path,
                        help="Collect separate native NPU training and ranking traces once.")
    parser.add_argument("--infer-warmup", type=int, default=1)
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--queries", type=int, default=12)
    parser.add_argument("--length", type=int, default=48)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    main(parser.parse_args())
