"""Check locked v4 training runtime environment before F06 component comparison & operator replay."""
import importlib.metadata as metadata
import json
from pathlib import Path
import sys
import torch
import torch_npu
import transformers
import triton
import flag_gems
from flagprof.vendors.ascend.execution import physical_identity


def main():
    expected_die = int(sys.argv[1])
    lock = json.loads(Path('versions.json').read_text())
    env_spec = lock['environments']['train']

    assert metadata.version('flagperf-inference') == '0.3.0', 'unexpected flagperf-inference version'
    for pkg, expected_ver in env_spec['baked_packages'].items():
        actual_ver = metadata.version(pkg)
        assert actual_ver == expected_ver, f'baked package mismatch {pkg}: {actual_ver} != {expected_ver}'

    torch.npu.init()
    assert 'torch_fl' not in sys.modules, 'torch_fl must not be loaded in Route A'
    assert torch._C._get_privateuse1_backend_name() == 'npu', 'unexpected privateuse1 backend'
    count = torch.npu.device_count()
    assert count == 1, f'expected 1 visible NPU device under ASCEND_RT_VISIBLE_DEVICES=0, got {count}'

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
        triton=triton.__version__,
        triton_file=getattr(triton, '__file__', None),
        flaggems_file=getattr(flag_gems, '__file__', None),
        device_count=count,
        logical_device='npu:0',
        phyid=int(ident['phyid']),
        entity=ident.get('entity'),
        torch_fl_loaded='torch_fl' in sys.modules,
    )
    Path('device.json').write_text(json.dumps(info, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
