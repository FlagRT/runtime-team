"""Audit explicit two-rank FlagPerf v0.3.1 calls and FlagScale receipts."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_receipts(root, exit_code, *, trial=False):
    require(exit_code == 0, "nonzero launcher exit")
    records = [json.loads((root / f"comm-rank-{rank}.json").read_text()) for rank in (0, 1)]
    for rank, record in enumerate(records):
        require(record.pop("rank") == rank and record["world_size"] == 2, "wrong rank")
    first, second = records
    require(first == second and first["steps"] > 0, "replicas disagree or no optimizer step")
    for key in ("initial_sha256", "final_sha256"):
        require(len(bytes.fromhex(first[key])) == 32, "bad weight digest")
    require(first["initial_sha256"] != first["final_sha256"], "unchanged weights")
    metrics = json.loads((root / "metrics.json").read_text())
    reports = [metrics]
    if trial:
        # The bounded trial writes digests, not reloadable model checkpoints.
        require(first["task"] == "vl_embedding" and first["backend"] == "hccl"
                and first["steps"] == metrics["epochs"] == 3, "incomplete VL trial")
    else:
        reports.append(json.loads((root / "training_complete.json").read_text()))
    for report in reports:
        require(report["world_size"] == 2 and report["task"] == first["task"], "wrong task")
    keys = ("train_loss", "validation_loss", "test_loss")
    require(all(math.isfinite(metrics[k]) for k in keys), "invalid loss")
    return dict(**first, launcher_exit=exit_code, equal_replicas=True,
                epochs=metrics["epochs"], **{key: metrics[key] for key in keys})


def verify_events(streams, backend):
    require(len(streams) == 2 and len(streams[0]) == len(streams[1]) > 0, "missing calls")
    counts, times = Counter(), [0, 0]
    group = streams[0][0]["group"]
    require(group.endswith("/model"), "wrong group")
    sync_bytes = 0
    for seq, pair in enumerate(zip(*streams)):
        signatures = []
        for rank, event in enumerate(pair):
            c = event["ext"]["communication"]
            require(event["rank"] == rank and event["group_seq"] == seq and
                    event["group"] == group and event["lib"] == backend and
                    event["t"] == "comm" and event["phase"] == "enqueue" and
                    c["role"] == "model" and c["error"] is None, "bad identity or call error")
            require(type(event["dur"]) is int and event["dur"] > 0 and
                    event["dur"] == c["host_duration_ns"], "invalid host duration")
            size = event["bytes"]
            require(size == c["logical_input_bytes"] and size >= 0, "bad input size")
            if event["op"] != "barrier":
                require(size > 0 and event["dev"] == f"npu:{rank}", "wrong device or empty payload")
            signatures.append((event["op"], c["api"], size, event.get("dtype"),
                               event.get("count"), c["logical_output_bytes"], event["stage"]))
            times[rank] += event["dur"]
        require(signatures[0] == signatures[1], "collective mismatch")
        counts[event["op"]] += 1
        if event["stage"] == "sync":
            require(event["op"] == "allreduce", "unexpected sync operation")
            if event["dtype"] != "torch.int32":
                sync_bytes += size
    require(sync_bytes and counts["allgather"] >= 2, "missing sync or digest checks")
    return dict(paired_calls=sum(counts.values()), calls_by_op=dict(counts),
                rank_events=2 * sum(counts.values()), host_duration_ns_per_rank=times,
                gradient_input_bytes_per_rank=sync_bytes, errors=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("exit_file", type=Path)
    args = parser.parse_args()
    receipt = verify_receipts(args.root / "checkpoint", int(args.exit_file.read_text()), trial=True)
    streams = [[json.loads(s) for s in (args.root / f"events-{r}.jsonl").read_text().splitlines()]
               for r in (0, 1)]
    receipt["communication"] = verify_events(streams, receipt["backend"])
    # Pinned trainer gathers final digests then synchronizes before group teardown.
    stream = streams[0]
    require(stream[0]["op"] == "broadcast" and
            [e["op"] for e in stream[-2:]] == ["allgather", "barrier"] and
            stream[-2]["bytes"] == 65 * 4, "incomplete trial trace")
    windows = []
    for event in stream:
        if event["stage"] != "sync":
            continue
        if event["dtype"] == "torch.int32":
            windows.append([])
        else:
            require(windows and event["dtype"] == "torch.bfloat16" and
                    event["bytes"] <= 32 << 20, "unexpected gradient chunk")
            windows[-1].append(event["bytes"])
    require(len(windows) == receipt["steps"] and
            all(sum(w) == 2 * receipt["trainable_parameters"] for w in windows),
            "incomplete BF16 gradient coverage")
    receipt["communication"]["gradient_calls_by_step"] = [len(w) for w in windows]
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
