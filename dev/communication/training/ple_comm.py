"""Optional explicit DDP gradient exchange for the Census regression."""
import json
from types import SimpleNamespace

import torch.distributed as dist


def average(state, bucket):
    # Keep the order of operations used by the default DDP allreduce hook.
    data = bucket.buffer()
    data.div_(dist.get_world_size())
    state.bucket = bucket.index()
    state.last = bucket.is_last()
    dist.all_reduce(data)
    import torch
    result = torch.futures.Future()
    result.set_result(data)
    return result


class ObservedGradients:
    """Only record the explicit exchanges, not framework initialization."""
    def __init__(self, model, out, rank):
        from flagprof.probes.communication import CommunicationProbe
        self.rank, self.step = rank, 0
        context = SimpleNamespace(closed=False, diagnostic=None, current_scope=lambda: None,
                                  probe_state=dict, writer=self)
        manager = SimpleNamespace(context=context, state={"group_id": out.name, "probes": {}}, config={})
        self.probe = CommunicationProbe(manager, control=object())
        self.stream = (out / f"gradients-{rank}.jsonl").open("x", buffering=1)
        model.register_comm_hook(self, average)

    def emit(self, event):
        if self.step:
            event.update(rank=self.rank, step=self.step, bucket=self.bucket, last=self.last)
            self.stream.write(json.dumps(event, allow_nan=False) + "\n")

    def close(self):
        self.probe.uninstall()
        self.stream.close()
