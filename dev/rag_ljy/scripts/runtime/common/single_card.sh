# Shared by the tele4 and PPU route-2 containers. Source from start_services.sh.
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
exec 9>"/tmp/rag-$platform-start.lock"
flock -n 9 || { echo "Another RAG startup is in progress" >&2; exit 1; }

healthy() {
    curl -fsS --noproxy '*' --max-time 3 "http://127.0.0.1:$1/health" >/dev/null 2>&1
}

start_service() {
    local port=$1 log="/results/${log_prefix:-}$2-$(date -u +%Y%m%dT%H%M%S)-$$.log"
    shift 2
    if healthy "$port"; then return; fi
    "$@" 9>&- </dev/null >"$log" 2>&1 &
    local pid=$!
    for ((i=0; i<180; i++)); do
        if healthy "$port"; then return; fi
        kill -0 "$pid" 2>/dev/null || break
        sleep 2
    done
    echo "Startup failed on $port. See $log" >&2
    tail -30 "$log" >&2
    kill -TERM "$pid" 2>/dev/null || true
    return 1
}

embedding_env=()
api_env=()
start_single_card_services() {
    local engine=(python -m vllm.entrypoints.openai.api_server --host 127.0.0.1 --dtype bfloat16 --enforce-eager)
    start_service 8090 generation "${engine[@]}" --port 8090 \
        --model /models/OneRec-8B --served-model-name onerec-8b \
        --gpu-memory-utilization 0.40 --max-model-len 5120 --max-num-seqs 4 --max-num-batched-tokens 4096
    if ! healthy 8089; then
        prepare_embedding
        start_service 8089 embedding env "${embedding_env[@]}" "${engine[@]}" --port 8089 \
            --model /models/Qwen/Qwen3-Embedding-0.6B --served-model-name rag-embedding \
            --runner pooling --no-enable-prefix-caching --convert embed --gpu-memory-utilization 0.12 \
            --max-model-len 8192 --max-num-seqs 8
        # An incompatible FL worker can pass /health but fail on the first pooling request.
        curl -fsS --noproxy '*' --max-time 120 http://127.0.0.1:8089/v1/embeddings \
            -H 'Content-Type: application/json' \
            -d '{"model":"rag-embedding","input":["test embedding"],"encoding_format":"float"}' |
            python -c 'import json,math,sys
v=json.load(sys.stdin)["data"][0]["embedding"]
if len(v)!=1024 or not all(map(math.isfinite,v)) or not any(v): sys.exit("Invalid embedding")'
    fi
    start_service 8088 api env "${api_env[@]}" python -u scripts/runtime/serve_queries.py \
        --device cuda:0 --host 0.0.0.0 --max-inflight 0 --stage-queue-capacity 8 \
        --max-reranker-batch-size 32 --memory-admission --memory-allow-unverified-scope --generation
    python scripts/runtime/common/check_single_card.py
}
