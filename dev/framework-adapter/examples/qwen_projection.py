"""Qwen projection selection: CPU controls or one isolated Ascend provider trial."""
import argparse
from contextlib import nullcontext
from dataclasses import replace
from importlib import import_module
from itertools import permutations
from statistics import median
from time import perf_counter_ns
from importlib import metadata
import json
from pathlib import Path
from types import SimpleNamespace

import torch

import flagrt_adapter as fa
if __package__:
    from . import qwen_t2ranking as q
else:
    import qwen_t2ranking as q


def numpy_lib():
    import numpy
    return numpy


def scipy_lib():
    from scipy.linalg import blas
    return blas


def plugins():
    # Never detach a training tensor or move a device tensor to the host.
    def numpy_mm(lib):
        return lambda a, b: torch.from_numpy(lib.dot(a.numpy(), b.numpy()))

    def scipy_mm(lib):
        return lambda a, b: torch.from_numpy(lib.sgemm(1., a.numpy(), b.numpy())).contiguous()

    return (fa.Plugin("numpy_mm", "numpy", numpy_lib, {"linear": numpy_mm}),
            fa.Plugin("scipy_mm", "scipy", scipy_lib, {"linear": scipy_mm}))


def local_rule(p):
    # Scope these test rules to this isolated process, never to a deployment stack.
    stack = fa.Stack("cpu", "cpu", "cpu", "qwen-mm-test", str(torch.__version__),
                     metadata.version(p.distribution))
    return fa.Capability(stack, "linear", (torch.float32,), (3,), (1024, 1024),
                         816 * 1024, provider=p.name, linear_io=(1024, 3072),
                         prefer_native=True)


def scores(model, batches):
    return torch.stack([q.score(model, batch) for batch in batches])


def ranks(s):
    if not torch.isfinite(s).all():
        raise FloatingPointError("nonfinite retrieval scores")
    return (1 + (s[:, 1:] >= s[:, :1]).sum(dim=1)).tolist()


def compare(weights, shard):
    torch.set_num_threads(4)
    tokenizer = q.AutoTokenizer.from_pretrained(weights, local_files_only=True)
    tokenizer.padding_side = "right"
    args = SimpleNamespace(shard=shard, steps=0, batch=1, queries=3, length=48, device="cpu")
    _, batches = q.batches(args, tokenizer)
    model = q.AutoModel.from_pretrained(weights, local_files_only=True, dtype=torch.float32)
    model.eval().requires_grad_(False)
    libs = plugins()
    rules = tuple(map(local_rule, libs))
    config = fa.Config("cpu", "qwen-mm-test", rules, providers=libs, opt_in=("linear",))
    evidence = dict(adapter=fa.__version__, torch=str(torch.__version__),
                    functions=["numpy.dot", "scipy.linalg.blas.sgemm"],
                    versions={p.distribution: r.stack.provider_version for p, r in zip(libs, rules)},
                    scope="cpu_inference_trial_only", runs={})
    with torch.inference_mode():
        reference = scores(model, batches)
        evidence["bare_ranks"] = ranks(reference)
        # Exercise selection before execution, not exception-based retry.
        old = replace(rules[0], stack=replace(rules[0].stack, provider_version="mismatch"))
        for label, cfg, expected in (
            ("preferred", config, "numpy_mm"),
            ("secondary", replace(config, rules=(old, rules[1])), "scipy_mm"),
            ("native", replace(config, opt_in=()), None),
        ):
            with fa.attach(model, phase="inference", config=cfg) as run:
                actual = scores(model, batches)
            report = run.report()
            selected = [(p["provider"], p["calls"]) for p in report["paths"] if p["level"] == "target"]
            n = model.config.num_hidden_layers * len(batches)
            if (selected != ([(expected, 2 * n)] if expected else [])
                    or report["ops"]["linear"]["target"] != (2 * n if expected else 0)
                    or sum(report["ops"]["linear"]["native"].values()) != (5 if expected else 7) * n):
                raise RuntimeError(f"unexpected projection routes: {report['paths']}")
            if ranks(actual) != evidence["bare_ranks"]:
                raise RuntimeError("ranks differ")
            torch.testing.assert_close(actual, reference)
            evidence["runs"][label] = dict(
                ranks=ranks(actual), max_abs_score_delta=(actual - reference).abs().max().item(),
                paths=report["paths"], skipped=report["skipped"])
        torch.testing.assert_close(scores(model, batches), reference, atol=0, rtol=0)
    return evidence


V4 = "sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc"


