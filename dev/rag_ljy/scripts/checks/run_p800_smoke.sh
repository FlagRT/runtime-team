#!/usr/bin/env bash
# Run from the P800 host; the mounted repository and model weights are read-only.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../../../.." && pwd)
card=${XPU_CARD:?set XPU_CARD to an idle physical P800 card}
[[ $card =~ ^[0-9]+$ ]]
pci=$(xpu-smi -i "$card" | awk '$2 ~ /^[0-9]+$/ && $3 == "P800" {print tolower($7)}')
[[ $pci =~ ^[0-9a-f]{8}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]$ ]] || { echo "Cannot resolve PCI address for card $card" >&2; exit 1; }
node=
for entry in /sys/class/kunlun/xpu[0-9]*; do
  if [[ $(basename "$(readlink -f "$entry/device")") == "${pci:4}" ]]; then
    node=/dev/${entry##*/}
    break
  fi
done
[[ -c $node ]] || { echo "Cannot map $pci to a device node" >&2; exit 1; }
models=${MODEL_ROOT:-/data1/$USER/models}
out=${OUTPUT_ROOT:-/data1/$USER/experiments}/rag/p800
mkdir -p "$out"
run=$(mktemp -d "$out/$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")
echo "OUTPUT=$run"
image=$(awk '/^    image: / {print $2; exit}' "$repo/dev/images/kunlun-infer-vllm/v1/env/v1/docker-compose.yml")
docker=(docker)
if ! docker info >/dev/null 2>&1; then docker=(sudo docker); fi
{
  git -C "$repo" rev-parse HEAD
  git -C "$repo" status --short
  echo "physical_xpu=$card pci=$pci node=$node image=$image"
  "${docker[@]}" image inspect --format '{{.Id}}' "$image"
  "${docker[@]}" run --rm --pull=never --network none --device "$node" --device /dev/xpuctrl \
    --ulimit memlock=-1 --ulimit stack=67108864 --entrypoint /bin/bash \
    -v "$repo:/rag-src:ro" -v "$models:/models:ro" -w /rag-src/dev/rag_ljy \
    -e DC_BACKEND=kunlun -e PYTHONUNBUFFERED=1 -e PYTHONDONTWRITEBYTECODE=1 \
    -e HF_HUB_OFFLINE=1 -e PYTHONPATH=/rag-src/dev/rag_ljy/src:/rag-src/dev/device-context/prototype \
    "$image" -ec '
      unset XPU_EVENT_KL3_ENABLE
      py=/root/miniconda/envs/python310_torch29_cuda/bin/python
      "$py" -m pytest -q -p no:cacheprovider tests/test_admission.py tests/test_priority.py
      timeout -s ABRT -k 5s 60s "$py" -X faulthandler scripts/checks/check_device.py
      timeout -k 5s 4m "$py" scripts/checks/check_p800_models.py
    '
} 2>&1 | tee "$run/result.log"
