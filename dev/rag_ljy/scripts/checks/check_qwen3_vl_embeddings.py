"""Check text and PNG retrieval in isolated Qwen3-VL indexes."""
import argparse
from dataclasses import replace
import io
import json
import math
from pathlib import Path
import sys
from uuid import uuid4

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from rag_engine.config import Settings, SUPPORTED_RETRIEVAL_BACKENDS
from rag_engine.stores import create_retrieval_store
from rag_engine.vllm_embedding import create_embedder

TEXTS = ("A solid red square.", "A solid blue square.", "Paris is the capital of France.")
QUERY = "What is the capital of France?"
EXPECTED = {"text": "2", "image": "0"}


def check_vector(vec):
    if len(vec) != 1024 or not math.isclose(math.dist(vec, [0.] * 1024), 1., abs_tol=1e-5):
        raise RuntimeError("Unexpected embedding dimension or norm")


def check_store(backend, model_path, chunks, vectors, output):
    name = "rag_vl8_smoke_" + uuid4().hex
    settings = replace(Settings.from_env(), retrieval_backend=backend, embedding_dims=1024,
                       embedding_model_path=model_path, elasticsearch_index_name=name,
                       milvus_collection_name=name, faiss_path=output / (name + ".sqlite") if output else None)
    store = create_retrieval_store(settings)
    store.require_connection()
    if not store.create_index() or store.bulk_index(chunks) != (len(chunks), []):
        raise RuntimeError(f"Failed to index test documents in {name}")
    top = {}
    for kind, vector in vectors.items():
        hits = store.dense_search(vector, size=1)
        top[kind] = hits[0]["_id"] if hits else None
    return {"backend": backend, "index": store.resource_name, "top": top,
            "status": "passed" if top == EXPECTED else "failed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--backend", choices=sorted(SUPPORTED_RETRIEVAL_BACKENDS), action="append", default=[])
    parser.add_argument("--output-dir", type=Path, help="New directory for inputs, scores and backend results")
    args = parser.parse_args()
    if "faiss" in args.backend and not args.output_dir:
        parser.error("FAISS needs --output-dir for an isolated test index")
    model = create_embedder(args.model, output_dims=1024)
    if model.family != "qwen3-vl":
        raise RuntimeError("Select RAG_EMBEDDING_FAMILY=qwen3-vl")
    png = io.BytesIO()
    Image.new("RGB", (128, 128), "red").save(png, format="PNG")
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        (args.output_dir / "query.png").write_bytes(png.getvalue())
    docs = model.encode_documents(list(TEXTS))
    for vec in docs:
        check_vector(vec)
    chunks = [dict(chunk_id=str(i), document_id=str(i), document_version=1, chunk_index=0,
                   title="", text=text, source_uri="test:qwen3-vl", metadata={}, embedding=vec)
              for i, (text, vec) in enumerate(zip(TEXTS, docs))]
    report = {"family": model.family, "model": model.model_name, "documents": TEXTS,
              "query": QUERY, "expected": EXPECTED, "stores": [], "errors": []}
    vectors = {}
    for kind, encode in (("text", lambda: model.encode_queries([QUERY])[0]),
                         ("image", lambda: model.encode_image(png.getvalue()))):
        try:
            vector = encode()
            check_vector(vector)
            vectors[kind] = vector
            scores = [sum(x*y for x, y in zip(vector, doc)) for doc in docs]
            report[kind + "_scores"] = scores
            target = int(EXPECTED[kind])
            if not all(scores[target] > value for i, value in enumerate(scores) if i != target):
                report["errors"].append(f"Unexpected {kind} ranking or tie")
        except Exception as exc:
            report["errors"].append(f"{kind}: {type(exc).__name__}: {exc}")
    for backend in dict.fromkeys(args.backend):
        try:
            result = check_store(backend, args.model, chunks, vectors, args.output_dir)
        except Exception as exc:
            result = {"backend": backend, "status": "failed", "error": type(exc).__name__}
            print(f"{backend}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        report["stores"].append(result)
    passed = not report["errors"] and all(r["status"] == "passed" for r in report["stores"])
    report["status"] = "passed" if passed else "failed"
    if args.output_dir:
        (args.output_dir / "summary.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)
    if not passed:
        raise SystemExit("QWEN3_VL_EMBEDDING_FAIL")
    print("QWEN3_VL_EMBEDDING_PASS", flush=True)


if __name__ == "__main__":
    main()
