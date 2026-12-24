"""Replay a released OneRec weight shard on two P800 devices. No training data or optimizer."""
import argparse
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path

import torch
import torch.distributed as dist
from safetensors import safe_open
from p800_pair import checked_chip

SHA = [
    "54144c8a0fccb57ace38e288dd507401d6e6c89fabcc616748cb09db059964ca",
    "9c6bcb75cc225008d937c3ce875f4b5c90db45b0cdf0db9b2ef2bf80a301ed6c",
    "dec154ac50baceb71093e6cb1e60cfcb3218d91e4eafc5d7fe371fac4564af0b",
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("weights", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--shard", type=int, choices=range(3), required=True)
    args = p.parse_args()
    rank = int(os.environ["RANK"])
    if int(os.environ["WORLD_SIZE"]) != 2 or int(os.environ["LOCAL_RANK"]) != rank:
        raise ValueError("expected two local ranks")
    torch.cuda.set_device(rank)
    chip = checked_chip(torch.cuda)
    file = args.weights / f"model-{args.shard:05d}-of-00003.safetensors"
    sha = hashlib.sha256()
    with file.open("rb") as handle:
        for buf in iter(lambda: handle.read(4 << 20), b""):
            sha.update(buf)
    if sha.hexdigest() != SHA[args.shard]:
        raise ValueError("OneRec-8B shard checksum mismatch")
    dist.init_process_group("nccl", timeout=timedelta(seconds=90))
    nbytes = blocks = count = 0
    try:
        with safe_open(file, framework="pt", device="cpu") as checkpoint:
            for key in sorted(checkpoint.keys()):
                t = checkpoint.get_tensor(key)
                for chunk in t.view(torch.uint8).flatten().split(16 << 20):
                    src = blocks % 2
                    packet = chunk.to(rank) if rank == src else torch.empty_like(chunk, device=f"cuda:{rank}")
                    dist.broadcast(packet, src=src)
                    if not torch.equal(packet.cpu(), chunk):
                        raise ValueError("weight bytes differ after broadcast")
                    nbytes += chunk.numel()
                    blocks += 1
                count += 1
        if min(count, blocks, nbytes) < 1:
            raise ValueError("empty weight shard")
        dist.barrier()
    finally:
        dist.destroy_process_group()
    with (args.output / f"rank-{rank}.json").open("x") as f:
        json.dump(dict(model="OneRec-8B", scope="checkpoint broadcast only", chip=chip,
                       rank=rank, shard=args.shard, sha256=sha.hexdigest(), bytes=nbytes,
                       tensors=count, broadcasts=blocks, mismatches=0), f, indent=2)


if __name__ == "__main__":
    main()
