"""Exercise real FAISS and SQLite FTS5 when the optional dependency is installed."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from rag_engine import Settings, create_retrieval_store
from rag_engine.retrieval import hybrid_search

pytest.importorskip("faiss")


def chunk(key, title, embedding):
    return {"chunk_id": key, "document_id": key, "title": title, "text": "record",
            "source_uri": "unit", "embedding": embedding}


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRIEVAL_BACKEND", "faiss")
    monkeypatch.setenv("RAG_RETRIEVAL_BACKENDS", "faiss")
    monkeypatch.setenv("RAG_FAISS_PATH", str(tmp_path / "index.sqlite"))
    monkeypatch.setenv("EMBEDDING_DIMS", "2")
    monkeypatch.delenv("ELASTIC_PASSWORD", raising=False)
    monkeypatch.delenv("ELASTICSEARCH_PASSWORD", raising=False)
    return Settings.from_env()


@pytest.fixture
def store(settings):
    s = create_retrieval_store(settings)
    s.require_connection()
    assert not s.has_index()
    assert s.create_index()
    assert s.has_index() and not s.create_index()
    assert s.bulk_index([chunk("b", "pear", [1, 0]), chunk("a", "apple", [2, 2])]) == (2, [])
    return s


def test_persisted_cosine_and_bm25_have_independent_ranks(store, settings):
    reopened = create_retrieval_store(settings)
    assert reopened.resource_name == settings.resource_name
    assert reopened.prepare()[0].ntotal == 2
    hits = reopened.dense_search([5, 0], size=50)
    assert [h["_id"] for h in hits] == ["b", "a"]
    assert hits[0]["_score"] == pytest.approx(1)
    assert "embedding" not in hits[0]["_source"]
    assert reopened.bm25_search('apple " OR ( *')[0]["_id"] == "a"
    assert reopened.bm25_search('()+"') == []
    fused = hybrid_search(reopened, "apple", [5, 0])
    assert fused[0]["_id"] == "a"
    assert fused[0]["_retrieval_ranks"] == {"bm25": 1, "dense": 2}


def test_concurrent_queries(store):
    def query(i):
        term, vector = ("apple", [1, 1]) if i % 2 else ("pear", [1, 0])
        top = hybrid_search(store, term, vector, execution_mode="concurrent")[0]
        assert top["_source"]["title"] == term
        assert top["_retrieval_ranks"] == {"bm25": 1, "dense": 1}
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(query, range(12)))


@pytest.mark.parametrize("values", [None, [0, 0], [1], [float("nan"), 0], [1, float("inf")]])
def test_invalid_vectors_rollback_batch(store, values):
    with pytest.raises(ValueError):
        store.bulk_index([chunk("c", "melon", [1, 0]), chunk("d", "bad", values)])
    assert store.bm25_search("melon") == []
    with pytest.raises(ValueError):
        store.dense_search(values)


def test_update_recreate_and_reject_model_drift(store, settings):
    store.prepare()
    store.bulk_index([chunk("a", "lemon", [-1, 0])])
    assert store.prepare()[0].ntotal == 2
    assert store.bm25_search("apple") == []
    assert store.dense_search([-1, 0])[0]["_source"]["title"] == "lemon"
    for other in (replace(settings, embedding_dims=3),
                  replace(settings, embedding_model_path=settings.embedding_model_path / "other")):
        with pytest.raises(ValueError, match="Incompatible"):
            create_retrieval_store(other).has_index()
    assert store.create_index(recreate=True)
    with pytest.raises(RuntimeError, match="Empty"):
        store.prepare()
