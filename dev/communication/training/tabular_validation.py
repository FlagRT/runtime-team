"""Held-out task metrics for a bounded two-rank training consumer."""

from itertools import islice

import torch
from tabular_case import samples


def auc(labels, scores):
    # Mann-Whitney with midranks for tied predictions.
    order = sorted(range(len(labels)), key=scores.__getitem__)
    positives = sum(labels)
    negatives = len(labels) - positives
    if not positives or not negatives:
        raise ValueError("AUC needs both target classes")
    total = 0.0
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and scores[order[j]] == scores[order[i]]:
            j += 1
        total += sum(labels[k] for k in order[i:j]) * (i + j + 1) / 2
        i = j
    return (total - positives * (positives + 1) / 2) / (positives * negatives)


def held_rows(model, path, training_rows, limit):
    if limit <= 0:
        raise ValueError("positive validation size required")
    seen = {tuple(x) for x, _ in training_rows}
    stream = samples(model, path, None, census_test=model == "ple")
    rows = list(islice((r for r in stream if tuple(r[0]) not in seen), limit))
    if len(rows) != limit:
        raise ValueError("insufficient disjoint held-out examples")
    return [torch.tensor(v, dtype=torch.float32) for v in zip(*rows)]


@torch.no_grad()
def evaluate(model, name, x, y, device):
    scores = []
    for chunk in x.split(128):
        value = model(chunk.to(device))
        if name == "esmm":
            ctr, cvr = [v.sigmoid() for v in value]
            value = torch.stack([ctr, ctr * cvr], dim=1)
        else:
            value = value.sigmoid().reshape(len(chunk), -1)
        scores.append(value.cpu())
    scores = torch.cat(scores)
    assert scores.shape == y.shape and torch.isfinite(scores).all()
    keys = {
        "ple": ["income", "marital_status"],
        "esmm": ["click", "joint_purchase"],
        "dlrm": ["click"],
    }[name]
    return {
        k: {
            "auc": auc(y[:, i].tolist(), scores[:, i].tolist()),
            "positives": int(y[:, i].sum()),
        }
        for i, k in enumerate(keys)
    }, scores
