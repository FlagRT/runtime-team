"""Build the bounded PPU communication inputs; do not use them as benchmark scores."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile


def t2(source, dest):
    import pyarrow as pa
    import pyarrow.parquet as pq

    expected = "4d92878ea8cadbe96051f9cfadd03c163d16fa68044893ae7609e8952eeaa519"
    with source.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != expected:
            raise ValueError("expected official triplet-15/train-00000-of-00011.parquet")
    parquet = pq.ParquetFile(source)
    rows, counts, limits = [], [0, 0, 0], [128, 16, 16]
    for batch in parquet.iter_batches(batch_size=256):
        for row in batch.to_pylist():
            group = hashlib.blake2b(row["anchor"].encode(), digest_size=8).digest()
            bucket = int.from_bytes(group, "big") % 20
            split = 0 if bucket < 18 else bucket - 17
            if counts[split] < limits[split]:
                rows.append(row)
                counts[split] += 1
        if counts == limits:
            break
    if counts != limits:
        raise ValueError("insufficient real input for one optimizer update per epoch")
    pq.write_table(pa.Table.from_pylist(rows, schema=parquet.schema_arrow), dest)
    return {"train_validation_test": counts}


def coco(source, dest, limit):
    pairs = {}
    with source.open("rb") as f:
        raw = f.read((20 if limit == 80 else 8) << 20)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r|") as src:
        try:
            for item in src:
                if not item.isfile() or not item.name.endswith((".jpg", ".txt")):
                    continue
                key, ext = item.name.rsplit(".", 1)
                data = src.extractfile(item).read()
                if len(data) == item.size:
                    pairs.setdefault(key, {})[ext] = data
        except tarfile.ReadError:
            pass  # the last member may cross the byte boundary
    valid = [(k, v) for k, v in sorted(pairs.items())
             if "jpg" in v and v.get("txt", b"").decode().strip()][:limit]
    if len(valid) != limit:
        raise ValueError("insufficient complete official image/caption pairs")
    fingerprints = set()
    with tarfile.open(dest, "x") as out:
        for key, members in valid:
            fingerprints.add(hashlib.sha256(members["jpg"]).digest())
            for ext, data in sorted(members.items()):
                info = tarfile.TarInfo(key + "." + ext)
                info.size = len(data)
                out.addfile(info, io.BytesIO(data))
    return fingerprints


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory")
    parser.add_argument("--t2", type=Path, required=True)
    parser.add_argument("--coco-train", type=Path, required=True)
    parser.add_argument("--coco-test", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir()
    report = t2(args.t2, args.output / "t2-check.parquet")
    train = coco(args.coco_train, args.output / "coco-train.tar", 80)
    test = coco(args.coco_test, args.output / "coco-test.tar", 16)
    if len(train) != 80 or len(test) != 16 or train & test:
        raise ValueError("duplicate COCO images within or across input archives")
    report["coco"] = {"train_source_pairs": 80, "test_pairs": 16, "overlap": 0}
    print(json.dumps(report))


if __name__ == "__main__":
    main()
