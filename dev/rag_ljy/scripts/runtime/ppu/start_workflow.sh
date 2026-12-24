#!/usr/bin/env bash
set -euo pipefail
platform=ppu
source "$(dirname "${BASH_SOURCE[0]}")/../common/host.sh"
parse_card "$@"
backend=ppu
node=/dev/alixpu_ppu$card
device_pattern='^/dev/alixpu_ppu[0-9]+$'
root=${PPU_DATA_ROOT:-/bmcp_lvm_fs/$owner}
container=${PPU_CONTAINER:-rag-ljy-ppu-card$card}
network=${PPU_NETWORK:-rag-ljy-ppu112}
api_port=${PPU_API_PORT:-8088}
deployment=${PPU_DEPLOY_DIR:-$root/deploy/ppu}
db_env=${PPU_DB_ENV:-$deployment/db.env}
results=${PPU_RESULTS:-$root/experiments/rag/ppu-card$card}
image=${PPU_IMAGE:-harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012}
run_args=(--shm-size=16g --device /dev/alixpu --device /dev/alixpu_ctl
          -e CUDA_VISIBLE_DEVICES="$card" -v "$deployment:/deployment:ro")
if [[ -d $root/databases ]]; then run_args+=(-v "$root/databases:/database-export:ro"); fi
# Keep the vendor entrypoint for PPU SDK initialization.
command=(sleep infinity)
exec_args=(-e RAG_WORKFLOW_PPU_CARD="$card")
start_single_card
