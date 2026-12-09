"""Two-rank C14 component test. Run with torchrun inside the 910C training image."""
import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import torch
import torch.distributed as dist


def batch_key(step, requests):
    from flagscheduler.integrations.candidate_queue import choose_shortest_remaining

    pending = list(requests)
    order = []
    while pending:
        req = choose_shortest_remaining(pending, by_priority=True)
        pending.remove(req)
        order.append([req.request_id, req.num_tokens - req.num_computed_tokens])
    encoded = json.dumps([step, order], separators=(",", ":")).encode()
    return list(hashlib.sha256(encoded).digest())


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def consensus(device, key):
    value = torch.tensor(key, dtype=torch.int32, device=device)
    peers = [torch.empty_like(value) for _ in range(dist.get_world_size())]
    dist.all_gather(peers, value)
    return all(torch.equal(peers[0], peer) for peer in peers[1:])


def npu_profile(rank):
    import runtime
    from flagmemory.adapters.ascend import make_ascend_profile
    runtime.use("ascend")
    runtime.set_device(rank)
    torch.npu.current_stream(rank)
    return make_ascend_profile(torch_module=torch, backend=runtime.current(),
                                  stream_type=runtime.Stream, event_type=runtime.Event,
                                  device_index=rank, byte_limit=8 << 20)


def host_profile():
    """Real CPU storage and Gloo work; no claim about a device stream or HBM."""
    from flagmemory.caps.fake import FakeBackend

    class SynchronousHost(FakeBackend):
        def record_event(self, event, stream):
            super().record_event(event, stream)
            event.completed = True

    class HostAllocator:
        def __init__(self):
            self.live = {}

        def allocate(self, nbytes, device_index=0, *, stream):
            tensor = torch.empty(nbytes, dtype=torch.uint8)
            self.live[id(tensor)] = tensor
            return tensor

        def release(self, base_ref):
            del self.live[id(base_ref)]

    backend = SynchronousHost()
    return SimpleNamespace(bridge=backend, allocator=HostAllocator(), new_stream=backend.current_stream)


def exercise(rank, backend):
    from flagmemory.pool import PoolError, PoolForm, Purpose, ReusePolicy, TierSpec, create_pool

    host = backend == "gloo"
    device = torch.device("cpu") if host else torch.device("npu", rank)
    profile = host_profile() if host else npu_profile(rank)
    size = 4096
    pool = create_pool(profile.bridge, device_index=0 if host else rank, form=PoolForm.TENSOR,
                       base_allocator=profile.allocator, tier_spec=TierSpec(size, size, 2),
                       reuse=ReusePolicy(opportunistic=False), barrier_timeout_s=10)
    selected = profile.new_stream()
    sid = pool.register_stream(selected)

    def alloc():
        return pool.alloc_on_stream(size, stream_id=sid, purpose=Purpose.COMM_BUFFER)

    def drain():
        result = pool.drain_stream(timeout_s=10)
        check(not (result.recoverable_timeout or result.still_pending or result.quarantined_blocks),
              "pool drain incomplete")

    receipts = []
    for scenario in ("matching", "different_order", "peer_not_ready"):
        launched, stopped = [], None
        for step in range(3):
            requests = [SimpleNamespace(request_id=name, priority=0, num_tokens=n,
                                        num_computed_tokens=0) for name, n in [("a", 7), ("b", 13)]]
            if scenario == "different_order" and step == 1 and rank == 1:
                requests[1].num_tokens = 3
            same = consensus(device, batch_key(step, requests))
            ready = torch.tensor([int(not (scenario == "peer_not_ready" and step == 1 and rank == 1))],
                                 device=device, dtype=torch.int32)
            dist.all_reduce(ready, op=dist.ReduceOp.MIN)
            if not same or not ready.item():
                stopped = step
                break
            first = alloc()
            with (nullcontext() if host else selected.context()):
                payload = pool.access_block(first.block_id).view(torch.float32)
                payload.fill_(rank + 1)
                work = dist.all_reduce(payload, async_op=True)
                other = alloc()
                check(first.storage_id != other.storage_id, "live communication block reused")
                work.wait()
                if not host:
                    torch.npu.synchronize(rank)
                check((payload == 3).all().item(), "incorrect collective payload")
            del payload, work
            pool.free_block(first.block_id)
            drain()
            replacement = alloc()
            # I-12: COMM_BUFFER is accounted for but not recycled by the pool.
            check(replacement.storage_id != first.storage_id, "reserved storage recycled")
            try:
                pool.access_block(first.block_id)
            except PoolError:
                pass
            else:
                raise RuntimeError("stale lease remained accessible")
            pool.free_block(replacement.block_id)
            pool.free_block(other.block_id)
            drain()
            launched.append(step)
        expected = [0, 1, 2] if scenario == "matching" else [0]
        check(launched == expected and stopped == (None if scenario == "matching" else 1),
              "unexpected dispatch after stop or missing step")
        receipts.append(dict(case=scenario, launched=launched, stopped_before=stopped))
    pool.destroy_pool()
    check(not profile.allocator.live, "live buffers after close")
    return dict(rank=rank, backend=dist.get_backend(), device_type=device.type,
                payload_fp32_elements=size // 4, cases=receipts, live_after_close=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--backend", choices=("hccl", "gloo"), required=True)
    args = parser.parse_args()
    rank = int(os.environ["LOCAL_RANK"])
    check(int(os.environ["WORLD_SIZE"]) == 2 and int(os.environ["RANK"]) == rank,
          "single-host two-card case required")
    if args.backend == "hccl":
        import torch_npu  # noqa: F401
        torch.npu.set_device(rank)
    dist.init_process_group(args.backend, timeout=timedelta(seconds=50))
    try:
        result = exercise(rank, args.backend)
        dist.barrier()
        args.output.mkdir(exist_ok=True, parents=True)
        with (args.output / f"rank-{rank}.json").open("x") as receipt:
            receipt.write(json.dumps(result, indent=2) + "\n")
    finally:
        dist.destroy_process_group()


if __name__ == "__main__":
    main()
