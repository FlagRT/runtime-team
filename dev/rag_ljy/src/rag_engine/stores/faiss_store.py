"""Local hybrid search for small corpora. Build offline, serve a read-only snapshot."""

from __future__ import annotations

from contextlib import closing
import json
import re
import sqlite3
import threading

import faiss
import numpy as np

from ..config import Settings


class FaissStore:
    """Keep vectors and metadata together on disk. Rebuild exact indexes on open."""

    backend_name = "faiss"

    def __init__(self, settings: Settings):
        if not settings.faiss_path:
            raise ValueError("RAG_FAISS_PATH is required")
        self.path = settings.faiss_path.resolve()
        self.dims = settings.embedding_dims
        self.model = settings.embedding_model_path.name
        self._lock = threading.Lock()
        self._loaded = None

    @property
    def resource_name(self):
        return str(self.path)

    def require_connection(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE probe USING fts5(text)")

    def _check(self, db):
        row = db.execute("SELECT dims, model FROM rag_faiss_v1").fetchone()
        if row != (self.dims, self.model):
            raise ValueError(f"Incompatible FAISS embedding configuration: {row}")

    def has_index(self):
        if not self.path.is_file():
            return False
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            self._check(db)
        return True

    def create_index(self, recreate=False):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
                # Never clear a different database or a different embedding family.
                self._check(db)
                if not recreate:
                    return False
                db.execute("DELETE FROM chunks")
            else:
                db.execute("CREATE TABLE rag_faiss_v1(dims INTEGER, model TEXT)")
                db.execute("INSERT INTO rag_faiss_v1 VALUES (?, ?)", (self.dims, self.model))
                db.execute("CREATE TABLE chunks(id TEXT PRIMARY KEY, source TEXT, vector BLOB)")
        self._loaded = None
        return True

    def _vector(self, values):
        vec = np.asarray(values, dtype=np.float32)
        if vec.shape != (self.dims,) or not np.isfinite(vec).all():
            raise ValueError(f"Expected {self.dims} finite embedding values")
        norm = np.linalg.norm(vec)
        if not np.isfinite(norm) or not norm:
            raise ValueError("Invalid embedding norm")
        return vec / norm

    def bulk_index(self, chunks):
        def rows():
            for chunk in chunks:
                source = dict(chunk)
                vector = self._vector(source.pop("embedding", None))
                yield str(source["chunk_id"]), json.dumps(source, ensure_ascii=False), vector.astype("<f4").tobytes()

        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db, db:
            self._check(db)
            count = db.executemany("INSERT OR REPLACE INTO chunks VALUES (?, ?, ?)", rows()).rowcount
        self._loaded = None
        return count, []

    def prepare(self):
        # Publish both indexes together so document ordinals never drift between channels.
        with self._lock:
            if self._loaded is None:
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                    self._check(db)
                    db.execute("BEGIN")
                    n = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
                    if not n:
                        raise RuntimeError("Empty FAISS store. Ingest embedded documents first.")
                    vectors = np.empty((n, self.dims), dtype=np.float32)
                    sources = []
                    for i, (source, vector) in enumerate(db.execute("SELECT source, vector FROM chunks ORDER BY id")):
                        vectors[i] = np.frombuffer(vector, dtype="<f4", count=self.dims)
                        sources.append(json.loads(source))
                dense = faiss.IndexFlatIP(self.dims)
                dense.add(vectors)
                sparse = sqlite3.connect(":memory:", check_same_thread=False)
                sparse.execute("CREATE VIRTUAL TABLE docs USING fts5(title, text)")
                sparse.executemany("INSERT INTO docs(rowid,title,text) VALUES (?,?,?)",
                                   ((i + 1, s["title"], s["text"]) for i, s in enumerate(sources)))
                sparse.commit()
                self._loaded = dense, sparse, sources
            return self._loaded

    @staticmethod
    def _hit(source, score, channel):
        return {"_id": str(source["chunk_id"]), "_source": source,
                "_score": float(score), "_channel": channel}

    def dense_search(self, query_vector, size=50, num_candidates=100):
        if size <= 0:
            return []
        index, _, sources = self.prepare()
        # Exhaustive cosine search needs no approximate candidate budget.
        scores, ids = index.search(self._vector(query_vector)[None, :], min(size, len(sources)))
        return [self._hit(sources[i], score, "dense") for i, score in zip(ids[0], scores[0]) if i >= 0]

    def bm25_search(self, query, size=50):
        terms = dict.fromkeys(re.findall(r"[^\W_]+", query))
        if not terms or size <= 0:
            return []
        _, sparse, sources = self.prepare()
        expression = " OR ".join(f'"{word}"' for word in terms)
        with self._lock:
            rows = sparse.execute("SELECT rowid, bm25(docs) FROM docs WHERE docs MATCH ? "
                                  "ORDER BY 2, rowid LIMIT ?", (expression, size)).fetchall()
        return [self._hit(sources[i-1], -score, "bm25") for i, score in rows]
