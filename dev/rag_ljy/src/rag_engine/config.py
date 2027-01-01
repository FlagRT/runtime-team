"""Environment-backed configuration for the RAG pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


DEFAULT_EMBEDDING_REPO = "Qwen/Qwen3-Embedding-0.6B"
DEFAULT_RERANKER_REPO = "Qwen/Qwen3-Reranker-0.6B"
SUPPORTED_RETRIEVAL_BACKENDS = frozenset({"elasticsearch", "milvus", "faiss"})


@dataclass(frozen=True)
class Settings:
    retrieval_backend: str
    elasticsearch_url: str
    elasticsearch_username: str
    elasticsearch_password: str
    elasticsearch_index_name: str
    milvus_uri: str
    milvus_token: str
    milvus_database: str
    milvus_collection_name: str
    model_dir: Path
    embedding_model_path: Path
    reranker_model_path: Path
    embedding_dims: int
    retrieval_instruction: str
    retrieval_backends: tuple[str, ...] = ()
    generation_backend: str = "transformers"
    generation_url: str = "http://127.0.0.1:8090"
    generation_physical_die: int = 6
    generation_enabled: bool = False
    generation_model_path: Path = Path('/mnt/onerec/OneRec-8B')
    generation_max_input_tokens: int = 4096
    generation_max_new_tokens: int = 1024
    faiss_path: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        generation_enabled = os.getenv('RAG_GENERATION_ENABLED', 'false').strip().lower()
        if generation_enabled not in ('true', 'false', '1', '0'):
            raise ValueError('RAG_GENERATION_ENABLED must be true/false or 1/0')
        generation_backend = os.getenv("RAG_GENERATION_BACKEND", "transformers")
        if generation_backend not in ("transformers", "vllm"):
            raise ValueError("RAG_GENERATION_BACKEND must be transformers or vllm")
        from .generation import GenerationLimits
        generation_limits = GenerationLimits(
            int(os.getenv('RAG_GENERATION_MAX_INPUT_TOKENS', '4096')),
            int(os.getenv('RAG_GENERATION_MAX_NEW_TOKENS', '1024')))
        model_dir = Path(
            os.getenv("MODEL_DIR", "/mnt/raid/jliu171/models")
        ).expanduser()
        port = os.getenv("ELASTICSEARCH_PORT", "9200")
        milvus_port = os.getenv("MILVUS_PORT", "19530")
        retrieval_backend = os.getenv(
            "RETRIEVAL_BACKEND", "elasticsearch"
        ).strip().lower()
        if retrieval_backend not in SUPPORTED_RETRIEVAL_BACKENDS:
            choices = ", ".join(sorted(SUPPORTED_RETRIEVAL_BACKENDS))
            raise ValueError(
                f"RETRIEVAL_BACKEND must be one of: {choices}; "
                f"got {retrieval_backend!r}"
            )
        retrieval_backends = tuple(dict.fromkeys(
            item.strip() for item in os.getenv('RAG_RETRIEVAL_BACKENDS', retrieval_backend).split(',') if item.strip()))
        if not retrieval_backends or any(item not in SUPPORTED_RETRIEVAL_BACKENDS for item in retrieval_backends):
            raise ValueError('RAG_RETRIEVAL_BACKENDS must list milvus, elasticsearch or faiss')
        if retrieval_backend not in retrieval_backends:
            raise ValueError('Default retrieval backend must be enabled in RAG_RETRIEVAL_BACKENDS')
        faiss_path = os.getenv("RAG_FAISS_PATH", "").strip()
        if "faiss" in retrieval_backends and not faiss_path:
            raise ValueError("Set RAG_FAISS_PATH to a local FAISS store file")
        password = os.getenv("ELASTICSEARCH_PASSWORD") or os.getenv(
            "ELASTIC_PASSWORD", ""
        )
        if "elasticsearch" in retrieval_backends and not password:
            raise RuntimeError(
                "ELASTIC_PASSWORD (or ELASTICSEARCH_PASSWORD) is not set"
            )

        vl = os.getenv("RAG_EMBEDDING_FAMILY", "").strip().lower() == "qwen3-vl"
        embedding_repo = "Qwen/Qwen3-VL-Embedding-8B" if vl else DEFAULT_EMBEDDING_REPO
        return cls(
            retrieval_backend=retrieval_backend,
            retrieval_backends=retrieval_backends,
            faiss_path=Path(faiss_path).expanduser() if faiss_path else None,
            elasticsearch_url=os.getenv(
                "ELASTICSEARCH_URL", f"http://127.0.0.1:{port}"
            ),
            elasticsearch_username=os.getenv(
                "ELASTICSEARCH_USERNAME", "elastic"
            ),
            elasticsearch_password=password,
            elasticsearch_index_name=os.getenv(
                "ELASTICSEARCH_INDEX",
                os.getenv("RAG_INDEX_NAME", "rag-qwen3-vl-8b-v1" if vl else "rag-chunks-v1"),
            ),
            milvus_uri=os.getenv(
                "MILVUS_URI", f"http://127.0.0.1:{milvus_port}"
            ),
            milvus_token=os.getenv("MILVUS_TOKEN", ""),
            milvus_database=os.getenv("MILVUS_DATABASE", "default"),
            milvus_collection_name=os.getenv(
                "MILVUS_COLLECTION", "rag_qwen3_vl_8b_v1" if vl else "rag_chunks_v1"
            ),
            model_dir=model_dir,
            embedding_model_path=Path(
                os.getenv(
                    "EMBEDDING_MODEL_PATH",
                    str(model_dir / embedding_repo),
                )
            ),
            reranker_model_path=Path(
                os.getenv(
                    "RERANKER_MODEL_PATH",
                    str(model_dir / DEFAULT_RERANKER_REPO),
                )
            ),
            embedding_dims=int(os.getenv("EMBEDDING_DIMS", "1024")),
            retrieval_instruction=os.getenv(
                "RETRIEVAL_INSTRUCTION",
                "Given a web search query, retrieve relevant passages that answer the query",
            ),
            generation_backend=generation_backend,
            generation_url=os.getenv("RAG_GENERATION_URL", "http://127.0.0.1:8090"),
            generation_physical_die=int(os.getenv("RAG_GENERATION_DIE", "6")),
            generation_enabled=generation_enabled in ('true', '1'),
            generation_model_path=Path(os.getenv('RAG_GENERATION_MODEL_PATH', '/mnt/onerec/OneRec-8B')).expanduser(),
            generation_max_input_tokens=generation_limits.max_input_tokens,
            generation_max_new_tokens=generation_limits.max_new_tokens,
        )

    @property
    def basic_auth(self) -> tuple[str, str]:
        return self.elasticsearch_username, self.elasticsearch_password

    @property
    def resource_name(self) -> str:
        if self.retrieval_backend == "faiss":
            return str(self.faiss_path)
        if self.retrieval_backend == "elasticsearch":
            return self.elasticsearch_index_name
        return self.milvus_collection_name

    @property
    def index_name(self) -> str:
        """Backward-compatible Elasticsearch index name."""
        return self.elasticsearch_index_name
