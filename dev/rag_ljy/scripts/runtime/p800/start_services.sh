#!/usr/bin/env bash
set -euo pipefail
[[ ${DC_BACKEND:-} == kunlun && -n ${RAG_P800_PCI_ADDRESS:-} && ${RAG_GENERATION_DIE:-} =~ ^[0-9]+$ ]] ||
    { echo "Expected one P800 identified by PCI address" >&2; exit 1; }
platform=p800
source "$(dirname "${BASH_SOURCE[0]}")/../common/single_card.sh"
log_prefix=p800-
export PATH=/root/miniconda/envs/python310_torch29_cuda/bin:$PATH
unset XPU_EVENT_KL3_ENABLE XMLIR_MATMUL_FAST_MODE
if ! python -c 'import pymilvus, elasticsearch'; then
    wheels=/p800-wheels
    [[ -d $wheels ]] || wheels=/deployment/wheels
    python -m pip install --no-index --find-links="$wheels" pymilvus elasticsearch
fi
prepare_embedding() {
    python scripts/runtime/common/align_pooling.py
}
api_env=(XPU_ENABLE_PROFILER_TRACING=1)
start_single_card_services
