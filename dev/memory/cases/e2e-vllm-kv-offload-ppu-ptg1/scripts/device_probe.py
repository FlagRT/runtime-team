from pathlib import Path

import torch

nodes = sorted(str(path) for path in Path("/dev").glob("alixpu_ppu[0-9]*"))
print("PPU nodes:", nodes, "torch:", torch.__version__)
assert len(nodes) == 1, nodes
assert torch.cuda.device_count() == 1, torch.cuda.device_count()
tensor = torch.ones(16, dtype=torch.float32, device="cuda:0")
torch.cuda.synchronize(0)
assert tensor.cpu().tolist() == [1.0] * 16
print("PYTORCH_PPU_PROBE_PASS")
