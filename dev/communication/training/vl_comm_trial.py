"""Bounded communication trial only. Do not use for training or checkpoint export.

The pinned FlagScale trainer logs save messages even when the weight writer
is disabled. This trial keeps rank receipts and metrics only. Torchrun only."""
import inspect
import itertools
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import torch
import torch_npu
import torch.distributed as dist
from flagprof.probes.communication import CommunicationProbe
import retrieval_rank_gate as gate
from replica_sync import sync_and_clip

root = Path(os.environ["COMM_TRIAL"])
rank = int(os.environ["LOCAL_RANK"])
trainer = gate.trainer
train, evaluate = trainer.train_epoch, trainer.evaluate_epoch
phase = "init"
updates = int(os.environ.get("COMM_UPDATES_PER_EPOCH", "1"))
if not 1 <= updates <= 16:
    raise ValueError("expected 1..16 updates per epoch")
step = 0


class Window:
    def __init__(self, loader, batches):
        self.loader, self.dataset, self.batches = loader, loader.dataset, batches

    def __iter__(self):
        n = 0
        for batch in itertools.islice(self.loader, self.batches):
            if not batch or {len(field) for field in batch.values()} != {8}:
                raise RuntimeError("incomplete batch")
            n += 1
            yield batch
        if n != self.batches:
            raise RuntimeError("incomplete trial")


def replicate(model, **kwargs):
    if dist.get_world_size() != 2 or kwargs["broadcast_buffers"]:
        raise ValueError("expected exactly two replicas and no broadcast buffers")
    with torch.no_grad():
        for param in model.parameters():
            for chunk in param.view(-1).split((32 << 20) // param.element_size()):
                dist.broadcast(chunk, src=0)
    digest = gate.weight_digest(model.parameters())
    local = torch.tensor(list(digest), dtype=torch.int32, device=next(model.parameters()).device)
    peers = [torch.empty_like(local) for _ in range(2)]
    dist.all_gather(peers, local)
    if not torch.equal(*peers):
        raise RuntimeError("different initial models")
    print("initial replicas verified", flush=True)
    return model


def bounded_train(*args, **kwargs):
    global phase
    bound = inspect.signature(train).bind(*args, **kwargs)
    b = bound.arguments
    if b["grad_accum"] != 4 or b["task"] != "vl_embedding":
        raise ValueError("use the pinned four-microbatch VL training recipe")
    b["loader"] = Window(b["loader"], 4 * updates)
    clip, b["max_grad_norm"] = b["max_grad_norm"], 0.0
    norms = []

    def reset_peak():
        torch.npu.synchronize()
        torch.npu.reset_peak_memory_stats()

    def before_step(*_):
        global phase, step
        step += 1
        phase = "sync"
        norm = sync_and_clip(b["trainable"], clip)
        phase = "train"
        norms.append(norm.item())

    def after_step(*_):
        # Close the memory window before the diagnostic device-to-host copies.
        torch.npu.synchronize()
        peak = torch.npu.max_memory_allocated()
        digest = gate.weight_digest(b["trainable"]).hex()
        row = dict(rank=rank, step=step, epoch=b["epoch"],
                   grad_norm=norms[-1], peak_allocated_bytes=peak, weights=digest)
        with (root / f"steps-{rank}.jsonl").open("a") as out:
            out.write(json.dumps(row, allow_nan=False) + "\n")
        print(f"rank={rank} step={step} peak_bytes={peak}", flush=True)
        reset_peak()

    phase = "train"
    reset_peak()
    hook = b["optimizer"].register_step_pre_hook(before_step)
    post = b["optimizer"].register_step_post_hook(after_step)
    try:
        return train(*bound.args, **bound.kwargs)
    finally:
        post.remove()
        hook.remove()
        phase = "idle"


def bounded_eval(model, processor, loader, *args, **kwargs):
    global phase
    phase = "eval"
    return evaluate(model, processor, Window(loader, 1), *args, **kwargs)


def emit(event):
    event.update(rank=rank, stage=phase)
    if phase == "sync":
        event["step"] = step
    stream.write(json.dumps(event) + "\n")


if __name__ == "__main__":
    context = SimpleNamespace(closed=False, diagnostic=None, current_scope=lambda: None,
                              probe_state=dict, writer=SimpleNamespace(emit=emit))
    manager = SimpleNamespace(context=context, state={"group_id": root.name, "probes": {}}, config={})
    probe = CommunicationProbe(manager, control=object())
    with (root / f"events-{rank}.jsonl").open("x", buffering=1) as stream:
        probe.install()
        try:
            with patch.object(trainer, "DDP", replicate), patch.object(trainer, "train_epoch", bounded_train), \
                    patch.object(trainer, "evaluate_epoch", bounded_eval), \
                    patch.object(trainer, "save_model", lambda *a, **kw: None):
                gate.main()
            if step != 3 * updates:
                raise RuntimeError("unexpected optimizer step count")
        finally:
            probe.uninstall()
