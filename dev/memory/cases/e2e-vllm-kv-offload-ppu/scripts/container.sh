#!/usr/bin/env bash
set -eo pipefail

source /usr/local/PPU_SDK/envsetup.sh
export UMD_PLATFORM_TYPE=1 HGGC_DRIVER_CANDIDATE=UMD

if [[ "$1" == probe ]]; then
  exec timeout --kill-after=3s 60s python -u - <<'PY'
import time
import torch

start = time.monotonic()
count = torch.cuda.device_count()
print(f"torch={torch.__version__} visible_devices={count}", flush=True)
if count != 1:
    raise RuntimeError(f"Expected one visible PPU, found {count}")
print(f"device={torch.cuda.get_device_name(0)} allocating 4 KiB", flush=True)
tensor = torch.zeros(1024, device="cuda:0", dtype=torch.float32)
print("synchronizing", flush=True)
torch.cuda.synchronize(0)
print(f"PPU_PROBE_PASS bytes={tensor.nbytes} seconds={time.monotonic() - start:.3f}", flush=True)
PY
fi

export PYTHONPATH="/flagmemory${PYTHONPATH:+:$PYTHONPATH}"
export GEMS_VENDOR=thead VLLM_PLUGINS=fl
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
config='{"kv_connector":"PpuSimpleCPUOffloadConnector","kv_connector_module_path":"flagmemory.tiering.offload.ppu","kv_role":"kv_both","kv_connector_extra_config":{"cpu_bytes_to_use":1073741824}}'
exec vllm serve /model --served-model-name qwen2.5-0.5b-instruct \
  --host 127.0.0.1 --port 8100 --tensor-parallel-size 1 --enforce-eager \
  --enable-prefix-caching --max-model-len 1024 --max-num-seqs 1 \
  --gpu-memory-utilization 0.3 --kv-cache-memory-bytes 134217728 \
  --kv-transfer-config "$config" > /case-out/vllm.log 2>&1
