"""Align FL pooling with vLLM's async result type (tele4 or a PPU overlay)."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("worker", type=Path, nargs="?",
                    default=Path("/workspace/vllm-plugin-FL/vllm_fl/worker/worker.py"))
worker = parser.parse_args().worker
original = worker.read_text()
old = "            if isinstance(output, (ModelRunnerOutput, NoneType)):"
new = (
    "            from vllm.v1.outputs import AsyncModelRunnerOutput\n"
    "            if isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, NoneType)):"
)
if new not in original:
    if original.count(old) != 1:
        raise RuntimeError(f"Unexpected FL pooling worker version: {worker}")
    worker.write_text(original.replace(old, new))
