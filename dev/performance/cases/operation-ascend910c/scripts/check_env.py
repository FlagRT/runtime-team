"""Verify v4/env/v0 baked packages, Torch-FL opt-in, msprof/mstx, and native zero-shim operation/runtime resolution."""
from importlib import metadata
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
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

# Confirm baked flagos-device-context package remains intact in site-packages
import runtime as baked_runtime  # noqa: E402
baked_runtime_file = str(Path(baked_runtime.__file__).resolve())
if 'site-packages/runtime/__init__.py' not in baked_runtime_file:
    raise RuntimeError(f'unexpected baked runtime location: {baked_runtime_file}')

# Confirm FlagPerf/operation/run.py resolves operation/runtime natively with zero shim and zero PYTHONPATH
clean_env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
probe = subprocess.run(
    [sys.executable, '/workspace/FlagPerf/operation/run.py', 'list', '--names-only'],
    env=clean_env, capture_output=True, text=True, check=False,
)
if probe.returncode != 0 or len([l for l in probe.stdout.splitlines() if l.strip()]) != 52:
    raise RuntimeError(f'native zero-shim operation/run.py failed (rc={probe.returncode}): {probe.stderr}')

op_init = Path('/workspace/FlagPerf/operation/runtime/__init__.py')
if not op_init.is_file():
    raise RuntimeError(f'missing regular package marker: {op_init}')

import torch_fl  # noqa: E402
import torch  # noqa: E402
import triton  # noqa: E402

backend = torch._C._get_privateuse1_backend_name()
if backend != 'flagos' or not hasattr(torch, 'flagos'):
    raise RuntimeError(f'expected PrivateUse1=flagos, got {backend!r}')
msprof_path = shutil.which('msprof')
if not msprof_path:
    raise RuntimeError('msprof not found in container PATH')
mstx_spec = importlib.util.find_spec('mstx')
if mstx_spec is None:
    raise RuntimeError('mstx module not found')

info = {
    'python': sys.version.split()[0],
    'torch': metadata.version('torch'),
    'torch_npu_installed': metadata.version('torch_npu'),
    'torch_fl': metadata.version('torch-fl'),
    'flag_gems': metadata.version('flag-gems'),
    'flagtree': metadata.version('flagtree'),
    'triton': getattr(triton, '__version__', 'unknown'),
    'baked_packages': baked,
    'baked_device_context_runtime': baked_runtime_file,
    'operation_runtime_init': str(op_init),
    'operation_zero_shim_list_count': 52,
    'privateuse1_backend': backend,
    'msprof': msprof_path,
    'mstx': mstx_spec.origin,
    'visible_devices': os.environ.get('ASCEND_RT_VISIBLE_DEVICES'),
}
Path(sys.argv[1]).write_text(json.dumps(info, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(info, indent=2, sort_keys=True))
