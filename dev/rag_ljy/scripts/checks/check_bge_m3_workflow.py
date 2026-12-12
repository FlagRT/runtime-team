#!/usr/bin/env python3
"""Isolated BGE-M3 compatibility suite; never replaces existing Qwen indexes."""
import argparse
from datetime import datetime,timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler,build_opener

ROOT=Path(__file__).resolve().parents[2]
PYTHON=str(ROOT/'.venv/bin/python')


def health(port):
    try:
        with build_opener(ProxyHandler({})).open(f'http://127.0.0.1:{port}/health',timeout=3) as response:
            return json.loads(response.read() or '{}')
    except Exception:return None


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true')
    p.add_argument('--model',type=Path,default=Path('/mnt/onerec/BAAI/bge-m3'))
    p.add_argument('--corpus',type=Path,default=Path('/mnt/rag-datasets/nfcorpus/documents.jsonl'))
    a=p.parse_args()
    manifest=json.loads((a.model/'download_manifest.json').read_text())
    if manifest['repo_id']!='BAAI/bge-m3':raise ValueError('Expected the verified BGE-M3 download')
    if not a.corpus.is_file():raise FileNotFoundError(a.corpus)
    suffix=manifest['revision'][:8]
    es_index='nfcorpus-bge-m3-'+suffix+'-v1'
    milvus_collection='nfcorpus_bge_m3_'+suffix+'_v1'
    print(json.dumps({'model':str(a.model),'revision':manifest['revision'],'elasticsearch_index':es_index,
                      'milvus_collection':milvus_collection,'run_requested':a.run}),flush=True)
    if not a.run:return 0
    lock=open('/tmp/rag-bge-workflow.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for port in (8088,8089,8090):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            listener.bind(('127.0.0.1',port))
    out=ROOT/'experiment_outputs/checks/bge_m3'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    out.mkdir(parents=True);print('OUTPUT='+str(out),flush=True)
    env=dict(os.environ,MODEL_DIR='/mnt/raid/jliu171/models',EMBEDDING_MODEL_PATH=str(a.model),
             RAG_EMBEDDING_FAMILY='bge-m3',RAG_EMBEDDING_BACKEND='vllm',
             ELASTICSEARCH_INDEX=es_index,MILVUS_COLLECTION=milvus_collection,
             RAG_WORKFLOW_EMBEDDING_DIE='1',RAG_WORKFLOW_GENERATION_DIE='0',
             RAG_GENERATION_MEMORY_FRACTION='0.55',RAG_GENERATION_SLEEP_MODE='1')
    (out/'manifest.json').write_text(json.dumps({'command':sys.argv,'model':manifest,
        'corpus_sha256':hashlib.sha256(a.corpus.read_bytes()).hexdigest(),
        'configuration':{k:env[k] for k in ('EMBEDDING_MODEL_PATH','RAG_EMBEDDING_FAMILY','ELASTICSEARCH_INDEX','MILVUS_COLLECTION','RAG_GENERATION_MEMORY_FRACTION')},
        'scope':'BGE dense + existing BM25 + Qwen reranking + OneRec generation; not a new 85/75 watermark acceptance'},indent=2))
    for sub in ('src','scripts'):
        shutil.copytree(ROOT/sub,out/'source'/sub,ignore=shutil.ignore_patterns('__pycache__'))
    children=[];handles=[];commands=[];result={'status':'failed','steps':[]}
    def launch(name,args):
        log=(out/(name+'.log')).open('w');handles.append(log)
        command=[PYTHON,'-u',*args];commands.append(command)
        (out/'commands.json').write_text(json.dumps(commands,indent=2))
        process=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        children.append(process);return process
    def run(name,args,timeout):
        print('STEP='+name,flush=True)
        process=launch(name,args)
        code=process.wait(timeout)
        result['steps'].append({'name':name,'exit_code':code})
        if code:raise RuntimeError(f'{name} failed; inspect {name}.log')
    def wait_service(port,process):
        deadline=time.monotonic()+360
        while time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError(f'Service process exited: {port}')
            h=health(port)
            if h is not None and (port!=8088 or h.get('memory_admission',{}).get('status')=='ready'):return h
            time.sleep(1)
        raise TimeoutError(f'Service readiness timeout: {port}')
    def cancelled(*_):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,cancelled);signal.signal(signal.SIGINT,cancelled)
    try:
        embedding=launch('embedding',['scripts/runtime/serve_embeddings.py','--model',str(a.model),'--family','bge-m3'])
        wait_service(8089,embedding)
        run('embedding_validation',['scripts/checks/check_bge_m3_embeddings.py','--model',str(a.model),
                                   '--output',str(out/'embedding_validation.json')],600)
        run('ingestion',['scripts/data/ingest_corpus_both.py','--input',str(a.corpus),'--device','npu:0',
                         '--es-index',es_index,'--milvus-collection',milvus_collection],1800)
        workflow=launch('workflow',['scripts/runtime/start_vllm_workflow.py'])
        h=wait_service(8088,workflow)
        if (h.get('embedding',{}).get('family')!='bge-m3'
                or h.get('retrieval_resources')!={'milvus':milvus_collection,'elasticsearch':es_index}):
            raise RuntimeError('API model/index identity mismatch')
        (out/'health_before.json').write_text(json.dumps(h,indent=2))
        for backend in ('elasticsearch','milvus'):
            run(backend+'_50',['scripts/checks/check_generation_50.py','--run','--backend',backend,
                              '--parallel','4','--priority-cycle','--require-vllm-generation',
                              '--output-root',str(out/'queries_50')],1200)
        result['status']='passed'
        result['health_after']=health(8088)
    except (Exception,KeyboardInterrupt) as error:
        result['error']=repr(error)
        print('ERROR='+repr(error),flush=True)
    finally:
        # Supervisor drains the RAG API before stopping its model. Embedding stops last.
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        signal.signal(signal.SIGINT,signal.SIG_IGN)
        for process in reversed(children):
            if process.poll() is None:
                process.terminate()
                try:process.wait(300)
                except subprocess.TimeoutExpired:
                    result['status']='failed';result['cleanup_error']='Child did not drain within 300s; container cleanup will terminate remaining processes'
                    break
        for handle in handles:handle.close()
        (out/'summary.json').write_text(json.dumps(result,indent=2))
    print('RESULT='+result['status'],flush=True)
    return 0 if result['status']=='passed' else 1


if __name__=='__main__':sys.exit(main())
