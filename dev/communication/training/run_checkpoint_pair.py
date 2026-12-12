"""Real checkpoint, real training rows, two ranks. Tune final RMSNorm only.

For retrieval, queries are sharded, both positive documents are encoded by
each rank: the other document is a real in-batch negative. Replicated document
work keeps its gradients in the objective without a differentiable gather.
Not a full fine-tune, convergence, scaling, or zero-redundancy benchmark.
"""
import argparse
from datetime import timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import sys

import torch
import torch.distributed as dist
from torch.nn import functional as F

from deepfm_train import bind_runtime_device


def digest(t):
    return hashlib.sha256(bytes(t.detach().float().cpu().contiguous().view(torch.uint8).tolist())).hexdigest()


def run(a):
    from transformers import AutoModel, AutoModelForCausalLM, AutoProcessor, AutoTokenizer
    sys.path.insert(0, str(a.runtime_root.resolve()))
    import runtime
    rank = int(os.environ["RANK"])
    if int(os.environ["WORLD_SIZE"]) != 2 or int(os.environ["LOCAL_RANK"]) != rank:
        raise ValueError("two local ranks required")
    device = bind_runtime_device(runtime, a.platform, rank)
    if runtime.device_count() != 2:
        raise ValueError("select only the intended pair")
    torch.manual_seed(1203)
    torch.set_num_threads(1)
    visual, causal = a.model == "qwen-vl", a.model == "onerec"
    kwargs = dict(local_files_only=True, torch_dtype=torch.bfloat16, attn_implementation="eager")
    factory = AutoModelForCausalLM if causal else AutoModel
    model, info = factory.from_pretrained(a.weights, output_loading_info=True, **kwargs)
    if info["missing_keys"] or info["mismatched_keys"] or info.get("error_msgs"):
        raise ValueError("checkpoint did not load all backbone weights")
    cfg = getattr(model.config, "text_config", model.config)
    expected = (4096, 36) if causal else ((4096, 36) if visual else (1024, 28))
    if ((cfg.hidden_size, cfg.num_hidden_layers) != expected or
            model.config.model_type != ("qwen3_vl" if visual else "qwen3")):
        raise ValueError("wrong checkpoint architecture")
    model.requires_grad_(False).to(device).train()
    norm = (model.model.norm if causal else model.language_model.norm if visual else model.norm)
    norm.float().requires_grad_(True)
    # FP32 master for small updates; keep decoder outputs compatible with BF16
    # LM head. This is the original checkpoint's RMSNorm, not a new random head.
    norm.register_forward_hook(lambda mod, args, output: output.to(torch.bfloat16))
    w = norm.weight
    tok = (AutoProcessor.from_pretrained(a.weights, local_files_only=True) if visual else
           AutoTokenizer.from_pretrained(a.weights, local_files_only=True, padding_side="left"))
    rows = json.loads(a.data.read_text())
    if a.steps < 1 or len(rows) < 2 * a.steps:
        raise ValueError("provide two distinct real train records per step")

    def emb(items, images=False):
        if visual:
            from PIL import Image
            contents = ([[{"type":"image"}]] * len(items) if images else
                        [[{"type":"text","text":s}] for s in items])
            chats = [[{"role":"system","content":[{"type":"text","text":"Represent the user's input."}]},
                      {"role":"user","content":c}] for c in contents]
            prompts = [tok.apply_chat_template(c, tokenize=False, add_generation_prompt=True) for c in chats]
            pixels = [Image.open(a.data.parent / s).convert("RGB") for s in items] if images else None
            inputs = tok(text=prompts, images=pixels, return_tensors="pt", padding=True)
        else:
            inputs = tok(items, return_tensors="pt", padding=True, truncation=True, max_length=96)
        inputs = inputs.to(device)
        result = model(**inputs, use_cache=False)
        mask = inputs["attention_mask"]
        idx = mask.shape[1] - 1 - mask.flip(1).long().argmax(1)
        return F.normalize(result.last_hidden_state[torch.arange(len(items),device=device),idx].float(),dim=-1)

    default = {"ascend":"hccl","kunlun":"flagcx","ppu":"nccl"}[a.platform]
    backend = a.collective or default
    if backend != default and (a.platform, backend) != ("ascend", "flagcx"):
        raise ValueError("unsupported platform / collective pair")
    if (a.platform, backend) == ("ascend", "flagcx"):
        import flagcx  # c10d extension provided by the locked consumer image
    dist.init_process_group(backend, timeout=timedelta(seconds=90))
    evidence = []
    initial = digest(w)
    base_lr = 2e-4 if causal else (5e-5 if visual else 6e-6)
    warm = 500 if causal else (max(1, math.ceil(a.steps*.05)) if visual else 0)
    optimizer = torch.optim.AdamW([w],lr=base_lr,betas=(.9,.95) if causal else (.9,.999),
                                  weight_decay=.1 if causal else 0.,foreach=False)
    try:
        for step in range(a.steps):
            pair = rows[2*step:2*step+2]
            optimizer.zero_grad(set_to_none=True)
            if causal:
                text = tok.apply_chat_template(pair[rank], tokenize=False, add_generation_prompt=False)
                ids = tok(text, return_tensors="pt", add_special_tokens=False,
                          truncation=True, max_length=96).input_ids.to(device)
                if ids.numel() < 2:
                    raise ValueError("empty SFT sequence")
                loss = model(input_ids=ids, labels=ids, use_cache=False).loss
            else:
                q = emb([pair[rank]["query"]])
                docs = emb([item["document"] for item in pair], images=visual)
                loss = F.cross_entropy(q @ docs.T / .05, torch.tensor([rank], device=device))
            loss.backward()
            raw = w.grad.detach().float().cpu().clone()
            getattr(torch,device.type).synchronize()
            dist.all_reduce(w.grad)
            getattr(torch,device.type).synchronize()
            w.grad.div_(2)
            mean = w.grad.detach().cpu().clone()
            grad_norm = torch.nn.utils.clip_grad_norm_([w], 1.)
            if not all(math.isfinite(float(v)) for v in (loss.detach(), grad_norm)) or not raw.isfinite().all():
                raise ValueError("invalid gradient or loss")
            # OneRec smoke uses the beginning of the 500-step author warmup.
            # Short retrieval runs use a bounded linear schedule after warmup.
            if step < warm:
                factor = (step + 1) / warm
            elif causal:
                # Source SFT horizon 5,000; cosine from 2e-4 down to 1e-4.
                fraction = min(1., (step - warm) / (5000 - warm))
                factor = .5 + .25 * (1 + math.cos(math.pi * fraction))
            else:
                factor = max((a.steps-step)/max(1,a.steps-warm),0.)
            optimizer.param_groups[0]["lr"] = base_lr * factor
            optimizer.step()
            evidence.append(dict(raw=raw,mean=mean,loss=float(loss.detach()),grad_norm=float(grad_norm)))
    finally:
        dist.destroy_process_group()
    final = digest(w)
    if initial == final:
        raise ValueError("no parameter update")
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/f"rank-{rank}.pt").open("xb") as f:
        torch.save(dict(rank=rank,chip=getattr(torch,device.type).get_device_name(rank),platform=a.platform,
                        model=a.model, backend=backend,steps=a.steps,trainable=w.numel(),initial=initial,final=final,
                        closed=True,trace=evidence),f)