def vendor_plugin(name):
    """One provider per process. The adapter passes (X, W.T), never a copied W."""
    def atb(lib):
        op = lib.Operation(lib.LinearParam(transpose_a=False, transpose_b=True, has_bias=False))
        return lambda a, b: op.forward([a, b.T])[0]

    factories = {
        "npu_linear": lambda lib: lambda a, b: lib.npu_linear(a, b.T, None),
        "npu_bmmV2": lambda lib: lambda a, b: lib.npu_bmmV2(a, b, []),
        "atb": atb,
    }
    package = "torch_atb" if name == "atb" else "torch_npu"
    return fa.Plugin(name, package, lambda: import_module(package),
                     {"linear": factories[name]}, tier="vendor")


def paired_times(native, candidate, sync, *, warmup=5, repeat=30):
    def block(fn, count):
        sync(0)
        start = perf_counter_ns()
        for _ in range(count):
            fn()
        sync(0)
        return (perf_counter_ns() - start) / count / 1000

    arms = native, candidate
    times = [[], []]
    for fn in arms:
        block(fn, warmup)
    for i in range(6):
        for arm in (i % 2, 1 - i % 2):
            times[arm].append(block(arms[arm], repeat))
    a, b = map(median, times)
    return dict(us=[a, b], ratio=b / a, groups=times,
                wins=sum(y < x for x, y in zip(*times)))


def sample(model, batch, train):
    """Record real activations, reference output and upstream gradient off the hot path."""
    captured = {}

    def watch(key):
        def hook(module, args, out):
            x = args[0]
            if module.bias is not None or tuple(module.weight.shape) != (3072, 1024):
                raise ValueError("expected an unmodified, bias-free Qwen projection")
            row = dict(weight=module.weight.detach(), x=x.detach().clone(), ref=out.detach().clone())
            captured[key] = row
            if train:
                def save(dy):
                    row["dy"] = dy.detach().clone()
                out.register_hook(save)
        return hook

    hooks = []
    model.train(train)
    try:
        for key in ("gate_proj", "up_proj"):
            layer = model.get_submodule("layers.1.mlp." + key)
            hooks.append(layer.register_forward_hook(watch(key)))
        if train:
            z = q.vectors(model, batch, 5)
            loss = torch.nn.functional.cross_entropy(
                z[:, 0] @ z[0, 1:].T / .05, torch.zeros(1, device=z.device, dtype=torch.long))
            loss.backward()
            model.zero_grad(set_to_none=True)
        else:
            with torch.inference_mode():
                q.score(model, batch)
    finally:
        for handle in hooks:
            handle.remove()
    if len(captured) != 2 or (train and not all("dy" in row for row in captured.values())):
        raise RuntimeError("missing native sample or gradient")
    return captured


def delta(actual, expected):
    torch.testing.assert_close(actual, expected)
    error = (actual.detach() - expected.detach()).abs().max().item()
    if not 0 <= error < float("inf"):
        raise FloatingPointError("nonfinite difference")
    return error


