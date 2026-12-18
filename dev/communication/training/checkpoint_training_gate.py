"""Two-rank checkpoint training with full-backbone or language all-linear LoRA updates.

Use torchrun inside an isolated device pair. FP32 AdamW masters/moments are
partitioned by tensor across the two hosts' processes (single-node CPU RAM);
gradient averaging and parameter broadcasts use the selected device collective.
"""

import argparse
import hashlib
import json
import math
import os
import random
import sys
import time
from datetime import timedelta
from pathlib import Path

import torch
import torch.distributed as dist
from deepfm_train import bind_runtime_device
from torch import nn
from torch.nn import functional as F


class Adapter(nn.Module):
    def __init__(self, base):
        super().__init__()
        self.base = base
        self.a = nn.Parameter(torch.empty(8, base.in_features))
        self.b = nn.Parameter(torch.zeros(base.out_features, 8))
        nn.init.kaiming_uniform_(self.a, a=math.sqrt(5))

    def forward(self, x):
        delta = F.linear(F.linear(x, self.a.to(x.dtype)), self.b.to(x.dtype))
        return self.base(x) + delta * 4  # alpha 32 / rank 8


def fingerprint(params):
    h = hashlib.sha256()
    for name, p in params:
        h.update(name.encode() + b"\0")
        for buf in p.detach().view(-1).split(4 << 20):
            h.update(buf.cpu().contiguous().view(torch.uint8).numpy())
    return h.hexdigest()


def read_rows(path):
    rows = json.loads(path.read_text())
    if not isinstance(rows, list) or not rows:
        raise ValueError("nonempty real dataset required")
    return rows


def average_ranks(x):
    order = sorted(range(len(x)), key=x.__getitem__)
    result = [0.0] * len(x)
    i = 0
    while i < len(x):
        j = i + 1
        while j < len(x) and x[order[j]] == x[order[i]]:
            j += 1
        for k in order[i:j]:
            result[k] = (i + j - 1) / 2
        i = j
    return torch.tensor(result, dtype=torch.float64)


def bind_pair(runtime, platform, rank, collective):
    # The vendor P800 build routes "nccl" through XCCL. Never infer the
    # accelerator from a CUDA-compatible API or switch routes on failure.
    routes = {"ascend": ("hccl", "flagcx"), "ppu": ("nccl",), "kunlun": ("nccl", "flagcx")}
    if collective not in routes.get(platform, ()):
        raise ValueError("unsupported platform / collective pair")
    dev = bind_runtime_device(runtime, platform, rank)
    if runtime.device_count() != 2:
        raise ValueError("mask exactly one pair")
    vendor = getattr(torch, dev.type)
    if platform == "kunlun":
        from p800_pair import checked_chip

        chip = checked_chip(vendor)
    else:
        chip = vendor.get_device_name(rank)
        if platform == "ppu" and "PPU" not in chip.upper():
            raise ValueError("PPU identity required; a generic CUDA device is not accepted")
    return dev, vendor, chip


