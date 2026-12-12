#!/usr/bin/env bash
# Invoked inside the tele4 container by start_workflow.sh.
set -euo pipefail
export PATH=/root/miniconda/envs/python310_torch29_cuda/bin:$PATH
unset XPU_EVENT_KL3_ENABLE XMLIR_MATMUL_FAST_MODE
healthy() { curl -fsS --max-time 2 "http://127.0.0.1:$1/health" >/dev/null 2>&1; }
start_service() {
  local port=$1 log=$2
  shift 2
  if healthy "$port"; then return; fi
  log="/results/p800-$log-$(date -u +%Y%m%dT%H%M%S)-$$.log"
  "$@" </dev/null >"$log" 2>&1 &
  local pid=$!
  for ((i=0; i<180; i++)); do
    if healthy "$port"; then return; fi
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    sleep 2
  done
  echo "Startup failed on $port. See $log" >&2
  tail -20 "$log" >&2
  kill -TERM "$pid" 2>/dev/null || true
  return 1
}
if ! healthy 8089; then
  python scripts/runtime/p800/align_pooling.py
fi
if ! python -c 'import pymilvus, elasticsearch'; then
  wheels=/p800-wheels
  [[ -d $wheels ]] || wheels=/deployment/wheels
  python -m pip install --no-index --find-links="$wheels" pymilvus elasticsearch
fi
engine=(python -m vllm.entrypoints.openai.api_server)
start_service 8090 generation "${engine[@]}" --model /models/OneRec-8B --served-model-name onerec-8b \
  --dtype bfloat16 --enforce-eager --gpu-memory-utilization 0.40 --max-model-len 5120 \
  --max-num-seqs 4 --max-num-batched-tokens 4096 --host 127.0.0.1 --port 8090
start_service 8089 embedding "${engine[@]}" --model /models/Qwen/Qwen3-Embedding-0.6B \
  --served-model-name rag-embedding --runner pooling --no-enable-prefix-caching --convert embed \
  --dtype bfloat16 --enforce-eager --gpu-memory-utilization 0.12 --max-model-len 8192 \
  --max-num-seqs 8 --host 127.0.0.1 --port 8089
start_service 8088 api env XPU_ENABLE_PROFILER_TRACING=1 python -u scripts/runtime/serve_queries.py \
  --device cuda:0 --host 0.0.0.0 --max-inflight 0 --stage-queue-capacity 8 \
  --max-reranker-batch-size 32 --memory-admission --memory-allow-unverified-scope --generation
curl -fsS http://127.0.0.1:8088/health | python -c '
import json, os, sys
h = json.load(sys.stdin)
if (h["status"] != "ready" or h.get("physical_card") != int(os.environ["RAG_GENERATION_DIE"])
    or h.get("memory_topology") != "shared_device" or not h["memory_admission"]["enabled"]
    or set(h["retrieval_backends"]) != {"milvus", "elasticsearch"}):
    sys.exit("Unexpected RAG health or P800 device mapping")
print("WORKFLOW=ready card=%d" % h["physical_card"])'
