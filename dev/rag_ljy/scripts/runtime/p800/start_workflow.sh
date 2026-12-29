#!/usr/bin/env bash
set -euo pipefail
platform=p800
source "$(dirname "${BASH_SOURCE[0]}")/../common/host.sh"
parse_card "$@"
backend=kunlun
root=${P800_DATA_ROOT:-/data1/$owner}
container=${P800_CONTAINER:-rag-ljy-p800-card$card}
network=${P800_NETWORK:-rag-jliu171}
api_port=${P800_API_PORT:-8088}
db_env=${P800_DB_ENV:-$root/deploy/db.env}
results=${P800_RESULTS:-$root/experiments/rag/p800-card$card}
device_pattern='^/dev/xpu[0-9]+$'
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
image=${P800_IMAGE:-$(awk '/^    image: / {print $2; exit}' "$repo/dev/images/kunlun-infer-vllm/v1/env/v1/docker-compose.yml")}
run_args=(--shm-size=4g --device /dev/xpuctrl --entrypoint /bin/bash
          -e RAG_P800_PCI_ADDRESS="$pci" -e VLLM_FL_PREFER=vendor)
wheels=${P800_WHEELS:-$root/deploy/wheels}
if [[ -d $wheels ]]; then run_args+=(-v "$wheels:/p800-wheels:ro"); fi
command=(-c 'exec sleep infinity')
exec_args=(-e RAG_P800_PCI_ADDRESS="$pci" -e RAG_WORKFLOW_P800_CARD="$card")
start_single_card
