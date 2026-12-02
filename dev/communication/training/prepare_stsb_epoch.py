"""Build text-embedding inputs from the two pinned STS-B Parquets (no download)."""

import argparse
import hashlib
import json
from pathlib import Path


def build(train, validation, out):
    import pyarrow.parquet as pq

    def rows(path, expected):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("unexpected STS-B source hash")
        return [
            {"query": r["sentence1"], "document": r["sentence2"], "score": r["score"]}
            for r in pq.read_table(path).to_pylist()
        ]

    def key(r):
        return tuple(sorted((r["query"], r["document"])))

    val = rows(
        validation, "9c6e0e9881f1b398abe3e439a482f4686305c3784568c462f6bba58bdff03b0a"
    )
    keys = set(map(key, val))
    train = [
        r
        for r in rows(
            train, "eae324ff1eac2d0ba769851736eb7232eda64f370a16eb20e74a2c5f8f5fafe0"
        )
        if r["score"] >= 0.75 and key(r) not in keys
    ]
    assert len(val) == 1500
    for split, data in (("train", train), ("validation", val)):
        with (out / f"stsb-epoch-{split}.json").open("x") as f:
            json.dump(data, f, ensure_ascii=False)
    return len(train), len(val)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("train", "validation", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    a = p.parse_args()
    print(build(a.train, a.validation, a.out))
