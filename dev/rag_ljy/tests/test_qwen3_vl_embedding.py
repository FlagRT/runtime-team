import json
from types import SimpleNamespace
import sys

from rag_engine.vllm_embedding import create_embedder


def test_vl_factory_serves_own_space_and_formats_both_modalities(tmp_path, monkeypatch):
    prompts = []
    payloads = []

    class Tokenizer:
        def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
            assert not tokenize and add_generation_prompt
            prompts.append(messages)
            return messages[1]["content"][0]["text"]

        def __call__(self, texts, **kwargs):
            return {"input_ids": [[1, 2] for _ in texts]}

    (tmp_path / "config.json").write_text(json.dumps({
        "model_type": "qwen3_vl", "text_config": {"hidden_size": 4096}}))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoTokenizer=SimpleNamespace(from_pretrained=lambda *args, **kwargs: Tokenizer())))
    monkeypatch.setenv("RAG_EMBEDDING_FAMILY", "qwen3-vl")
    monkeypatch.setenv("RAG_EMBEDDING_BACKEND", "vllm")
    monkeypatch.delenv("RAG_VLLM_EMBEDDING_MODEL", raising=False)
    monkeypatch.setattr("rag_engine.vllm_embedding.VllmQwen3VLEmbedder.require_connection", lambda self: None)
    model = create_embedder(tmp_path, output_dims=1024)

    def request(payload):
        payloads.append(payload)
        return {"data": [{"index": 0, "embedding": [3.] + [0.] * 4095}]}

    model._request = request
    doc = model.encode_documents(["a red square"])[0]
    assert len(doc) == 1024 and doc[0] == 1.0
    assert model.encode_queries(["which shape?"])[0] == doc
    assert prompts[0][0]["content"] == model.document_instruction
    assert prompts[1][0]["content"] == model.instruction
    assert model.encode_image(b"png") == doc
    assert all(p["model"] == "qwen3-vl-embedding-8b" for p in payloads)
    assert payloads[-1]["messages"][1]["content"][0]["image_url"]["url"] == "data:image/png;base64,cG5n"
