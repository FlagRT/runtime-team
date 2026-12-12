#!/usr/bin/env python3
"""Compare real BGE-M3 vLLM dense embeddings with an FP32 CPU reference."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from rag_engine.vllm_embedding import VllmBGEM3Embedder
from rag_engine.memory_estimate import ModelShape, forward_components
from rag_engine.memory_probe import DeviceMemoryProbe


def cosine(a,b):
    return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    e=VllmBGEM3Embedder(a.model)
    e.require_connection()
    probe=DeviceMemoryProbe('npu:0')
    samples=[]
    shape=ModelShape.from_config(json.loads((a.model/'config.json').read_text()))
    def guard(tokens,batch=1):
        sample=probe.sample();samples.append(sample)
        if sample['status']!='ok':raise RuntimeError('Real NPU telemetry unavailable')
        budget=math.ceil(2*sum(forward_components(shape,tokens,batch,causal_logits=False).values())+512)
        if sample['stats']['free_mb']-budget<5120:raise RuntimeError('Insufficient 5GiB headroom for embedding test')
    texts=['How does dietary fibre affect heart health?',
           'Dietary fibre can reduce cholesterol and support cardiovascular health.',
           'The telescope observed stars and planets in the night sky.',
           '膳食纤维与心血管健康有什么关系？',
           'Aneurysm diagnosis and treatment.', 'bagels']
    guard(128,len(texts))
    vectors=e.encode_documents(texts,batch_size=len(texts))
    singles=[e.encode_documents([t],batch_size=1)[0] for t in texts]
    with ThreadPoolExecutor(4) as pool:
        repeated=list(pool.map(lambda _:e.encode_queries([texts[0]])[0],range(8)))
    import torch
    from transformers import AutoModel,AutoTokenizer
    torch.set_num_threads(8)
    tokenizer=AutoTokenizer.from_pretrained(str(a.model),local_files_only=True)
    reference=AutoModel.from_pretrained(str(a.model),dtype=torch.float32,
                                       attn_implementation='eager',local_files_only=True).eval().to('cpu')
    batch=tokenizer(texts,padding=True,truncation=True,max_length=8192,return_tensors='pt')
    with torch.inference_mode():
        expected=torch.nn.functional.normalize(reference(**batch).last_hidden_state[:,0],p=2,dim=1).tolist()
    del reference,batch
    long_text=('Dietary fibre, nutrition and cardiovascular health. '*5000)
    ids=tokenizer(long_text,truncation=True,max_length=8192)['input_ids']
    assert len(ids)==8192
    guard(len(ids))
    long_vector=e.encode_queries([long_text])[0]
    reference_cosines=[cosine(x,y) for x,y in zip(vectors,expected)]
    single_cosines=[cosine(x,y) for x,y in zip(vectors,singles)]
    repeated_cosines=[cosine(vectors[0],v) for v in repeated]
    checks={'dimensions_and_normalization':all(len(v)==1024 and all(math.isfinite(x) for x in v)
            and abs(sum(x*x for x in v)-1)<1e-5 for v in vectors+[long_vector]),
            'fp32_reference_cosine_at_least_0_995':min(reference_cosines)>=.995,
            'batch_single_cosine_at_least_0_9995':min(single_cosines)>=.9995,
            'concurrent_repeat_cosine_at_least_0_9999':min(repeated_cosines)>=.9999,
            'related_document_above_unrelated':cosine(vectors[0],vectors[1])>cosine(vectors[0],vectors[2]),
            '8192_token_input':len(ids)==8192}
    samples.append(probe.sample())
    report={'status':'passed' if all(checks.values()) else 'failed','checks':checks,
            'reference_cosines':reference_cosines,'batch_single_cosines':single_cosines,
            'concurrent_repeat_cosines':repeated_cosines,'texts':texts,'vectors':vectors,
            'long_input_tokens':len(ids),'long_input_recipe':'Dietary fibre, nutrition and cardiovascular health. repeated 5000 times',
            'memory_samples':samples,'scope':'dense embeddings only; sparse/ColBERT and corpus relevance quality not certified'}
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({'status':report['status'],'checks':checks,'minimum_reference_cosine':min(reference_cosines)}),flush=True)
    return 0 if all(checks.values()) else 1


if __name__=='__main__':sys.exit(main())
