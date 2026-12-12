"""Verify the entire published T2Ranking triplet-15 or MSCOCO train/test release.

The root corresponds to one release: it contains triplet-15/*.parquet for
text, or train/*.tar and test/*.tar for vl. Do not repack the input shards.
"""

import argparse
import hashlib
import json
from pathlib import Path


def verify(root, dataset):
    base = Path(__file__).with_name("formal_retrieval.sha256")
    expected = {}
    for line in base.read_text().splitlines():
        checksum, nbytes, key = line.split()
        kind, rel = key.split("/", 1)
        if kind == dataset:
            if rel in expected:
                raise ValueError(f"duplicate manifest entry: {rel}")
            expected[rel] = (int(nbytes), checksum)
    if (
        dataset not in ("text", "vl")
        or len(expected) != {"text": 11, "vl": 25}[dataset]
    ):
        raise ValueError("incomplete release manifest")
    suffix = ".parquet" if dataset == "text" else ".tar"
    actual = {
        p.relative_to(root).as_posix() for p in root.rglob("*" + suffix) if p.is_file()
    }
    if actual != set(expected):
        raise ValueError(
            f"missing={sorted(expected.keys() - actual)} extra={sorted(actual - expected.keys())}"
        )
    for rel, (nbytes, checksum) in expected.items():
        path = root / rel
        if path.stat().st_size != nbytes:
            raise ValueError(f"byte length differs: {rel}")
        h = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest() != checksum:
            raise ValueError(f"checksum differs: {rel}")
    return {"shards": len(expected), "bytes": sum(n for n, _ in expected.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=["text", "vl"])
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.dataset)))
