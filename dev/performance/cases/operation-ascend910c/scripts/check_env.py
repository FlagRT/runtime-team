"""Verify v4/env/v0 baked packages, Torch-FL opt-in, msprof/mstx, and PEP-420 runtime resolution."""
from importlib import metadata
import importlib.util
import json
import os
from pathlib import Path
import shutil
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

import runtime.cli  # noqa: E402
resolved_cli = str(Path(runtime.cli.__file__).resolve())
if '/operation/runtime/cli.py' not in resolved_cli and '/source/runtime/cli.py' not in resolved_cli:
    raise RuntimeError(f'PEP-420 runtime shim failed; resolved {resolved_cli}')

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
    'privateuse1_backend': backend,
    'operation_runtime_cli': resolved_cli,
    'msprof': msprof_path,
    'mstx': mstx_spec.origin,
    'visible_devices': os.environ.get('ASCEND_RT_VISIBLE_DEVICES'),
}
Path(sys.argv[1]).write_text(json.dumps(info, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(info, indent=2, sort_keys=True))
