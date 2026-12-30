"""Offline CPU discovery for the native tabular and Qwen/T2Ranking examples."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import torch

import flagrt_adapter as fa
from flagrt_adapter.discovery import Catalog, Inventory, match

from . import tabular_ab as tab


def observe(model, optimizer, batches, objective, validation, predict, *, clip=False):
    """One uncounted warmup per mode. Updates are real but outside the census."""
    trace = Inventory()
    model.train()
    objective(*batches[0]).backward()
    losses = []
    for batch in batches:
        optimizer.zero_grad(set_to_none=True)
        with trace.capture("forward"):
            loss = objective(*batch)
        with trace.capture("backward"):
            loss.backward()
        if clip:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        losses.append(loss.detach())
    optimizer.zero_grad(set_to_none=True)
    model.eval()
    with torch.inference_mode():
        predict(validation[0])
        with trace.capture("inference"):
            outputs = [predict(batch) for batch in validation]
    values, scores = torch.stack(losses), torch.cat(outputs)
    if not torch.isfinite(values).all() or not torch.isfinite(scores).all():
        raise FloatingPointError("nonfinite loss or validation output")
    return trace.report(), values.tolist(), scores


def tabular(name, data):
    torch.manual_seed(1203)
    esmm = name == "esmm"
    batch, steps, queries = (2, 4, 2) if esmm else (8, 20, 40)
    x, y, vx, vy = tab.split(name, data, None, batch * steps, queries)
    model = tab.Task(name)
    opt = (torch.optim.Adam if esmm else torch.optim.SGD)(
        model.parameters(), lr=.001 if esmm else .1, foreach=False)
    native, loss, scores = observe(
        model, opt, list(zip(x.split(batch), y.split(batch))),
        lambda a, b: model(a, b, original=True), vx.split(batch),
        lambda a: model(a, original=True))
    if scores.shape != vy.shape:
        raise ValueError("unexpected prediction shape")
    metrics = {}
    for i, label in enumerate(("click", "joint_purchase") if esmm else ("click",)):
        truth = vy[:, i].tolist()
        metrics[label] = tab.auc(truth, scores[:, i].tolist()) if len(set(truth)) == 2 else None
    return native, dict(batch=batch, steps=steps, queries=queries, loss=loss, auc=metrics)


def qwen(weights, shard):
    from . import qwen_t2ranking as q

    args = SimpleNamespace(shard=shard, batch=1, steps=3, queries=3, length=48, device="cpu")
    tokenizer = q.AutoTokenizer.from_pretrained(weights, local_files_only=True)
    tokenizer.padding_side = "right"
    training, validation = q.batches(args, tokenizer)
    model = q.AutoModel.from_pretrained(weights, local_files_only=True, dtype=torch.float32)
    model.requires_grad_(False)
    params = [p.requires_grad_(True) for n, p in model.named_parameters()
              if n.endswith(("q_proj.weight", "v_proj.weight"))]
    if len(params) != 2 * model.config.num_hidden_layers:
        raise ValueError("unexpected Q/V projection layout")
    optimizer = torch.optim.AdamW(params, lr=2e-5, weight_decay=.01, foreach=False)

    def objective(batch):
        z = q.vectors(model, batch, 5)
        scores = z[:, 0] @ z[:, 1:].flatten(0, 1).T / .05
        return torch.nn.functional.cross_entropy(scores, torch.arange(len(z)) * 4)

    torch.manual_seed(42)
    native, loss, scores = observe(
        model, optimizer, [(batch,) for batch in training], objective, validation,
        lambda batch: q.score(model, batch).unsqueeze(0), clip=True)
    ranks = (1 + (scores[:, 1:] >= scores[:, :1]).sum(1)).tolist()
    return native, dict(batch=args.batch, steps=args.steps, queries=args.queries,
                        max_length=args.length, transformers=q.transformers.__version__,
                        loss=loss, ranks=ranks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, choices=("dlrm", "esmm", "qwen"))
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--flag-gems", required=True, type=Path, help="path to flag_gems/__init__.py")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if bool(args.weights) != (args.model == "qwen"):
        parser.error("--weights is required for Qwen only")
    if args.out.exists() or args.out.is_symlink():
        raise FileExistsError(args.out)
    catalog = Catalog.from_flag_gems(args.flag_gems)
    torch.set_num_threads(4 if args.model == "qwen" else 1)
    if args.model == "qwen":
        native, results = qwen(args.weights, args.data)
    else:
        native, results = tabular(args.model, args.data)
    matched = match(native, catalog)
    # Keep the native input reusable, without duplicating the tensor descriptions.
    for row in matched["rows"]:
        del row["inputs"]
    report = dict(model=args.model, adapter=fa.__version__, device="cpu",
                  threads=torch.get_num_threads(), results=results, native=native, match=matched)
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False)
    with args.out.open("x") as stream:
        stream.write(payload + "\n")
    print(args.model, matched["summary"]["all"])
    for row in matched["rows"][:10]:
        print(row["phase"], row["op"], row["calls"], row["decision"])


if __name__ == "__main__":
    main()
