"""Check a FlagCX first_collective journal pair and its real launcher.exit sidecar.

The durations are host API times, not device latencies. Bytes denote local
input per rank, not wire traffic. Each rank has its own row per collective.
"""
import argparse
import json
from pathlib import Path


def summarize(root):
    code = int((root / "launcher.exit").read_text().strip())
    backend = None
    events = []
    for rank in range(2):
        lines = (root / f"rank-{rank}.jsonl").read_text().splitlines()
        rows = [json.loads(line) for line in lines]
        if not rows or rows[0].get("event") != "start" or rows[0].get("rank") != rank:
            raise ValueError("missing rank identity")
        if rank == 0:
            backend = rows[0]["backend"]
        if backend not in ("nccl", "flagcx", "gloo") or backend != rows[0]["backend"]:
            raise ValueError("invalid or inconsistent backend")
        device = "cpu" if backend == "gloo" else f"cuda:{rank}"
        if rows[0].get("device") != device:
            raise ValueError("unexpected device binding")
        prefix = ["start", "opening"] if backend == "gloo" else ["start", "bound", "opening"]
        schedule = prefix + ["enter", "checked"] * 20 + ["closing", "closed"]
        if [r["event"] for r in rows] != schedule:
            raise ValueError(f"rank {rank}: incomplete, failed or out-of-order journal")
        for seq in range(20):
            idx = len(prefix) + 2 * seq
            enter, checked = rows[idx:idx+2]
            op = ("all_reduce", "all_gather")[seq % 2]
            count = (8, 2048)[seq // 10]
            expected = dict(rank=rank, op=op, count=count, repeat=(seq // 2) % 5,
                            group="world", group_seq=seq, bytes=count * 4)
            for step in (enter, checked):
                if any(step.get(k) != v for k, v in expected.items()):
                    raise ValueError(f"rank {rank}: inconsistent operation at {seq}")
            elapsed = checked.get("host_duration_ns")
            if type(elapsed) is not int or elapsed <= 0 or checked.get("error", True) is not None:
                raise ValueError(f"rank {rank}: missing duration or unsuccessful call")
            events.append(dict(t="comm", role="control", host_duration_ns=elapsed,
                               error=None, **expected))
    return dict(backend=backend, ranks=2, paired_operations=20, checked_rank_events=len(events),
                launcher_exit=code, passed=code == 0, events=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    result = summarize(parser.parse_args().root)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
