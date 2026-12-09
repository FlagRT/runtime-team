"""Adapt the tele4 pooling worker to the async output type of its bundled vLLM."""
from pathlib import Path

worker = Path("/workspace/vllm-plugin-FL/vllm_fl/worker/worker.py")
original = worker.read_text()
old = "            if isinstance(output, (ModelRunnerOutput, NoneType)):"
new = (
    "            from vllm.v1.outputs import AsyncModelRunnerOutput\n"
    "            if isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, NoneType)):"
)
if new not in original:
    if original.count(old) != 1:
        raise RuntimeError("Unexpected tele4 pooling worker version")
    worker.write_text(original.replace(old, new))
