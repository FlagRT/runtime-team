"""Check locked v2 inference container environment before F05 telemetry run."""
import importlib.metadata as metadata
import json
from pathlib import Path
import sys
import torch
import torch_npu
import transformers
from flagprof.vendors.ascend.execution import physical_identity


def main():
    expected_die = int(sys.argv[1])
    lock = json.loads(Path('/tmp/telemetry/versions.json').read_text())
    env_spec = lock['environments']['infer']

    assert metadata.version('flagperf-inference') == '0.3.0', 'unexpected flagperf-inference version'
    for pkg, expected_ver in env_spec['baked_packages'].items():
        actual_ver = metadata.version(pkg)
        assert actual_ver == expected_ver, f'baked package mismatch {pkg}: {actual_ver} != {expected_ver}'

    torch.npu.init()
    assert 'torch_fl' not in sys.modules, 'torch_fl must not be loaded'
    assert torch._C._get_privateuse1_backend_name() == 'npu', 'unexpected privateuse1 backend'
    count = torch.npu.device_count()
    assert count == 1, f'expected 1 visible NPU device, got {count}'

    ident = physical_identity('npu:0')
    assert 'phyid' in ident and int(ident['phyid']) == expected_die, \
        f'phyid mismatch: {ident} vs expected {expected_die}'

    info = dict(
        flagperf_version=metadata.version('flagperf-inference'),
        baked_packages={k: metadata.version(k) for k in env_spec['baked_packages']},
        python=sys.version.split()[0],
        torch=torch.__version__,
        torch_npu=torch_npu.__version__,
        transformers=transformers.__version__,
        device_count=count,
        logical_device='npu:0',
        phyid=int(ident['phyid']),
        entity=ident.get('entity'),
        torch_fl_loaded='torch_fl' in sys.modules,
    )
    Path('/workspace/shared/device.json').write_text(json.dumps(info, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
