"""Offline BF16 smoke check of the RAG Transformers adapters on Kunlun."""
from math import dist, isfinite
from pathlib import Path

import runtime

from rag_engine.device import prepare_torch_device
from rag_engine.embedding import Qwen3Embedder
from rag_engine.reranker import Qwen3Reranker


def main():
    _, device = prepare_torch_device()
    if runtime.current_name() != "kunlun" or str(device) != "cuda:0":
        raise RuntimeError(f"Unexpected device {device} on {runtime.current_name()}")
    root = Path("/models/Qwen")
    query = "What is the capital of France?"
    documents = ["Paris is the capital of France.", "Bananas are a tropical fruit."]
    embedding = Qwen3Embedder(root / "Qwen3-Embedding-0.6B")
    vectors = embedding.encode_queries([query]) + embedding.encode_documents(documents)
    for vector in vectors:
        if len(vector) != 1024 or abs(dist(vector, [0.] * 1024) - 1) > .02:
            raise RuntimeError("Unexpected embedding shape or norm")
        if not all(map(isfinite, vector)):
            raise RuntimeError("Nonfinite embedding")
    if dist(vectors[0], vectors[1]) >= dist(vectors[0], vectors[2]):
        raise RuntimeError("Embedding ranked the unrelated document first")
    reranker = Qwen3Reranker(root / "Qwen3-Reranker-0.6B")
    scores = reranker.score(query, documents)
    if len(scores) != 2 or not 0 <= scores[1] < scores[0] <= 1:
        raise RuntimeError(f"Unexpected relevance scores {scores}")
    print(f"P800_MODELS_PASS dims={len(vectors[0])} scores={scores} memory={runtime.memory_stats(0)}")


if __name__ == "__main__":
    main()
