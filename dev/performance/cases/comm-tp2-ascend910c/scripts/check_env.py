"""Check locked v4 training/comm runtime environment before TP2 communication run."""
import importlib.metadata as metadata
import json
from pathlib import Path
import sys
import torch
import torch_npu
import transformers
import flagcx
from flagprof.vendors.ascend.execution import physical_identity


def main():
    expected_dies = [int(sys.argv[1]), int(sys.argv[2])]
    lock = json.loads(Path('versions.json').read_text())
    env_spec = lock['environments']['train']

    assert metadata.version('flagperf-inference') == '0.3.0', 'unexpected flagperf-inference version'
    assert metadata.version('accelerate') == lock['runner_extras']['accelerate']['version'], 'unexpected accelerate version'
    for pkg, expected_ver in env_spec['baked_packages'].items():
        actual_ver = metadata.version(pkg)
        assert actual_ver == expected_ver, f'baked package mismatch {pkg}: {actual_ver} != {expected_ver}'

    torch.npu.init()
    assert 'torch_fl' not in sys.modules, 'torch_fl must not be loaded in Route A'
    assert torch._C._get_privateuse1_backend_name() == 'npu', 'unexpected privateuse1 backend'
    count = torch.npu.device_count()
    assert count == 2, f'expected 2 visible NPU devices, got {count}'

    mapped = []
    for idx in range(count):
        ident = physical_identity(f'npu:{idx}')
        assert 'phyid' in ident, f'physical_identity failed for npu:{idx}: {ident}'
        mapped.append(dict(logical=idx, phyid=int(ident['phyid']), entity=ident.get('entity')))
    actual_dies = [m['phyid'] for m in mapped]
    assert sorted(actual_dies) == sorted(expected_dies), f'phyid mismatch {actual_dies} != {expected_dies}'

    info = dict(
        flagperf_version=metadata.version('flagperf-inference'),
        accelerate_version=metadata.version('accelerate'),
        baked_packages={k: metadata.version(k) for k in env_spec['baked_packages']},
        python=sys.version.split()[0],
        torch=torch.__version__,
        torch_npu=torch_npu.__version__,
        transformers=transformers.__version__,
        flagcx_file=getattr(flagcx, '__file__', None),
        device_count=count,
        device_mapping=mapped,
        torch_fl_loaded='torch_fl' in sys.modules,
    )
    Path('device.json').write_text(json.dumps(info, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
