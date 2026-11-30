import json
import sys
from types import SimpleNamespace

import pytest

from rag_engine.memory_estimate import ModelShape, RequestMemoryEstimator
from rag_engine.vllm_embedding import VllmBGEM3Embedder, create_embedder
from test_memory_estimate import Tokenizer, req


def config():
    return dict(model_type='xlm-roberta',hidden_size=1024,intermediate_size=4096,
                num_attention_heads=16,num_hidden_layers=24,vocab_size=250002,use_cache=True)


def test_bge_raw_query_and_document_have_same_tokens_and_cannot_crop_dims(tmp_path,monkeypatch):
    (tmp_path/'config.json').write_text(json.dumps(config()))
    calls=[]
    def tokenize(texts,**kwargs):
        calls.append(texts)
        return {'input_ids':[[0,7,2] for _ in texts]}
    monkeypatch.setitem(sys.modules,'transformers',SimpleNamespace(
        AutoTokenizer=SimpleNamespace(from_pretrained=lambda *a,**kw:tokenize)))
    e=VllmBGEM3Embedder(tmp_path)
    e._request=lambda body:{'data':[{'index':i,'embedding':[1.0]+[0.0]*1023} for i in range(len(body['input']))]}
    assert e.encode_queries(['heart health']) == e.encode_documents(['heart health'])
    assert calls == [['heart health'],['heart health']]
    with pytest.raises(ValueError,match='1024'):
        VllmBGEM3Embedder(tmp_path,output_dims=32)
    with pytest.raises(ValueError,match='1024'):
        VllmBGEM3Embedder(tmp_path,'auto',8192,32)


def test_bge_encoder_has_no_decoder_kv_and_keeps_dense_estimate_after_reranker_flash():
    shape=ModelShape.from_config(config())
    assert not shape.use_cache and shape.kv_heads==16 and shape.head_dim==64
    e=RequestMemoryEstimator(shape,shape,Tokenizer(),Tokenizer(),'retrieval instruction')
    e.embedding_family='bge-m3'
    first=e.estimate(req(words=10))
    assert first['embedding']['tokens']==10
    assert first['embedding']['components']['kv_cache_mib']==0
    e.flash_verified=True
    assert e.forward_estimate(10,1,embedding=True)==first['embedding']
    assert e.forward_estimate(2000,1,embedding=True)['estimated_mib']>first['embedding']['estimated_mib']


def test_bge_rejects_decoder_and_unimplemented_backend(tmp_path,monkeypatch):
    with pytest.raises(ValueError,match='encoder'):
        ModelShape.from_config({**config(),'is_decoder':True})
    monkeypatch.setenv('RAG_EMBEDDING_FAMILY','bge-m3')
    monkeypatch.setenv('RAG_EMBEDDING_BACKEND','transformers')
    with pytest.raises(ValueError,match='vLLM'):
        create_embedder(tmp_path)
