#!/usr/bin/env bash
# Run on the P800 host. The two database containers must already be available.
set -euo pipefail
if [[ ${1:-} == --help ]]; then
  echo "Usage: $0 --card <physical P800 index>"
  exit 0
fi
if [[ $# != 2 || $1 != --card || ! $2 =~ ^[0-9]+$ ]]; then
  echo "Usage: $0 --card <physical P800 index>" >&2
  exit 2
fi
card=$2
repo=$(cd "$(dirname "$0")/../../../../.." && pwd)
root=${P800_DATA_ROOT:-/data1/$(id -un)}
container=rag-ljy-p800-card$card
pci=$(xpu-smi -i "$card" | awk '$3 == "P800" {print tolower($7)}')
[[ $pci =~ ^0000[[:xdigit:]]{4}:[[:xdigit:]]{2}:[[:xdigit:]]{2}\.[0-7]$ ]] || { echo "Unknown PCI address for card $card" >&2; exit 1; }
pci=${pci:4}
node=
for entry in /sys/class/kunlun/xpu[0-9]*; do
  if [[ $(basename "$(readlink -f "$entry/device")") == "$pci" ]]; then
    node=/dev/${entry##*/}
    break
  fi
done
[[ -c $node ]] || { echo "No device node for $pci" >&2; exit 1; }
# Serialize concurrent launcher calls on this host.
exec 9>"/tmp/rag-p800-$(id -u)-card$card.lock"
flock -n 9 || { echo "Card $card startup already in progress" >&2; exit 1; }
if docker container inspect "$container" >/dev/null 2>&1; then
  devices=$(docker inspect --format '{{range .HostConfig.Devices}}{{println .PathOnHost}}{{end}}' "$container")
  [[ $(grep -Ec '^/dev/xpu[0-9]+$' <<< "$devices") == 1 ]] && grep -Fxq "$node" <<< "$devices" || { echo "Unexpected device mapping on $container" >&2; exit 1; }
  docker start "$container" >/dev/null
else
  image=$(awk '/^    image: / {print $2; exit}' "$repo/dev/images/kunlun-infer-vllm/v1/env/v1/docker-compose.yml")
  results="$root/experiments/rag/p800-card$card"
  mkdir -p "$results"
  args=()
  wheels=${P800_WHEELS:-$root/deploy/wheels}
  if [[ -d $wheels ]]; then args+=(--volume "$wheels:/p800-wheels:ro"); fi
  docker run -d --name "$container" --network "${P800_NETWORK:-rag-jliu171}" \
    -p "127.0.0.1:${P800_API_PORT:-8088}:8088" --device "$node" --device /dev/xpuctrl \
    --shm-size=4g --ulimit memlock=-1 --ulimit stack=67108864 \
    --env-file "${P800_DB_ENV:-$root/deploy/db.env}" -e DC_BACKEND=kunlun -e RAG_P800_PCI_ADDRESS="$pci" \
    -e RAG_MEMORY_PROBE_PROCESS=1 -e VLLM_FL_PREFER=vendor -e HF_HUB_OFFLINE=1 \
    -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONUNBUFFERED=1 -e MODEL_DIR=/models \
    -e RAG_GENERATION_BACKEND=vllm -e RAG_GENERATION_MODEL_PATH=/models/OneRec-8B \
    -e RAG_GENERATION_ENABLED=true -e RAG_RETRIEVAL_BACKENDS=elasticsearch,milvus \
    -e ELASTICSEARCH_URL=http://elasticsearch:9200 -e MILVUS_URI=http://milvus:19530 \
    -e ELASTICSEARCH_INDEX=nfcorpus-chunks-v1 -e MILVUS_COLLECTION=nfcorpus_chunks_v1 \
    -e RAG_EMBEDDING_BACKEND=vllm -e PYTHONPATH=/workspace-rag/dev/rag_ljy/src:/workspace-rag/dev/device-context/prototype \
    -v "$repo:/workspace-rag:ro" -v "$root/models:/models:ro" -v "$root/datasets:/datasets:ro" \
    -v "$results:/results" "${args[@]}" -w /workspace-rag/dev/rag_ljy --entrypoint /bin/bash "$image" -c 'exec sleep infinity'
fi
docker exec -e RAG_GENERATION_DIE="$card" -e RAG_P800_PCI_ADDRESS="$pci" "$container" bash scripts/runtime/p800/start_services.sh