def run(a):
    from transformers import (
        AutoModel,
        AutoModelForCausalLM,
        AutoProcessor,
        AutoTokenizer,
    )

    rank = int(os.environ["LOCAL_RANK"])
    if int(os.environ["WORLD_SIZE"]) != 2 or int(os.environ["RANK"]) != rank:
        raise ValueError("requires a single local pair")
    torch.set_num_threads(2)
    torch.manual_seed(1203)
    if a.platform in ("ascend", "ppu", "kunlun"):
        sys.path.insert(0, str(a.runtime_root.resolve()))
        import runtime

        dev, vendor, chip = bind_pair(runtime, a.platform, rank, a.collective)
    else:
        vendor = torch.cuda
        if (
            not torch.version.cuda
            or vendor.device_count() != 2
            or "A100" not in vendor.get_device_name(rank)
            or a.collective != "nccl"
        ):
            raise ValueError("an isolated NVIDIA A100 pair using NCCL is required")
        vendor.set_device(rank)
        dev = torch.device("cuda", rank)
        chip = vendor.get_device_name(rank)
    if a.collective == "flagcx":
        import flagcx  # noqa: F401
    dist.init_process_group(a.collective, timeout=timedelta(minutes=6))
    visual, causal = a.model == "qwen-vl", a.model == "onerec"
    model, info = (AutoModelForCausalLM if causal else AutoModel).from_pretrained(
        a.weights,
        local_files_only=True,
        torch_dtype=torch.bfloat16,
        attn_implementation="eager",
        output_loading_info=True,
    )
    cfg = getattr(model.config, "text_config", model.config)
    if (
        info["missing_keys"]
        or info["mismatched_keys"]
        or info.get("error_msgs")
        or (cfg.hidden_size, cfg.num_hidden_layers)
        != ((1024, 28) if a.model == "qwen-text" else (4096, 36))
        or model.config.model_type != ("qwen3_vl" if visual else "qwen3")
    ):
        raise ValueError("wrong or incomplete checkpoint")
    base_count = sum(p.numel() for p in model.parameters())
    adapters = 0
    if visual:
        model.requires_grad_(False)
        for name, module in list(model.language_model.named_modules()):
            if isinstance(module, nn.Linear):
                parent, _, leaf = name.rpartition(".")
                setattr(
                    model.language_model.get_submodule(parent), leaf, Adapter(module)
                )
                adapters += 1
        if adapters != 7 * cfg.num_hidden_layers:
            raise ValueError(f"incomplete all-linear decoder coverage: {adapters}")
    else:
        model.requires_grad_(True)
    model.to(dev)
    params = [(n, p) for n, p in model.named_parameters() if p.requires_grad]
    nparams = sum(p.numel() for _, p in params)
    if not visual and nparams != base_count:
        raise ValueError("a backbone parameter was frozen")
    owners, sizes = {}, [0, 0]
    for name, p in sorted(params, key=lambda x: -x[1].numel()):
        owner = min(range(2), key=sizes.__getitem__)
        owners[name] = owner
        sizes[owner] += p.numel()
    masters = {
        n: nn.Parameter(p.detach().cpu().float().clone())
        for n, p in params
        if owners[n] == rank
    }
    tok = (
        AutoProcessor.from_pretrained(a.weights, local_files_only=True)
        if visual
        else AutoTokenizer.from_pretrained(
            a.weights, local_files_only=True, padding_side="left"
        )
    )
    lr = 2e-4 if causal else 5e-5 if visual else 6e-6
    wd = 0.1 if causal else 0.0
    betas = (0.9, 0.95) if causal else (0.9, 0.999)
    opt = torch.optim.AdamW(
        masters.values(), lr=lr, weight_decay=wd, betas=betas, foreach=False
    )
    train, held = read_rows(a.train), read_rows(a.held)[: a.eval_rows]
    if (
        a.batch < 2
        or a.accum < 1
        or a.batch % (2 * a.accum)
        or (causal and a.accum != 1)
    ):
        raise ValueError("invalid batch / gradient accumulation")
    if a.epochs is not None and (
        a.model != "qwen-text" or a.steps is not None or a.epochs < 1
    ):
        raise ValueError(
            "epoch recipe is for text embedding; choose --epochs or --steps"
        )
    if a.epochs:
        if a.epochs < 1:
            raise ValueError("epochs must be positive")
        epoch_batches = len(train) // a.batch
        a.steps = a.epochs * epoch_batches
        schedule = []
        for epoch in range(a.epochs):
            indices = list(range(len(train)))
            random.Random(1203 + epoch).shuffle(indices)
            schedule.extend(indices[: epoch_batches * a.batch])
    else:
        if a.steps is None:
            raise ValueError("supply steps or epochs")
        schedule = list(range(a.steps * a.batch))
    warm = 500 if causal else math.ceil(a.steps * 0.05) if visual else 0

    def key(row):
        return (
            (row["query"], row["document"])
            if not causal
            else json.dumps(row, sort_keys=True)
        )

    if (
        a.steps < 1
        or (not a.epochs and len(train) < a.steps * a.batch)
        or len(held) < 2
        or {key(train[i]) for i in set(schedule)} & set(map(key, held))
    ):
        raise ValueError("need distinct train/held-out inputs and enough records")

    def embedding(items, images=False, root=None):
        if visual:
            from PIL import Image

            prompts = []
            for s in items:
                content = (
                    [{"type": "image"}] if images else [{"type": "text", "text": s}]
                )
                chat = [
                    {
                        "role": "system",
                        "content": [
                            {"type": "text", "text": "Represent the user's input."}
                        ],
                    },
                    {"role": "user", "content": content},
                ]
                prompts.append(
                    tok.apply_chat_template(
                        chat, tokenize=False, add_generation_prompt=True
                    )
                )
            pixels = None
            if images:
                pixels = []
                for s in items:
                    with Image.open(root / s) as im:
                        img = im.convert("RGB")
                        img.thumbnail((384, 384))
                        pixels.append(img)
            inputs = tok(text=prompts, images=pixels, padding=True, return_tensors="pt")
        else:
            inputs = tok(
                items,
                padding=True,
                truncation=True,
                max_length=128,
                return_tensors="pt",
            )
        inputs = inputs.to(dev)
        output = model(**inputs, use_cache=False).last_hidden_state
        idx = (
            inputs.attention_mask.shape[1]
            - 1
            - inputs.attention_mask.flip(1).long().argmax(1)
        )
        return F.normalize(
            output[torch.arange(len(items), device=dev), idx].float(), dim=-1
        )

    def sft(row):
        def content(v):
            if isinstance(v, str):
                return v
            if isinstance(v, list) and all(
                isinstance(s, dict) and s.get("type") == "text" for s in v
            ):
                return "".join(s["text"] for s in v)
            raise ValueError("unsupported conversation content")

        row = [{"role": r["role"], "content": content(r["content"])} for r in row]
        if row[-1]["role"] != "assistant" or not row[-1]["content"].strip():
            raise ValueError("missing assistant answer")
        ids = tok.apply_chat_template(
            row, tokenize=True, add_generation_prompt=False, return_dict=False
        )
        ids = torch.tensor(ids[-256:], device=dev).reshape(1, -1)
        if ids.numel() < 3:
            raise ValueError("empty conversation")
        return model(input_ids=ids, labels=ids, use_cache=False).loss, ids.numel() - 1

    @torch.no_grad()
    def evaluate():
        model.eval()
        if causal:
            total = n = 0
            for row in held:
                l, k = sft(row)
                total += float(l) * k
                n += k
            result = {"token_nll": total / n, "tokens": n}
        else:

            def encode(field):
                bs = 2 if visual else 12
                return torch.cat(
                    [
                        embedding(
                            [r[field] for r in held[i : i + bs]],
                            visual and field == "document",
                            a.held.parent,
                        ).cpu()
                        for i in range(0, len(held), bs)
                    ]
                )

            q, d = encode("query"), encode("document")
            if visual:
                ranks = (q @ d.T).argsort(descending=True)
                pos = (ranks == torch.arange(len(q))[:, None]).nonzero()[:, 1] + 1
                result = {
                    "caption_to_image_recall_at_1": float((pos == 1).float().mean()),
                    "mrr": float((1 / pos.float()).mean()),
                }
            else:
                corr = torch.corrcoef(
                    torch.stack(
                        [
                            average_ranks((q * d).sum(1).tolist()),
                            average_ranks([r["score"] for r in held]),
                        ]
                    )
                )[0, 1]
                result = {"spearman": float(corr)}
        if not all(math.isfinite(v) for v in result.values()):
            raise ValueError("invalid evaluation")
        return result

    print(f"rank={rank} loaded {a.model}; {nparams} trainable", flush=True)
    start = fingerprint(params)
    before = evaluate()
    trace = []
    maxerr = 0.0
    elapsed = []
    for k in range(a.steps):
        vendor.synchronize()
        tic = time.monotonic()
        model.train()
        model.zero_grad(set_to_none=True)
        opt.zero_grad(set_to_none=True)
        rows = [train[i] for i in schedule[k * a.batch : (k + 1) * a.batch]]
        local = rows[rank * a.batch // 2 : (rank + 1) * a.batch // 2]
        if causal:
            # Each rank has one or more examples; weight by actual target tokens.
            losses = [sft(r) for r in local]
            count = torch.tensor(
                [sum(n for _, n in losses)], dtype=torch.float32, device=dev
            )
            dist.all_reduce(count)
            loss = sum(l * n for l, n in losses) * (2 / count.squeeze())
            loss.backward()
        else:
            loss = torch.zeros((), device=dev)
            width = len(rows) // a.accum
            for off in range(0, len(rows), width):
                micro = rows[off : off + width]
                part = micro[rank * width // 2 : (rank + 1) * width // 2]
                q = embedding([r["query"] for r in part])
                d = embedding([r["document"] for r in micro], visual, a.train.parent)
                objective = (
                    F.cross_entropy(
                        q @ d.T / (0.1 if visual else 0.01),
                        torch.arange(len(part), device=dev) + rank * len(part),
                    )
                    / a.accum
                )
                objective.backward()
                loss += objective.detach()
        raw, observed = [], []
        norm2 = 0.0
        for n, p in params:
            if p.grad is None:
                raise ValueError(f"unused tensor {n}")
            g = p.grad.detach().reshape(-1)
            raw.append(g[g.numel() // 2 : g.numel() // 2 + 1].float().clone())
            local_master = masters.get(n)
            if local_master is not None:
                local_master.grad = torch.empty_like(local_master)
            for j in range(0, g.numel(), 8 << 20):
                part = g[j : j + (8 << 20)].float().clone()
                dist.all_reduce(part)
                part.mul_(0.5)
                mid = g.numel() // 2 - j
                if 0 <= mid < part.numel():
                    observed.append(part[mid : mid + 1].clone())
                if local_master is not None:
                    local_master.grad.view(-1)[j : j + part.numel()].copy_(part)
            p.grad = None
            if local_master is not None:
                norm2 += float(local_master.grad.norm()) ** 2
        sample = torch.cat(raw)
        peers = [torch.empty_like(sample) for _ in range(2)]
        dist.all_gather(peers, sample)
        actual = torch.cat(observed).cpu()
        oracle = (peers[0].cpu() + peers[1].cpu()) * 0.5
        torch.testing.assert_close(actual, oracle, atol=1e-7, rtol=1e-5)
        maxerr = max(maxerr, float((actual - oracle).abs().max()))
        scalar = torch.tensor([norm2, float(loss.detach()) / 2], device=dev)
        dist.all_reduce(scalar)
        norm = math.sqrt(float(scalar[0]))
        global_loss = float(scalar[1])
        if not math.isfinite(norm) or not math.isfinite(global_loss) or norm == 0:
            raise ValueError("invalid full update")
        for p in masters.values():
            p.grad.mul_(min(1.0, 1.0 / (norm + 1e-6)))
        factor = (
            (k + 1) / warm
            if k < warm
            else (
                (0.75 + 0.25 * math.cos(math.pi * (k - warm) / (5000 - warm)))
                if causal
                else min(1.0, (a.steps - k) / max(1, a.steps - warm))
            )
        )
        opt.param_groups[0]["lr"] = lr * factor
        opt.step()
        with torch.no_grad():
            for n, p in params:
                if owners[n] == rank:
                    p.copy_(masters[n])
                dist.broadcast(p, src=owners[n])
        trace.append(
            {
                "step": k + 1,
                "global_loss": global_loss,
                "gradient_l2_before_clip": norm,
                "lr": lr * factor,
            }
        )
        vendor.synchronize()
        duration = torch.tensor([time.monotonic() - tic], device=dev)
        dist.all_reduce(duration, op=dist.ReduceOp.MAX)
        elapsed.append(float(duration))
        print(f"rank={rank} step={k + 1} loss={global_loss:.6f}", flush=True)
    after = evaluate()
    end = fingerprint(params)
    dist.destroy_process_group()
    if end == start:
        raise ValueError("no trainable parameters changed")
    a.out.mkdir(exist_ok=True, parents=True)
    receipt = {
        "model": a.model,
        "rank": rank,
        "chip": chip,
        "backend": a.collective,
        "mode": "language_all_linear_lora_r8_alpha32" if visual else "full",
        "base_parameters": base_count,
        "trainable_parameters": nparams,
        "trainable_tensors": len(params),
        "adapter_modules": adapters,
        "steps": a.steps,
        "global_batch": a.batch,
        "train_rows": a.steps * a.batch,
        "held_rows": len(held),
        "epochs": a.epochs,
        "accumulation": a.accum,
        "distinct_train_indices": len(set(schedule)),
        "data_sha256": {
            s: hashlib.sha256(path.read_bytes()).hexdigest()
            for s, path in [("train", a.train), ("held", a.held)]
        },
        "optimizer": "AdamW FP32 CPU masters",
        "betas": betas,
        "weight_decay": wd,
        "base_lr": lr,
        "warmup": warm,
        "grad_clip": 1.0,
        "early_stop": False,
        "before": before,
        "after": after,
        "initial_sha256": start,
        "final_sha256": end,
        "max_sampled_gradient_error": maxerr,
        "steps_observed": trace,
        "train_step_seconds": elapsed,
        "post_first_examples_per_second": (a.steps - 1) * a.batch / sum(elapsed[1:])
        if a.steps > 1
        else None,
    }
    with (a.out / f"rank-{rank}.json").open("x") as f:
        json.dump(receipt, f, indent=2, allow_nan=False)


def verify(path):
    rows = [json.loads((path / f"rank-{i}.json").read_text()) for i in (0, 1)]
    for i, r in enumerate(rows):
        if (
            r.pop("rank") != i
            or r["initial_sha256"] == r["final_sha256"]
            or len(r["steps_observed"]) != r["steps"]
        ):
            raise ValueError("incomplete or unchanged update")
        expected = {"onerec": 8391013376, "qwen-text": 595776512}
        if r["model"] == "qwen-vl":
            if (r["adapter_modules"], r["trainable_parameters"], r["mode"]) != (
                252,
                21823488,
                "language_all_linear_lora_r8_alpha32",
            ):
                raise ValueError("incomplete adapter coverage")
        elif (
            r["model"] not in expected
            or r["mode"] != "full"
            or r["trainable_parameters"] != expected[r["model"]]
            or r["trainable_parameters"] != r["base_parameters"]
        ):
            raise ValueError("incomplete checkpoint update")
    metric_delta = {}
    for stage in ("before", "after"):
        left, right = [r[stage] for r in rows]
        if left.keys() != right.keys():
            raise ValueError("different held-out metrics")
        for key in left:
            if key == "token_nll":
                # The scalar is a weighted mean of FP32 loss kernels, not model
                # state. Permit eight FP32 ULPs; never relax either weight hash.
                x = torch.tensor(left[key], dtype=torch.float32)
                ulp = float(torch.nextafter(x, torch.tensor(float("inf"))) - x)
                delta = abs(left[key] - right[key])
                if (
                    not all(math.isfinite(z) for z in (left[key], right[key]))
                    or delta > 8 * ulp
                ):
                    raise ValueError("held-out token NLL disagreement")
                metric_delta[stage] = delta
                right[key] = left[key]
    if rows[0] != rows[1]:
        raise ValueError("rank receipts or final weights differ")
    return dict(ranks=2, heldout_nll_max_rank_delta=metric_delta, **rows[0])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    t = sub.add_parser("train")
    t.add_argument("--model", choices=["qwen-text", "qwen-vl", "onerec"], required=True)
    for key in ("weights", "train", "held"):
        t.add_argument("--" + key, type=Path, required=True)
    t.add_argument(
        "--runtime-root", type=Path, default=Path("dev/device-context/prototype")
    )
    t.add_argument("--platform", choices=["ascend", "ppu", "kunlun", "a100"], default="ascend")
    t.add_argument("--collective", choices=["hccl", "flagcx", "nccl"], required=True)
    horizon = t.add_mutually_exclusive_group(required=True)
    for arg in ("steps", "epochs"):
        horizon.add_argument("--" + arg, type=int)
    t.add_argument("--accum", type=int, default=1)
    for arg in ("batch", "eval-rows"):
        t.add_argument("--" + arg, type=int, required=True)
    for cmd in (t, sub.add_parser("verify")):
        cmd.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.action == "train":
        run(a)
    else:
        print(json.dumps(verify(a.out), indent=2, allow_nan=False))