def verify(out):
    r = [torch.load(out/f"rank-{i}.pt",map_location="cpu",weights_only=True) for i in (0,1)]
    a,b = r
    if ([a["rank"],b["rank"]] != [0,1] or not all(x["closed"] for x in r) or
        any(a[k]!=b[k] for k in ("chip","platform","backend","model","steps","trainable","initial","final")) or
        a["initial"]==a["final"] or not all(len(x["trace"])==a["steps"] for x in r)):
        raise ValueError("rank receipts disagree")
    errors=[]
    for x,y in zip(a["trace"],b["trace"]):
        expected=(x["raw"]+y["raw"])*.5
        for obs in (x,y):
            torch.testing.assert_close(obs["mean"],expected,rtol=1e-5,atol=1e-7)
            errors.append(float((obs["mean"]-expected).abs().max()))
    return {**{k:a[k] for k in ("chip","platform","backend","model","steps","trainable","final")},
            "max_gradient_mean_error":max(errors),"ranks":2,"closed":True,
            "scope":"final RMSNorm functional update; not full-model tuning"}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    runp=sub.add_parser("run")
    runp.add_argument("--model",choices=("qwen-text","qwen-vl","onerec"),required=True)
    runp.add_argument("--weights",type=Path,required=True)
    runp.add_argument("--data",type=Path,required=True)
    runp.add_argument("--platform",choices=("ascend","kunlun","ppu"),required=True)
    runp.add_argument("--collective",choices=("hccl","flagcx","nccl"))
    runp.add_argument("--runtime-root",type=Path,default=Path("dev/device-context/prototype"))
    runp.add_argument("--steps",type=int,default=4)
    for cmd in (runp,sub.add_parser("verify")):
        cmd.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.cmd=="run":
        run(args)
    else:
        print(json.dumps(verify(args.out),indent=2))
