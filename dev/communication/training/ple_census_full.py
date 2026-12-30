"""Two-card PLE on the published Census benchmark (Tang et al. §5.2; Ma et al. §6.3).

One fixed training seed for functional verification, not the papers' hyperparameter search.
Use only the UCI Census Income (KDD) archive; never generate samples to pad a batch.
"""

import argparse
import csv
import hashlib
import json
import os
import tarfile
import zipfile
from pathlib import Path

import numpy as np
import torch
import torch.distributed as dist
from tabular_case import Extraction
from tabular_validation import auc
from torch import nn
from torch.nn import functional as F

UCI = "54fd206becffcfaf099544c3938c681d64a65709800c94c00a4fba0a00df10c9"
NUM = [0, 5, 16, 17, 18, 30, 39]
CAT = [i for i in range(41) if i not in NUM and i not in (4, 7, 24)]


def dataset(archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != UCI:
        raise ValueError("expected original UCI Census Income (KDD) archive")
    voc = [{} for _ in CAT]
    items = {}
    with (
        zipfile.ZipFile(archive) as z,
        z.open("census.tar.gz") as gz,
        tarfile.open(fileobj=gz, mode="r|gz") as tar,
    ):
        for member in tar:
            if member.name not in ("census-income.data", "census-income.test"):
                continue
            train = member.name.endswith("data")
            if not train and True not in items:
                raise ValueError("train schema must be fitted before test")
            n = 199523 if train else 99762
            nums = np.empty((n, len(NUM)), np.float32)
            cats = np.empty((n, len(CAT)), np.int32)
            y = np.empty((n, 2), np.float32)
            count = 0
            stream = tar.extractfile(member)
            for i, row in enumerate(
                csv.reader((s.decode("ascii") for s in stream), skipinitialspace=True)
            ):
                if len(row) != 42:
                    raise ValueError("bad Census record")
                v = row[41].strip().rstrip(".")
                if v not in ("- 50000", "50000+"):
                    raise ValueError("bad Census label")
                nums[i] = [float(row[j]) for j in NUM]
                for k, j in enumerate(CAT):
                    val = row[j].strip()
                    cats[i, k] = (
                        voc[k].setdefault(val, len(voc[k]) + 1)
                        if train
                        else voc[k].get(val, 0)
                    )
                y[i] = [v == "50000+", row[7].strip() == "Never married"]
                count += 1
            if count != n:
                raise ValueError("incomplete Census split")
            items[train] = (nums, cats, y)
    mu = items[True][0].mean(0, dtype=np.float64)
    sd = items[True][0].std(0, dtype=np.float64)
    sd[sd == 0] = 1.0
    dims = [len(v) + 1 for v in voc]
    offsets = np.cumsum([len(NUM)] + dims[:-1])

    def encode(part):
        nums, cats, y = items[part]
        x = np.zeros((len(y), len(NUM) + sum(dims)), np.float32)
        x[:, : len(NUM)] = (nums - mu) / sd
        x[np.arange(len(x))[:, None], cats + offsets] = 1
        return torch.from_numpy(x), torch.from_numpy(y)

    return encode(True), encode(False)


class Model(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.first = Extraction(n, False)
        self.last = Extraction(32, True)
        self.heads = nn.ModuleList(nn.Linear(32, 1) for _ in range(2))

    def forward(self, x):
        return torch.cat(
            [h(v) for h, v in zip(self.heads, self.last(self.first([x, x, x])))], 1
        )


def sha(model):
    h = hashlib.sha256()
    for p in model.parameters():
        h.update(p.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


@torch.no_grad()
def evaluate(model, x, y, idx, device):
    model.eval()
    scores = torch.cat([model(x[t].to(device)).cpu() for t in idx.split(1024)])
    return [auc(y[idx, k].tolist(), scores[:, k].tolist()) for k in range(2)]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--device", choices=["ppu", "ascend", "kunlun", "cpu"], default="ppu")
    p.add_argument("--trace-gradients", action="store_true",
                   help="use explicit synchronous DDP allreduce and capture it with FlagPerf")
    a = p.parse_args()
    rank = int(os.environ["LOCAL_RANK"])
    if int(os.environ["WORLD_SIZE"]) != 2 or int(os.environ["RANK"]) != rank:
        raise ValueError("two local ranks required")
    torch.set_num_threads(1)
    torch.manual_seed(42)
    if a.device in ("ppu", "kunlun"):
        if torch.cuda.device_count() != 2:
            raise ValueError("expected two assigned accelerator devices")
        torch.cuda.set_device(rank)
        dev = torch.device("cuda", rank)
        chip = torch.cuda.get_device_name(rank)
        if a.device == "kunlun":
            from p800_pair import checked_chip

            chip = checked_chip(torch.cuda)
        elif "PPU" not in chip.upper():
            raise ValueError(f"expected two PPU devices, got {chip}")
    elif a.device == "ascend":
        import torch_npu  # noqa: F401 -- register NPU devices and HCCL

        if torch.npu.device_count() != 2:
            raise ValueError("expected two assigned Ascend devices")
        torch.npu.set_device(rank)
        dev = torch.device("npu", rank)
        chip = torch.npu.get_device_name(rank)
        if "910" not in chip:
            raise ValueError("expected an Ascend 910-series pair")
    else:
        dev = torch.device("cpu")
        chip = "CPU control"
    (x, y), (xe, ye) = dataset(a.archive)
    held = torch.randperm(len(ye), generator=torch.Generator().manual_seed(42))
    val, test = held.chunk(2)
    # The locked P800 PyTorch build registers native XCCL under the nccl name.
    backend = {"ppu": "nccl", "kunlun": "nccl", "ascend": "hccl", "cpu": "gloo"}[a.device]
    dist.init_process_group(backend)
    recorder = None
    try:
        model = nn.parallel.DistributedDataParallel(
            Model(x.shape[1]).to(dev), device_ids=[rank] if a.device != "cpu" else None
        )
        initial = sha(model.module)
        if a.trace_gradients:
            from ple_comm import ObservedGradients
            recorder = ObservedGradients(model, a.out, rank)
            recorder.probe.install()
        opt = torch.optim.Adam(model.parameters(), lr=0.001, foreach=False)
        history = []
        best = None
        peak = -1.0
        steps = 0
        seen = 0
        for epoch in range(3):
            model.train()
            order = torch.randperm(
                len(y), generator=torch.Generator().manual_seed(42 + epoch)
            )
            for batch in order.split(512):
                which = batch[rank::2]
                opt.zero_grad(set_to_none=True)
                pred = model(x[which].to(dev))
                loss = F.binary_cross_entropy_with_logits(
                    pred, y[which].to(dev), reduction="sum"
                ) / len(batch)
                # Two tasks and two DDP ranks: (local_sum / (2*global_rows))*2.
                if recorder:
                    recorder.step = steps + 1
                loss.backward()
                if recorder:
                    recorder.step = 0
                opt.step()
                steps += 1
                seen += len(which)
            va = evaluate(model.module, xe, ye, val, dev)
            history.append(va)
            if va[0] > peak:
                peak = va[0]
                best = {
                    k: v.detach().cpu().clone()
                    for k, v in model.module.state_dict().items()
                }
                selected = epoch + 1
            if rank == 0:
                print("epoch", epoch + 1, "validation_auc", va, flush=True)
        final = sha(model.module)
        model.module.load_state_dict(best)
        te = evaluate(model.module, xe, ye, test, dev)
        selected_hash = sha(model.module)
        checks = bytes.fromhex(initial + final + selected_hash)
        local = torch.tensor(list(checks) + [steps], dtype=torch.int32, device=dev)
        peers = [torch.empty_like(local) for _ in range(2)]
        dist.all_gather(peers, local)
        total = torch.tensor([seen], device=dev, dtype=torch.int64)
        dist.all_reduce(total)
        if not torch.equal(*peers) or initial == final or total.item() != 3 * 199523:
            raise ValueError("DDP gate failed")
        result = {
            "rank": rank,
            "chip": chip,
            "backend": dist.get_backend(),
            "platform": a.device,
            "rank_examples": seen,
            "global_train_rows": len(y),
            "validation_rows": len(val),
            "test_rows": len(test),
            "epochs": 3,
            "steps": steps,
            "selected_epoch": selected,
            "validation_auc": history,
            "test_auc": te,
            "initial_digest": initial,
            "final_digest": final,
            "selected_digest": selected_hash,
        }
    finally:
        if recorder:
            recorder.close()
        dist.destroy_process_group()
    if a.trace_gradients:
        result["gradient_elements"] = sum(p.numel() for p in model.parameters() if p.requires_grad)
    with (a.out / f"rank-{rank}.json").open("x") as f:
        json.dump(result, f, indent=2)


if __name__ == "__main__":
    main()
