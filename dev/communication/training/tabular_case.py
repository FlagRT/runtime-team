"""Small-width communication consumers, not paper accuracy reproductions.

PLE: progressive shared/task-specific experts. ESMM: joint click/purchase
probability over impressions. DLRM: sparse embeddings + lower-triangle dot
interactions. Dataset loaders never generate replacement samples.
"""
import csv
import hashlib
import io
from itertools import islice
import math
import tarfile
import zipfile

import torch
from torch import nn
from torch.nn import functional as F


class Extraction(nn.Module):
    def __init__(self, first, last):
        super().__init__()
        self.experts = nn.ModuleList(nn.Linear(first, 32) for _ in range(3))
        self.gates = nn.ModuleList(nn.Linear(first, n) for n in ([2, 2] if last else [2, 2, 3]))

    def forward(self, x):
        values = [F.relu(layer(t)) for layer, t in zip(self.experts, x)]
        groups = [[values[0], values[2]], [values[1], values[2]], values]
        return [(gate(t).softmax(-1).unsqueeze(-1) * torch.stack(group, 1)).sum(1)
                for gate, t, group in zip(self.gates, x, groups)]


class PLE(nn.Module):
    def __init__(self):
        super().__init__()
        self.first, self.last = Extraction(64, False), Extraction(32, True)
        self.heads = nn.ModuleList(nn.Linear(32, 1) for _ in range(2))

    def forward(self, x):
        tasks = self.last(self.first([x, x, x]))
        return torch.cat([head(t) for head, t in zip(self.heads, tasks)], 1)

    def loss(self, x, y):
        return F.binary_cross_entropy_with_logits(self(x), y)


class ESMM(nn.Module):
    def __init__(self):
        super().__init__()
        self.shared = nn.Embedding(len(ALI_FIELDS) * 256, 18)
        self.towers = nn.ModuleList(nn.Sequential(nn.Linear(len(ALI_FIELDS) * 18, 360), nn.ReLU(),
                                                  nn.Linear(360, 200), nn.ReLU(), nn.Linear(200, 80),
                                                  nn.ReLU(), nn.Linear(80, 2)) for _ in range(2))

    def forward(self, x):
        tokens = x.long().reshape(-1, len(ALI_FIELDS), 3)
        values = self.shared(tokens) * (tokens % 256 != 0).unsqueeze(-1)
        hidden = values.sum(2).flatten(1)
        logits = [tower(hidden) for tower in self.towers]
        return [v[:, 1] - v[:, 0] for v in logits]

    def loss(self, x, y):
        ctr, cvr = self(x)
        # P(click and purchase) = P(click) * P(purchase | click).
        joint = (ctr.sigmoid() * cvr.sigmoid()).clamp(1e-7, 1 - 1e-7)
        return F.binary_cross_entropy_with_logits(ctr, y[:, 0]) + F.binary_cross_entropy(joint, y[:, 1])


class DLRM(nn.Module):
    def __init__(self):
        super().__init__()
        self.bottom = nn.Sequential(nn.Linear(13, 32), nn.ReLU(), nn.Linear(32, 8), nn.ReLU())
        self.fields = nn.ModuleList(nn.Embedding(256, 8) for _ in range(26))
        self.top = nn.Sequential(nn.Linear(8 + 27 * 26 // 2, 32), nn.ReLU(), nn.Linear(32, 1))
        ix = torch.tril_indices(27, 27, offset=-1)
        self.register_buffer("tri", ix)

    def forward(self, x):
        dense = self.bottom(x[:, :13])
        v = torch.stack([dense] + [t(x[:, 13 + i].long()) for i, t in enumerate(self.fields)], 1)
        interactions = torch.bmm(v, v.transpose(1, 2))[:, self.tri[0], self.tri[1]]
        return self.top(torch.cat([dense, interactions], dim=1)).flatten()

    def loss(self, x, y):
        return F.binary_cross_entropy_with_logits(self(x), y[:, 0])


def hashed(pairs):
    vec = [0.] * 64
    for key, val in pairs:
        digest = hashlib.blake2s(f"{key}:{val}".encode(), digest_size=2).digest()
        vec[int.from_bytes(digest, "big") % 64] += 1.
    return vec


ALI_FIELDS = ("101","109_14","110_14","127_14","150_14","121","122","124","125","126",
              "127","128","129","205","206","207","210","216","508","509","702","853","301")


def samples(name, path, count, *, census_test=False):
    if name == "ple":
        with zipfile.ZipFile(path) as archive, archive.open("census.tar.gz") as nested, \
                tarfile.open(fileobj=nested, mode="r:gz") as tar:
            for member in tar:
                if member.name != ("census-income.test" if census_test else "census-income.data"):
                    continue
                rows = csv.reader(io.TextIOWrapper(tar.extractfile(member), encoding="ascii"), skipinitialspace=True)
                for row in islice(rows, count):
                    if len(row) != 42 or row[-1].strip().rstrip(".") not in ("- 50000", "50000+"):
                        raise ValueError("Invalid Census-Income KDD row")
                    yield (hashed((i, val.strip()) for i, val in enumerate(row) if i not in (7, 24, 41)),
                           [float(row[-1].strip().rstrip(".") == "50000+"), float(row[7].strip() == "Never married")])
                return
    elif name == "dlrm":
        with path.open() as f:
            for row in islice(csv.reader(f, delimiter="\t"), count):
                if len(row) != 40 or row[0] not in ("0", "1"):
                    raise ValueError("Expected original Criteo Kaggle train.txt format")
                dense = [math.log1p(max(0, int(x or 0))) for x in row[1:14]]
                yield dense + [int(x, 16) % 255 + 1 if x else 0 for x in row[14:]], [float(row[0])]
    elif name == "esmm":
        # PaddleRec's joined Ali-CCP extract: metadata, click, purchase, field:id ...
        with path.open() as f:
            for row in islice(csv.reader(f), count):
                click, buy = map(int, row[1:3])
                if click not in (0, 1) or buy not in (0, 1) or buy > click:
                    raise ValueError("Invalid Ali-CCP impression")
                ids = {key: [] for key in ALI_FIELDS}
                for value in row[3:]:
                    if ":" not in value:
                        continue
                    k, v = value.strip().split(":")
                    if k in ids and len(ids[k]) < 3:
                        ids[k].append(int(v) % 255 + 1)
                if not any(ids.values()):
                    raise ValueError("No recognized features")
                yield [i * 256 + tok for i,k in enumerate(ALI_FIELDS)
                       for tok in (ids[k] + [0] * (3-len(ids[k])))], [float(click), float(buy)]
    else:
        raise ValueError(name)
