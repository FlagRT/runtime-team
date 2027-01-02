"""Opt-in two-replica gradient sync, without persistent DDP buckets."""
import torch
import torch.distributed as dist


@torch.no_grad()
def sync_and_clip(params, max_norm, *, chunk_bytes=32 << 20):
    """Run once per accumulated step, immediately before the optimizer.

    Both replicas must load the same checkpoint in the same parameter order.
    Reject divergent participation before launching any per-gradient collectives.
    """
    params = list(params)
    if not params or dist.get_world_size() != 2 or chunk_bytes < 4 or max_norm <= 0:
        raise ValueError("expected two replicas, nonempty parameters and positive clipping")
    grads = [p.grad for p in params]
    flags = [0 if g is None else
             1 if g.layout == torch.strided and g.is_contiguous() and g.is_floating_point()
             else 3 for g in grads]
    mask = torch.tensor(flags, device=params[0].device, dtype=torch.int32)
    dist.all_reduce(mask)
    used = mask.tolist()
    if 2 not in used or any(n not in (0, 2) for n in used):
        raise RuntimeError("missing, unsupported or asymmetric gradients")
    for g in grads:
        if g is None:
            continue
        for piece in g.view(-1).split(chunk_bytes // g.element_size()):
            dist.all_reduce(piece)
            piece.mul_(0.5)
    return torch.nn.utils.clip_grad_norm_(params, max_norm, error_if_nonfinite=True,
                                         foreach=False)
