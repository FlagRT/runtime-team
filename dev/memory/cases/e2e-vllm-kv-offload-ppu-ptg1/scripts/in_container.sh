#!/usr/bin/env bash
set -eo pipefail
source /usr/local/PPU_SDK/envsetup.sh
export UMD_PLATFORM_TYPE=1 HGGC_DRIVER_CANDIDATE=UMD
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export PYTHONPATH="/flagmemory${PYTHONPATH:+:$PYTHONPATH}"
export HF_HOME=/tmp/hf XDG_CACHE_HOME=/tmp/cache TRITON_CACHE_DIR=/tmp/triton
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
if [[ $1 == probe ]]; then
    exec timeout --kill-after=5s 60s python3 /case/device_probe.py
fi
exec vllm serve /model --host 127.0.0.1 --port 8100 \
    --served-model-name ptg1-kv-offload --tensor-parallel-size 1 \
    --enforce-eager --max-model-len 1024 --max-num-seqs 1 \
    --gpu-memory-utilization "$PPU_MEMORY_UTILIZATION" \
    --enable-prefix-caching \
    --kv-transfer-config '{"kv_connector":"PpuSimpleCPUOffloadConnector","kv_connector_module_path":"flagmemory.tiering.offload.ppu","kv_role":"kv_both","kv_connector_extra_config":{"cpu_bytes_to_use":8589934592}}'
