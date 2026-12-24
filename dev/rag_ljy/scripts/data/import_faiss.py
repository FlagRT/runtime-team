"""Build an offline FAISS store from pre-embedded chunk JSONL, optionally gzipped."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _bootstrap import load_project_env
from rag_engine import Settings, create_retrieval_store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    load_project_env()
    settings = Settings.from_env()
    if settings.retrieval_backend != "faiss":
        parser.error("Set RETRIEVAL_BACKEND=faiss")
    store = create_retrieval_store(settings)
    store.require_connection()
    if not store.create_index():
        parser.error("Use a new RAG_FAISS_PATH to avoid overwriting an existing index")
    opener = gzip.open if args.input.suffix == ".gz" else open
    with opener(args.input, "rt", encoding="utf8") as lines:
        count, _ = store.bulk_index(json.loads(line) for line in lines if line.strip())
    dense, _, sources = store.prepare()
    import faiss
    print(json.dumps(dict(file=str(args.input), sha256=hashlib.sha256(args.input.read_bytes()).hexdigest(),
                          model=store.model, rows=count, chunks=dense.ntotal, dims=dense.d,
                          documents=len({s["document_id"] for s in sources}), index=type(dense).__name__,
                          faiss=faiss.__version__, device="cpu", path=store.resource_name)))


if __name__ == "__main__":
    main()
