"""Verify locked v4/env/v0 container packages and Torch-FL opt-in on die 0."""
from importlib import metadata
import json
import os
from pathlib import Path
import sys

expected_baked = {
    'flagos-device-context': '0.4.0',
    'flagmemory': '0.3.0',
    'flagrt-framework-adapter': '0.4.0',
    'cann-shmem': '1.6.0',
}

baked = {name: metadata.version(name) for name in expected_baked}
for name, ver in expected_baked.items():
    if baked[name] != ver:
        raise RuntimeError(f'baked package mismatch {name}: {baked[name]} != {ver}')

if os.environ.get('TORCH_DEVICE_BACKEND_AUTOLOAD') != '0':
    raise RuntimeError('TORCH_DEVICE_BACKEND_AUTOLOAD must be 0 for Torch-FL opt-in')

import torch_fl  # noqa: E402
import torch  # noqa: E402
import triton  # noqa: E402
import flag_gems  # noqa: E402
import flagcx  # noqa: E402
from flag_gems.ops.scaled_mm import scaled_mm  # noqa: E402

backend = torch._C._get_privateuse1_backend_name()
if backend != 'flagos' or not hasattr(torch, 'flagos'):
    raise RuntimeError(f'expected PrivateUse1=flagos, got {backend!r}')

torch.flagos.set_device(0)
dev = torch.device('flagos:0')
probe = torch.ones((64, 64), dtype=torch.float16, device=dev)
out = torch.mm(probe, probe)
torch.flagos.synchronize()
mean_val = float(out.float().mean().cpu().item())
if abs(mean_val - 64.0) > 1e-2:
    raise RuntimeError(f'unexpected torch.flagos smoke mm mean: {mean_val}')

info = {
    'python': sys.version.split()[0],
    'torch': metadata.version('torch'),
    'torch_npu_installed': metadata.version('torch_npu'),
    'torch_fl': metadata.version('torch-fl'),
    'flag_gems': metadata.version('flag-gems'),
    'flagtree': metadata.version('flagtree'),
    'triton': getattr(triton, '__version__', 'unknown'),
    'flagcx': metadata.version('flagcx'),
    'flagcx_file': str(Path(flagcx.__file__).resolve()),
    'baked_packages': baked,
    'privateuse1_backend': backend,
    'scaled_mm_callable': callable(scaled_mm),
    'flagos_mm_smoke_mean': mean_val,
    'visible_devices': os.environ.get('ASCEND_RT_VISIBLE_DEVICES'),
}
Path(sys.argv[1]).write_text(json.dumps(info, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(info, indent=2, sort_keys=True))
