#!/usr/bin/env python3
"""Real full-RAG generation queue contention with the running admission policy."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import threading
import time

from check_generation_50 import ROOT, http, validate_service, validate_vllm_workflow, telemetry_error, response_checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=['milvus', 'elasticsearch'], required=True)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    url = 'http://127.0.0.1:8088'
    def health():
        code, _, value = http(url+'/health')
        if code != 200:
            raise RuntimeError('API unavailable')
        validate_service(value, args.backend, 1024)
        validate_vllm_workflow(value)
        error = telemetry_error(value)
        if error:
            raise RuntimeError(error)
        return value
    initial = health()
    if initial['inflight'] or initial['memory_admission']['reserved_mib']:
        raise RuntimeError('Wait for previous run to drain')
    if not args.run:
        print('PREFLIGHT=passed')
        return 0
    with open('/tmp/rag-watermarks-modes.lock','w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        output = ROOT/'experiment_outputs/checks/priority_generation_contention'/args.backend/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        output.mkdir(parents=True)
        print('OUTPUT='+str(output), flush=True)
        (output/'manifest.json').write_text(json.dumps({'health_before':initial,'backend':args.backend,
            'scope':'real full RAG with corpus retrieval and long requested answers','output_limit':1024},indent=2))
        (output/Path(__file__).name).write_text(Path(__file__).read_text())
        rows, errors, samples = [], [], []
        stop = threading.Event()
        unsafe = threading.Event()
        mutex = threading.Lock()
        query = ('Explain dietary fiber and human health using the retrieved evidence. Write a detailed educational review '
                 'of at least 1500 words, with separate sections on types of fiber, digestive mechanisms, microbiome, '
                 'cardiovascular evidence, metabolic effects, study limitations and practical food examples. '
                 'Explain each section in several full paragraphs and distinguish source evidence from uncertainty.')
        def send(index, priority):
            if unsafe.is_set():
                return
            body = {'query':query,'retrieval_backend':args.backend,'generate':True,'priority':priority,
                    'max_new_tokens':1024,'retriever_top_k':20,'coarse_top_k':20,'fine_top_k':3,'reranker_batch_size':1}
            row = {'index':index,'request':body,'sent':time.monotonic()}
            try:
                health()
                row['status'],row['headers'],row['response'] = http(url+'/query',body,timeout=600)
                row['complete_generation'] = response_checks(row,1024,4096)
                if row['status'] == 200:
                    row['complete_generation'] &= row['response'].get('retrieval_backend') == args.backend
                elif row['status'] != 503:
                    raise RuntimeError('Unexpected HTTP '+str(row['status']))
            except Exception as error:
                row['error'] = repr(error)
                errors.append(repr(error)); unsafe.set()
            row['completed'] = time.monotonic()
            with mutex:
                rows.append(row)
                with (output/'requests.jsonl').open('a') as stream:
                    stream.write(json.dumps(row,ensure_ascii=False)+'\n')
            trace = row.get('response',{}).get('scheduling',{}).get('stages',{}).get('generation',[])
            print(json.dumps({'index':index,'priority':priority,'http':row.get('status'),'generation':trace}),flush=True)
        def monitor():
            with (output/'memory.jsonl').open('w') as stream:
                while not stop.is_set():
                    try:
                        h = health()
                        samples.append(h)
                        stream.write(json.dumps({'time':time.monotonic(),'health':h})+'\n'); stream.flush()
                    except Exception as error:
                        errors.append(repr(error)); unsafe.set(); return
                    stop.wait(.2)
        def await_queue(predicate):
            end = time.monotonic()+90
            while time.monotonic()<end and not unsafe.is_set():
                if predicate(health()['stage_queues']['generation']):
                    return
                time.sleep(.1)
            raise RuntimeError('Required real generation queue contention did not develop')
        watcher = threading.Thread(target=monitor)
        watcher.start()
        try:
            with ThreadPoolExecutor(20) as clients:
                futures = [clients.submit(send,i,'high') for i in range(4)]
                await_queue(lambda stage: stage['running']==4)
                futures += [clients.submit(send,i,'low') for i in range(4,12)]
                await_queue(lambda stage: stage['queued']>=2)
                futures += [clients.submit(send,i,'high') for i in range(12,16)]
                futures += [clients.submit(send,i,'normal') for i in range(16,20)]
                for future in futures:
                    future.result()
        except Exception as error:
            errors.append(repr(error))
        finally:
            stop.set(); watcher.join(10)
        decisions = [d for r in rows for d in r.get('response',{}).get('scheduling',{}).get('stages',{}).get('generation',[])]
        overtakes = [d for d in decisions if d['overtook_lower_priority']>0]
        aging = [d for d in decisions if d['priority']!=d['effective_priority'] and d['wait_ms']>=30000]
        end=time.monotonic()+30
        after=health()
        while (after['inflight'] or after['memory_admission']['reserved_mib']) and time.monotonic()<end:
            time.sleep(.2); after=health()
        def expected_result(row):
            if row.get('complete_generation'):
                return True
            detail = row.get('response', {}).get('detail', {})
            return (row.get('status') == 503 and isinstance(detail, dict)
                    and detail.get('reason') == 'request_budget'
                    and bool(row.get('headers', {}).get('retry-after')))
        complete = len(rows)==20 and all(expected_result(r) for r in rows)
        passed = complete and overtakes and aging and not errors and after['inflight']==0 and after['memory_admission']['reserved_mib']==0
        summary={'status':'passed' if passed else 'incomplete','backend':args.backend,'requests':len(rows),
            'complete_generation':sum(bool(r.get('complete_generation')) for r in rows),
            'acceptance':'generation priority overtaking and real >=30s aging; accepted requests complete; budget rejections recorded',
            'http_503':sum(r.get('status')==503 for r in rows),'generation_overtakes':overtakes,
            'generation_aging':aging,'errors':errors,'health_after':after}
        (output/'summary.json').write_text(json.dumps(summary,indent=2))
        print('RESULT='+summary['status'],flush=True)
        return 0 if passed else 2

if __name__=='__main__':
    raise SystemExit(main())
