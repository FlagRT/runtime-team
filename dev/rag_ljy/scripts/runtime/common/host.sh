# Sourced by the three host launchers. Paths are independent of the caller's cwd.
project=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
repo=$(cd "$project/../.." && pwd)
owner=${SUDO_USER:-$(id -un)}

parse_card() {
    if [[ ${1:-} == --help ]]; then
        echo "Usage: $0 --card <physical card index>"
        exit 0
    fi
    if [[ $# != 2 || $1 != --card || ! $2 =~ ^(0|[1-9][0-9]*)$ ]]; then
        echo "Usage: $0 --card <physical card index>" >&2
        exit 2
    fi
    card=$2
    exec 9>"/tmp/rag-$platform-$(id -u)-card$card.lock"
    flock -n 9 || { echo "$platform card $card startup already in progress" >&2; exit 1; }
}

# Do not print the inspect payload: Config.Env also contains DB credentials.
container_exists() {
    docker container inspect "$container" >/dev/null 2>&1
}

# Shared arguments for the two single-card platforms. Database services and
# indexes have their own lifecycle and are never recreated here.
start_single_card() {
    if container_exists; then
        local devices
        devices=$(docker inspect --format '{{range .HostConfig.Devices}}{{println .PathOnHost}}{{end}}' "$container")
        if [[ $(grep -Ec "$device_pattern" <<< "$devices") != 1 ]] || ! grep -Fxq "$node" <<< "$devices"; then
            echo "Unexpected device mapping on $container (expected $node)" >&2
            exit 1
        fi
        docker start "$container" >/dev/null
    else
        [[ -c $node ]] || { echo "No device $node" >&2; exit 1; }
        [[ -f $db_env ]] || { echo "Missing database configuration: $db_env" >&2; exit 1; }
        for model in OneRec-8B Qwen/Qwen3-Embedding-0.6B Qwen/Qwen3-Reranker-0.6B; do
            [[ -f $root/models/$model/config.json ]] || { echo "Missing model $root/models/$model" >&2; exit 1; }
        done
        mkdir -p "$results"
        docker run -d --name "$container" --network "$network" -p "127.0.0.1:$api_port:8088" \
            --device "$node" --ulimit memlock=-1 --ulimit stack=67108864 \
            --env-file "$db_env" -e DC_BACKEND="$backend" -e RAG_GENERATION_DIE="$card" \
            -e RAG_MEMORY_PROBE_PROCESS=1 -e HF_HUB_OFFLINE=1 -e PYTHONDONTWRITEBYTECODE=1 \
            -e PYTHONUNBUFFERED=1 -e MODEL_DIR=/models -e RAG_EMBEDDING_BACKEND=vllm \
            -e RAG_GENERATION_BACKEND=vllm -e RAG_GENERATION_MODEL_PATH=/models/OneRec-8B \
            -e RAG_GENERATION_ENABLED=true -e RAG_RETRIEVAL_BACKENDS=elasticsearch,milvus \
            -e ELASTICSEARCH_URL=http://elasticsearch:9200 -e MILVUS_URI=http://milvus:19530 \
            -e ELASTICSEARCH_INDEX=nfcorpus-chunks-v1 -e MILVUS_COLLECTION=nfcorpus_chunks_v1 \
            -e PYTHONPATH=/workspace-rag/dev/rag_ljy/src:/workspace-rag/dev/device-context/prototype \
            -v "$repo:/workspace-rag:ro" -v "$root/models:/models:ro" -v "$root/datasets:/datasets:ro" \
            -v "$results:/results" -w /workspace-rag/dev/rag_ljy \
            "${run_args[@]}" "$image" "${command[@]}"
    fi
    docker exec -e RAG_GENERATION_DIE="$card" "${exec_args[@]}" "$container" \
        bash "scripts/runtime/$platform/start_services.sh"
}
