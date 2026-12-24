"""Verify container Python, FlagPerf 0.3.0, and Ascend logical-to-physical mapping."""
import importlib.metadata as md
import json
import sys
from pathlib import Path

import torch
import torch_npu
import transformers
import flagprof
from flagprof.vendors.ascend.execution import physical_identity

torch.npu.init()
device = physical_identity('npu:0')
device.update(count=torch.npu.device_count(), backend=torch._C._get_privateuse1_backend_name(),
              torch_fl_loaded='torch_fl' in sys.modules, torch_npu=torch_npu.__version__,
              torch=torch.__version__, transformers=transformers.__version__,
              package=md.version('flagperf-inference'), python=sys.version.split()[0])
print(device, flagprof.__file__)
if (device['count'] != 1 or device['phyid'] != int(sys.argv[2]) or device['backend'] != 'npu'
        or device['torch_fl_loaded'] or device['package'] != '0.3.0'):
    raise RuntimeError('unexpected environment or die')
Path('device.json').write_text(json.dumps(device, indent=2))
