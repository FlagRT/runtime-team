"""Run the pinned FlagScale DDP trainer; attest each rank's actual optimizer and final weights."""
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

import torch
import torch.distributed as dist
from flagscale.train import train_retrieval as trainer
from flagscale.models.retrieval.qwen3_vl_embedding import Qwen3VLEmbeddingModel


def non_reentrant_checkpointing(adapter):
    # The vision and text forwards share language weights. Reentrant checkpointing
    # fires a reducer hook more than once in the same DDP backward on this path.
    adapter.backbone.gradient_checkpointing_enable(
        gradient_checkpointing_kwargs={"use_reentrant": False})
    adapter.disable_cache()
    return True


def weight_digest(params):
    digest = hashlib.sha256()
    for p in params:
        digest.update(str((tuple(p.shape), p.dtype)).encode())
        # Restrict host transfer size even for the embedding table of an 8B model.
        flat = p.detach().reshape(-1)
        for chunk in flat.split(1 << 20):
            digest.update(chunk.contiguous().view(torch.uint8).cpu().numpy())
    return digest.digest()


def main():
    create, save = trainer.build_optimizer, trainer.save_model
    state = {}

    def observe_optimizer(config, trainable, **kw):
        params = list(trainable)
        opt = create(config, params, **kw)
        state.update(params=params, initial=weight_digest(params), steps=0,
                     optimizer=type(opt).__name__)

        def counted(*args):
            state["steps"] += 1
        opt.register_step_post_hook(counted)
        return opt

    def observe_save(model, processor, output_dir, task, final=True, **kw):
        if final:
            if kw.get("sharded") or dist.get_world_size() != 2:
                raise ValueError("two full DDP replicas required")
            params = state["params"]
            final_digest = weight_digest(params)
            initial = state["initial"]
            local = torch.tensor(list(initial + final_digest) + [state["steps"]],
                                 dtype=torch.int32, device=params[0].device)
            peers = [torch.empty_like(local) for _ in range(2)]
            dist.all_gather(peers, local)
            if initial == final_digest or state["steps"] < 1 or not torch.equal(*peers):
                raise RuntimeError("weights unchanged, ranks disagree, or optimizer did not step")
            frozen_vision = {}
            if isinstance(trainer.unwrap_model(model), Qwen3VLEmbeddingModel):
                named = list(trainer.unwrap_model(model).backbone.named_parameters())
                visual = [p for name, p in named if "visual" in name.split(".")]
                if not visual or any(p.requires_grad for p in visual):
                    raise RuntimeError("expected the entire vision encoder to be frozen")
                frozen_vision = {"frozen_visual_parameters": sum(p.numel() for p in visual)}
            root = Path(output_dir)
            root.mkdir(parents=True, exist_ok=True)
            rank = dist.get_rank()
            with (root / f"comm-rank-{rank}.json").open("x") as handle:
                json.dump(dict(rank=rank, world_size=2, backend=dist.get_backend(),
                               chip=getattr(torch, params[0].device.type).get_device_name(params[0].device),
                               task=task, optimizer=state["optimizer"], steps=state["steps"],
                               trainable_parameters=sum(p.numel() for p in params),
                               initial_sha256=initial.hex(), final_sha256=final_digest.hex(), **frozen_vision),
                          handle, indent=2)
                handle.write("\n")
        return save(model, processor, output_dir, task, final=final, **kw)

    if int(os.environ.get("WORLD_SIZE", "0")) != 2:
        raise ValueError("use torchrun with exactly two ranks")
    with patch.object(trainer, "build_optimizer", observe_optimizer), \
         patch.object(trainer, "save_model", observe_save), \
         patch.object(Qwen3VLEmbeddingModel, "enable_gradient_checkpointing", non_reentrant_checkpointing):
        trainer.main()


if __name__ == "__main__":
    main()
