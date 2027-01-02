"""Compare native DDP with explicitly observed allreduce on the same PLE split."""
import argparse
import hashlib
import json
from pathlib import Path

from paired_training import read_records, require


def verify_gradients(streams, platform, elements, steps):
    require(len(streams) == 2 and len(streams[0]) == len(streams[1]) > 0, "missing rank or exchange")
    group = streams[0][0]["group"]
    require(group.endswith("/model") and elements > 0 and steps > 0, "wrong model group or size")
    device, backend = {"cpu": ("cpu", "gloo"), "kunlun": ("cuda", "nccl"),
                       "ascend": ("npu", "hccl"), "ppu": ("cuda", "nccl")}[platform]
    step, bucket, size = 1, 0, 0
    for seq, pair in enumerate(zip(*streams)):
        for rank, e in enumerate(pair):
            detail = e["ext"]["communication"]
            require(e["rank"] == rank and e["group_seq"] == seq and e["group"] == group and
                    e["step"] == step and e["bucket"] == bucket and step <= steps, "wrong sequence")
            require(e["lib"] == backend and e["dev"] == ("cpu" if device == "cpu" else f"{device}:{rank}")
                    and e["phase"] == "enqueue" and e["t"] == "comm" and e["op"] == "allreduce"
                    and detail["role"] == "model" and detail["api"] == "torch.distributed.all_reduce"
                    and detail["error"] is None, "bad gradient exchange")
            require(e["dtype"] == "torch.float32" and e["count"] > 0 and
                    e["count"] * 4 == e["bytes"] == detail["logical_input_bytes"] ==
                    detail["logical_output_bytes"], "bad gradient payload")
            require(e["dur"] == detail["host_duration_ns"] > 0, "bad host duration")
        a, b = pair
        require(a["bytes"] == b["bytes"] and type(a["last"]) is bool and a["last"] is b["last"],
                "different buckets")
        size += a["count"]
        bucket += 1
        if a["last"]:
            require(size == elements, "incomplete step")
            step, bucket, size = step + 1, 0, 0
    require(step == steps + 1 and bucket == 0, "unfinished trace")
    return dict(paired_allreduces=len(streams[0]), events=len(streams[0]) * 2,
                verified_steps=steps, gradient_input_bytes_per_rank=elements * 4 * steps,
                trace_sha256=[hashlib.sha256("".join(json.dumps(e, sort_keys=True) + "\n"
                                                       for e in stream).encode()).hexdigest()
                              for stream in streams])


def compare(baseline, observed, exits):
    require(exits == [0, 0], "failed launch")
    records = []
    for root in (baseline, observed):
        pair = [json.loads((root / f"rank-{r}.json").read_text()) for r in range(2)]
        for rank, d in enumerate(pair):
            require(d.pop("rank") == rank and d.pop("rank_examples") == (299286, 299283)[rank],
                    "wrong rank or sample count")
        require(pair[0] == pair[1], "replicas differ")
        records.append(pair[0])
    ref, traced = records
    elements = traced.pop("gradient_elements")
    require(elements == 56720 and ref["initial_digest"] != ref["final_digest"], "unexpected model")
    require(ref["global_train_rows"] == 199523 and ref["test_rows"] == ref["validation_rows"] == 49881
            and ref["steps"] == 1170 and ref["epochs"] == 3, "incomplete Census training")
    require(ref["platform"] == traced["platform"] and ref["initial_digest"] == traced["initial_digest"],
            "different starting point")
    comm = verify_gradients(read_records(observed, "gradients"), traced["platform"], elements, traced["steps"])
    require(ref == traced, "observed DDP differs from baseline")
    return dict(**ref, launcher_exits=exits, equal_replicas=True, matches_native_ddp=True,
                flagperf="0.3.1", gradient_elements=elements, communication=comm)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("observed", type=Path)
    p.add_argument("exit_files", type=Path, nargs=2)
    args = p.parse_args()
    print(json.dumps(compare(args.baseline, args.observed,
                             [int(f.read_text()) for f in args.exit_files]), indent=2))
