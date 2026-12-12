"""Exercise the configured Qwen3-VL RAG adapter with text, a PNG and optional database retrieval."""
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
from rag_engine.config import Settings
from rag_engine.stores import create_retrieval_store
from rag_engine.vllm_embedding import create_embedder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--backend", choices=("milvus", "elasticsearch"), action="append", default=[])
    args = parser.parse_args()
    model = create_embedder(args.model, output_dims=1024)
    if model.family != "qwen3-vl":
        raise RuntimeError("Select RAG_EMBEDDING_FAMILY=qwen3-vl")
    texts = ["A solid red square.", "A solid blue square.", "Paris is the capital of France."]
    docs = model.encode_documents(texts)
    query = model.encode_queries(["What is the capital of France?"])[0]
    png = io.BytesIO()
    Image.new("RGB", (128, 128), "red").save(png, format="PNG")
    red = model.encode_image(png.getvalue())
    for vec in [*docs, query, red]:
        if len(vec) != 1024 or not math.isclose(math.dist(vec, [0.] * 1024), 1., abs_tol=1e-5):
            raise RuntimeError("Unexpected embedding dimension or norm")
    scores = [[sum(x*y for x,y in zip(vec, doc)) for doc in docs] for vec in (query, red)]
    print(json.dumps({"family": model.family, "text_scores": scores[0], "image_scores": scores[1]}), flush=True)
    if scores[0].index(max(scores[0])) != 2 or scores[1].index(max(scores[1])) != 0:
        raise RuntimeError("Unexpected text or cross-modal ranking")
    chunks = [dict(chunk_id=str(i), document_id=str(i), document_version=1, chunk_index=0,
                   title="", text=text, source_uri="test:qwen3-vl", metadata={}, embedding=vec)
              for i, (text, vec) in enumerate(zip(texts, docs))]
    for backend in args.backend:
        name = "rag_vl8_smoke_" + uuid4().hex
        settings = replace(Settings.from_env(), retrieval_backend=backend, embedding_dims=1024,
                           elasticsearch_index_name=name, milvus_collection_name=name)
        store = create_retrieval_store(settings)
        store.require_connection()
        if not store.create_index() or store.bulk_index(chunks) != (len(chunks), []):
            raise RuntimeError(f"Failed to index test documents in {name}")
        for vec, expected in [(query, "2"), (red, "0")]:
            hits = store.dense_search(vec, size=1)
            if not hits or hits[0]["_id"] != expected:
                raise RuntimeError(f"Unexpected {backend} top result for {name}")
        print(json.dumps({"backend": backend, "index": name, "status": "passed"}), flush=True)
    print("QWEN3_VL_EMBEDDING_PASS", flush=True)


if __name__ == "__main__":
    main()
