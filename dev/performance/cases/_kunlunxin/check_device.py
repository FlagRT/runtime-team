"""Check the exact host-to-framework binding before the measured workload."""
import importlib.metadata as md
import json
import os
from pathlib import Path

import torch
import flagprof
from flagprof.vendors.kunlunxin.session import hardware_identity

devices = json.loads(Path(os.environ['FLAGPROF_P800_IDENTITY']).read_text())['devices']
if torch.cuda.device_count() != len(devices) or 'XPU_EVENT_KL3_ENABLE' in os.environ:
    raise RuntimeError('unexpected device visibility or K-3')
observed = [hardware_identity(i) for i in range(len(devices))]
if [d['uuid'] for d in observed] != [d['uuid'] for d in devices]:
    raise RuntimeError('framework UUID order differs from host selection')
data = dict(devices=observed, torch=torch.__version__, package=md.version('flagperf-inference'),
            transformers=md.version('transformers'), module=flagprof.__file__)
if data['package'] != '0.3.1' or '/site-packages/' not in data['module']:
    raise RuntimeError('package identity mismatch')
Path('/case/out/device.json').write_text(json.dumps(data, indent=2))
print(data)
