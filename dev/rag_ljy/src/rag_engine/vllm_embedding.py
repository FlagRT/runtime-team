"""Qwen3 embeddings from a separately managed local vLLM pooling server."""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from .embedding import Qwen3Embedder


class VllmQwen3Embedder(Qwen3Embedder):
    """Reuse query/document formatting, without loading a Transformers model.

    Engine placement, dtype and pooling are configured by serve_embeddings.py.
    Tokenize locally to preserve the existing truncation/special-token contract.
    """
    family = 'qwen3'
    native_dims = 1024

    def __init__(self, model_path: Path, device='auto', max_length=8192,
                 output_dims=1024,
                 instruction='Given a web search query, retrieve relevant passages that answer the query',
                 *, url='http://127.0.0.1:8089/v1', model_name='rag-embedding', timeout=120):
        self.model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(f'Embedding model is missing: {model_path}')
        if not 32 <= output_dims <= self.native_dims or max_length < 1 or timeout <= 0:
            raise ValueError('Invalid embedding dimensions, maximum length or timeout')
        from transformers import AutoTokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_path), local_files_only=True)
        self._tokenizer_lock = threading.Lock()
        self.max_length, self.output_dims, self.instruction = max_length, output_dims, instruction
        self.url, self.model_name, self.timeout = url.rstrip('/'), model_name, timeout
        self.device = 'remote-vllm'  # Never claim the HTTP engine uses the caller's device.
        self.backend = 'vllm'
        self.dtype = 'server-configured'

    def require_connection(self):
        with build_opener(ProxyHandler({})).open(self.url + '/models', timeout=self.timeout) as response:
            models = json.load(response)
        if self.model_name not in {item.get('id') for item in models.get('data', [])}:
            raise ValueError('Configured vLLM embedding model is not being served')

    def _request(self, payload):
        request = Request(self.url + '/embeddings', data=json.dumps(payload).encode(),
                          headers={'Content-Type': 'application/json'})
        with build_opener(ProxyHandler({})).open(request, timeout=self.timeout) as response:
            return json.load(response)

    def _encode(self, texts, batch_size=8):
        if batch_size < 1:
            raise ValueError('batch_size must be positive')
        vectors = []
        for start in range(0, len(texts), batch_size):
            # Fast tokenizers mutate padding/truncation settings per call. Protect
            # tokenization only; HTTP calls may overlap for vLLM batching.
            with self._tokenizer_lock:
                batch = self.tokenizer(texts[start:start + batch_size], truncation=True,
                                       max_length=self.max_length, padding=False)['input_ids']
            response = self._request({'model': self.model_name, 'input': batch,
                                      'encoding_format': 'float'})
            vectors.extend(self._vectors(response, len(batch)))
        return vectors

    def _vectors(self, response, count):
        vectors = []
        records = response.get('data', [])
        if len(records) != count or sorted(r.get('index', -1) for r in records) != list(range(count)):
            raise ValueError('Invalid embedding response indices/count')
        for record in sorted(records, key=lambda r: r['index']):
            vector = record['embedding']
            if not isinstance(vector, list) or len(vector) != self.native_dims:
                raise ValueError(f'Expected {self.native_dims}-dimensional embedding output')
            vector = [float(x) for x in vector[:self.output_dims]]
            norm = math.sqrt(sum(x*x for x in vector))
            if not math.isfinite(norm) or norm <= 0:
                raise ValueError('Nonfinite or zero embedding')
            vectors.append([x / norm for x in vector])
        return vectors


class VllmBGEM3Embedder(VllmQwen3Embedder):
    """BGE-M3 dense CLS embeddings: query/document use identical raw formatting."""
    family = 'bge-m3'

    def __init__(self, model_path, *args, **kwargs):
        if kwargs.get('output_dims',1024) != 1024:
            raise ValueError('BGE-M3 dense embeddings require 1024 dimensions')
        config = json.loads((Path(model_path)/'config.json').read_text())
        if config.get('model_type') != 'xlm-roberta' or config.get('hidden_size') != 1024:
            raise ValueError('BGE-M3 requires its XLM-RoBERTa 1024-dimensional checkpoint')
        super().__init__(Path(model_path), *args, **kwargs)
        if self.output_dims != 1024:
            raise ValueError('BGE-M3 dense embeddings require 1024 dimensions')

    def encode_queries(self, queries, batch_size=8):
        return self._encode(queries, batch_size)


def vl_text_prompt(tokenizer, text, instruction):
    messages = [
        {"role": "system", "content": instruction},
        {"role": "user", "content": [{"type": "text", "text": text}]},
    ]
    return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


class VllmQwen3VLEmbedder(VllmQwen3Embedder):
    family = 'qwen3-vl'
    native_dims = 4096
    document_instruction = "Represent the user's input."

    def __init__(self, model_path, *args, **kwargs):
        config = json.loads((Path(model_path) / 'config.json').read_text())
        if config.get('model_type') != 'qwen3_vl' or config.get('text_config', {}).get('hidden_size') != self.native_dims:
            raise ValueError('Qwen3-VL-Embedding-8B requires its 4096-dimensional checkpoint')
        super().__init__(Path(model_path), *args, **kwargs)

    def encode_queries(self, queries, batch_size=8):
        return self._encode([vl_text_prompt(self.tokenizer, q, self.instruction) for q in queries], batch_size)

    def encode_documents(self, documents, batch_size=8):
        return self._encode([vl_text_prompt(self.tokenizer, d, self.document_instruction) for d in documents], batch_size)

    def encode_image(self, image, mime_type="image/png"):
        import base64
        encoded = base64.b64encode(image).decode("ascii")
        messages = [
            {"role": "system", "content": self.document_instruction},
            {"role": "user", "content": [{"type": "image_url", "image_url": {
                "url": f"data:{mime_type};base64,{encoded}"}}]},
        ]
        response = self._request({"model": self.model_name, "messages": messages,
                                  "add_generation_prompt": True, "encoding_format": "float"})
        return self._vectors(response, 1)[0]


def create_embedder(model_path, device='auto', **kwargs):
    """Use vLLM by default for document/query embeddings; no automatic fallback."""
    import os
    backend = os.getenv('RAG_EMBEDDING_BACKEND', 'vllm').strip().lower()
    family = os.getenv('RAG_EMBEDDING_FAMILY', 'qwen3').strip().lower()
    families = {'qwen3': VllmQwen3Embedder, 'bge-m3': VllmBGEM3Embedder, 'qwen3-vl': VllmQwen3VLEmbedder}
    if family not in families:
        raise ValueError(f'Unknown embedding family: {family}')
    if backend == 'transformers':
        if family != 'qwen3':
            raise ValueError(f'{family} integration requires the vLLM backend')
        return Qwen3Embedder(model_path, device=device, **kwargs)
    if backend == 'vllm':
        embedder_cls = families[family]
        embedder = embedder_cls(
            model_path, device=device, **kwargs,
            url=os.getenv('RAG_VLLM_EMBEDDING_URL', 'http://127.0.0.1:8089/v1'),
            model_name=os.getenv('RAG_VLLM_EMBEDDING_MODEL', 'qwen3-vl-embedding-8b' if family == 'qwen3-vl' else 'rag-embedding'))
        embedder.require_connection()
        return embedder
    raise ValueError('RAG_EMBEDDING_BACKEND must be transformers or vllm')
