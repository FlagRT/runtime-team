#!/usr/bin/env bash
set -euo pipefail
[[ ${DC_BACKEND:-} == ppu && ${CUDA_VISIBLE_DEVICES:-} =~ ^[0-9]+$ &&
   $CUDA_VISIBLE_DEVICES == "${RAG_GENERATION_DIE:-}" && -c /dev/alixpu_ppu$CUDA_VISIBLE_DEVICES ]] ||
    { echo "Expected one pinned PPU for all three models" >&2; exit 1; }
platform=ppu
source "$(dirname "${BASH_SOURCE[0]}")/../common/single_card.sh"

# Isolate DB wheels (including protobuf) from both vLLM servers.
api_env=(PYTHONPATH="/opt/rag-db:${PYTHONPATH:-}")
if ! env "${api_env[@]}" python -c 'import pymilvus, elasticsearch'; then
    python -m pip install --no-index --no-deps --target /opt/rag-db /deployment/wheels/*.whl
    env "${api_env[@]}" python -c 'import pymilvus, elasticsearch'
fi
prepare_embedding() {
    # Only the embedding process should see this compatibility copy of the FL plugin.
    local overlay
    overlay=$(mktemp -d /tmp/rag-ppu-pooling.XXXXXXXX)
    cp -r /opt/vllm-plugin-FL/vllm_fl "$overlay/"
    python scripts/runtime/common/align_pooling.py "$overlay/vllm_fl/worker/worker.py"
    embedding_env=(PYTHONPATH="$overlay:${PYTHONPATH:-}")
}
start_single_card_services
