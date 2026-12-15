"""Run the Torch-FL probe in a separate interpreter before importing torch_npu."""
import importlib.metadata as md
import json
import sys
from pathlib import Path

if sys.argv[1] == 'torch-fl':
    import torch_fl
    import torch
    import torch_npu
    data = dict(backend=torch._C._get_privateuse1_backend_name(),
                origin=torch_npu.__spec__.origin,
                profiler=hasattr(torch_npu, 'profiler'), init=hasattr(torch.npu, 'init'))
    print(data, flush=True)
    if data['backend'] != 'flagos':
        raise RuntimeError('Torch-FL did not activate')
    t = torch.empty(1, device='flagos:0')
    data['device'] = str(t.device)
    Path('torch-fl.json').write_text(json.dumps(data))
    if data['origin'] == 'torch_fl_shim' and not data['profiler']:
        try:
            torch_npu.profiler.profile
        except AttributeError as exc:
            print(exc)
            sys.exit(42)
    sys.exit('Torch-FL interface changed. Requalify the three-component path.')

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
        or device['torch_fl_loaded'] or device['package'] != '0.3.0' or not torch_npu.profiler.profile):
    raise RuntimeError('unexpected environment or die')
Path('device.json').write_text(json.dumps(device))
