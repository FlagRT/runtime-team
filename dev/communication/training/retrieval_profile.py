"""Select a published retrieval recipe without overriding its training parameters."""
import argparse
import json
from pathlib import Path

from omegaconf import OmegaConf


RECIPES = {"text": ("qwen3-embedding-0.6b.yaml", "t2ranking"),
           "vl": ("qwen3-vl-embedding-8b.yaml", "coco")}


def select(configs, model):
    filename, name = RECIPES[model]
    raw = OmegaConf.load(configs / filename).configurations[name]
    return OmegaConf.create(OmegaConf.to_container(raw, resolve=True))


def audit_t2(profile):
    """Compare both upstream rank readers to an independent row-by-row assignment."""
    from collections import Counter
    import hashlib
    import os
    from unittest.mock import patch
    import pyarrow.parquet as pq
    from flagscale.train.datasets.retrieval import ParquetTripletDataset

    cfg = profile.train.data
    path = Path(cfg.path)
    if not path.is_file() or cfg.format != "triplet" or cfg.split_modulo != 20:
        raise ValueError("select one official triplet-15 parquet shard and the published profile")
    if cfg.num_negatives != 3:
        raise ValueError("recheck the expected negative count against the new profile")
    columns = ["anchor", "positive"] + [f"negative_{i}" for i in range(1, 4)]
    source = pq.ParquetFile(path)
    if not {f"negative_{i}" for i in range(1, 16)}.issubset(source.schema_arrow.names):
        raise ValueError("not a triplet-15 shard")
    splits = ["train", "validation", "test"]
    counts = Counter()
    expected = {(name, r): hashlib.sha256() for name in splits for r in (0, 1)}
    anchors = {name: set() for name in splits}

    def row_digest(row):
        if not all(isinstance(row[k], str) and row[k].strip() for k in columns):
            raise ValueError("missing required anchor, positive or negative")
        return hashlib.sha256(json.dumps([row[k] for k in columns], ensure_ascii=False,
                                         separators=(",", ":")).encode()).digest()

    for chunk in source.iter_batches(columns=columns, batch_size=256):
        for row in chunk.to_pylist():
            key = hashlib.blake2b(row["anchor"].encode(), digest_size=8).digest()
            bucket = int.from_bytes(key, "big") % 20
            split = splits[0 if bucket < 18 else bucket - 17]
            expected[split, counts[split] % 2].update(row_digest(row))
            counts[split] += 1
            anchors[split].add(key)
    if any(anchors[a] & anchors[b] for i, a in enumerate(splits) for b in splits[i + 1:]):
        raise ValueError("query overlap between splits")
    rows = {}
    for split in splits:
        rows[split] = []
        for rank in (0, 1):
            with patch.dict(os.environ, {"RANK": str(rank), "WORLD_SIZE": "2"}):
                reader = ParquetTripletDataset(str(path), columns, split=split, split_modulo=20)
                digest, n = hashlib.sha256(), 0
                for row in reader:
                    digest.update(row_digest(row))
                    n += 1
            if digest.digest() != expected[split, rank].digest():
                raise ValueError(f"reader/assignment differ: {split} rank {rank}")
            rows[split].append(n)
    with path.open("rb") as handle:
        checksum = hashlib.file_digest(handle, "sha256").hexdigest()
    return dict(scope="one input shard before shuffle/eval cap; no model training",
                shard_sha256=checksum, rows=source.metadata.num_rows, rank_rows=rows,
                distinct_queries={s: len(anchors[s]) for s in splits},
                cross_split_queries=0, rank_stream_checks=6, explicit_negatives=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("render", "audit-t2"))
    parser.add_argument("--configs", type=Path, required=True)
    parser.add_argument("--model", choices=RECIPES, required=True)
    parser.add_argument("--training-output")
    args = parser.parse_args()
    profile = select(args.configs, args.model)
    if args.mode == "render":
        if not args.training_output:
            parser.error("render requires --training-output")
        profile.train.output_dir = args.training_output
        print(OmegaConf.to_yaml(profile), end="")
    elif args.model == "text":
        print(json.dumps(audit_t2(profile), indent=2))
    else:
        parser.error("audit-t2 applies to the text model only")


if __name__ == "__main__":
    main()