def replay(mm, row, sync):
    train = "dy" in row
    x, weight = row["x"].requires_grad_(train), row["weight"]
    expected = (5 if train else 17, 48, 1024)
    if x.shape != expected or not x.is_contiguous() or x.dtype != torch.float32:
        raise RuntimeError("unexpected projection input")
    native = lambda: torch.nn.functional.linear(x, weight)
    def target():
        y = mm(x.view(-1, 1024), weight.T)
        if y.shape != (x.numel() // 1024, 3072):
            raise ValueError("not a two-dimensional matrix product")
        return y.view(*x.shape[:-1], 3072)
    reference, actual = native(), target()
    result = dict(shape=list(x.shape), weight_t_stride=list(weight.T.stride()),
                  native_delta=delta(reference, row["ref"]), delta=delta(actual, reference),
                  forward=paired_times(native, target, sync))
    if train:
        if actual.grad_fn is None:
            result["backward"] = "no_grad"
        else:
            dy = row["dy"]
            grad = lambda y: torch.autograd.grad(y, x, dy, retain_graph=True)[0]
            result["dx_delta"] = delta(grad(actual), grad(reference))
            result["backward"] = paired_times(lambda: grad(reference), lambda: grad(actual), sync)
    return result


def sweep(model, batches, runtime, info, plugin, sync):
    """Only after successful operator screening. Count actual providers, not policy names."""
    stack = fa.Stack(info["backend"], info["device"], info["chip"], info["image_id"], str(torch.__version__),
                     metadata.version(plugin.distribution))
    rule = fa.Capability(stack, "linear", (torch.float32,), (3,), (1024, 1024), 816 * 1024,
                         linear_io=(1024, 3072), provider=plugin.name, prefer_native=True)
    cfg = fa.Config(stack.chip, stack.image, (rule,), providers=(plugin,), opt_in=("linear",))
    evidence = {}
    reference = scores(model, batches)
    evidence["ranks"] = ranks(reference)
    def check_hits(paths, queries, label):
        hits = sum(p["calls"] for p in paths if p["op"] == "linear" and p["provider"] == plugin.name)
        count = model.config.num_hidden_layers * queries
        if (hits != (2 * count if label == "trial" else 0) or
                sum(p["calls"] for p in paths if p["op"] == "linear") != 7 * count):
            raise RuntimeError(f"unexpected projection routes: {paths}")

    for label, config in (("fallback", replace(cfg, opt_in=())), ("trial", cfg)):
        with fa.attach(model, phase="inference", runtime=runtime, config=config) as run:
            output = scores(model, batches)
        paths = run.report()["paths"]
        check_hits(paths, len(batches), label)
        if ranks(output) != evidence["ranks"]:
            raise RuntimeError("ranking changed")
        evidence[label] = dict(paths=paths, max_abs=delta(output, reference))
    # Exclude setup and validation; rotate all three arms through every position.
    times = {"bare": [], "fallback": [], "trial": []}
    for order in permutations(times):
        for name in order:
            config = replace(cfg, opt_in=()) if name == "fallback" else cfg
            ctx = nullcontext() if name == "bare" else fa.attach(
                model, phase="inference", runtime=runtime, config=config)
            with ctx as session:
                q.score(model, batches[0])
                sync(0)
                start = perf_counter_ns()
                output = scores(model, batches)
                sync(0)
                elapsed = (perf_counter_ns() - start) / 1e6 / len(batches)
            if session is not None:
                check_hits(session.report()["paths"], len(batches) + 1, name)
            if ranks(output) != evidence["ranks"]:
                raise RuntimeError("ranking changed")
            delta(output, reference)
            times[name].append(elapsed)
    evidence["ms_per_query"] = times
    evidence["median_ms"] = {k: median(v) for k, v in times.items()}
    delta(scores(model, batches), reference)
    return evidence


def worth_trial(rows):
    return set(rows) == {"gate_proj", "up_proj"} and all(
        r["forward"]["ratio"] < 1 and r["forward"]["wins"] >= 4 for r in rows.values())


def ascend(args):
    if fa.__version__ != "0.7.0" or args.image_id != V4:
        raise RuntimeError("expected the isolated 0.7.0 build on the v4 train image")
    torch.set_num_threads(4)
    args.device, args.host_info = "ascend", None
    runtime, info = q.select_device(args)
    if (info["chip"], info["device_context"], info["torch_npu"]) != ("Ascend910_9382", "0.4.0", "2.10.0"):
        raise RuntimeError("unverified Ascend environment")
    tokenizer = q.AutoTokenizer.from_pretrained(args.weights, local_files_only=True)
    tokenizer.padding_side = "right"
    params = SimpleNamespace(shard=args.data, steps=1, batch=1, queries=6, length=48, device="ascend")
    train, valid = q.batches(params, tokenizer)
    model = q.AutoModel.from_pretrained(args.weights, local_files_only=True, dtype=torch.float32)
    model.to("npu:0").requires_grad_(False)
    for name, param in model.named_parameters():
        if name.endswith(("q_proj.weight", "v_proj.weight")):
            param.requires_grad_(True)
    queries = [v.to("npu:0") for v in valid]
    plugin = vendor_plugin(args.candidate)
    mm = plugin.factories["linear"](plugin.load())
    result = dict(device=info, candidate=plugin.name, library_version=metadata.version(plugin.distribution),
                  adapter=fa.__version__, scope="offline_only")
    torch.manual_seed(42)
    for phase, data in (("inference", queries[0]), ("train", train[0].to("npu:0"))):
        pairs = sample(model, data, phase == "train")
        with torch.inference_mode(phase == "inference"):
            result[phase] = {k: replay(mm, v, runtime.synchronize) for k, v in pairs.items()}
        print(phase, json.dumps(result[phase], allow_nan=False), flush=True)
    model.requires_grad_(False).eval()
    if worth_trial(result["inference"]):
        with torch.inference_mode():
            result["model"] = sweep(model, queries, runtime, info, plugin, runtime.synchronize)
    else:
        result["model"] = "prefer_native"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--candidate", choices=("npu_linear", "npu_bmmV2", "atb"))
    parser.add_argument("--image-id")
    args = parser.parse_args()
    if bool(args.candidate) != bool(args.image_id):
        parser.error("--candidate and --image-id are required together")
    if args.out and (args.out.exists() or args.out.is_symlink()):
        raise FileExistsError(args.out)
    result = ascend(args) if args.candidate else compare(args.weights, args.data)
    payload = json.dumps(result, indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x") as stream:
            stream.write(payload + "\n")
    print(payload)
