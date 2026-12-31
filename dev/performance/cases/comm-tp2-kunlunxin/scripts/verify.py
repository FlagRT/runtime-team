"""F04. Verify native XPyTorch/BKCL and FlagCX TP2 rank, model and control evidence."""
import json
import os
from pathlib import Path
import statistics
import sys

from comparison import (SCRIPTS, archive, artifact, cli, device_report, finish, inspect_perf,
                        perf_comparison, prepare, read, redraw, require, runner, workflow)


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def output_checks(metrics):
    # Keep every verified forward digest, even when only one rank differs.
    outputs = {backend: [r["output_sha256"] for r in metrics[backend]["ranks"]]
               for backend in ("nccl", "flagcx")}
    checks = {}
    limits = []
    for backend, (first, second) in outputs.items():
        checks[f"{backend}_rank_outputs_and_traces"] = first == second
        if first != second:
            limits.append(f"{backend} 两个 rank 的输出摘要不一致。")
    checks["cross_backend_output_equal"] = outputs["nccl"] == outputs["flagcx"]
    if not checks["cross_backend_output_equal"]:
        limits.append("NCCL 接口与 FlagCX 在相同 rank 上的输出摘要不一致。")
    return checks, limits


def group_metrics(folder, backend):
    folder = Path(folder)
    doc = read(folder / "result.json")
    require(doc["schema"] == "flagprof-group-report/1" and doc["backend"] == backend
            and doc["execution_status"] == doc["status"] == "complete" and not doc["issues"],
            f"{backend}: incomplete group or incorrect backend")
    expected = 56 * 3  # two AllReduce per block, 28 layers, one warmup and two measured forwards
    counts = doc["rank_counts"]
    require([r["rank"] for r in counts] == [0, 1] and doc["model_call_count"] == expected,
            f"{backend}: unexpected ranks or model collective count")
    for c in counts:
        require(c["forwards"] == 3 and c["forward_phases"] == {"warmup": 1, "measure": 2, "unknown": 0}
                and c["model_call_phases"] == {"warmup": 56, "measure": 112, "unknown": 0}
                and c["model_count_matches"] and c["model_calls"] == c["allreduce"] == c["expected_allreduce"] == expected
                and c["logical_calls"] == c["model_calls"] + c["control_calls_count"]
                and c["control_calls_count"] > 0 and c["other_calls"] == 0,
                f"{backend}: incorrect model/control counts for rank {c['rank']}")
    control = rows(folder / "exports/communication-control-calls.jsonl")
    require(control == doc["control_calls"] and all(c["backend"] == "gloo" for c in control)
            and all(sum(c["rank"] == r["rank"] for c in control) == r["control_calls_count"] for r in counts)
            and {c["rank"] for c in control} == {0, 1}, f"{backend}: missing control calls")
    aligned = rows(folder / "exports/communication-aligned.jsonl")
    keys = {(r["group"], r["group_seq"]) for r in aligned}
    require(not ({(c["group"], c["group_seq"]) for c in control} & keys),
            "control calls mixed with model timing")
    require(aligned == doc["device_calls"] and len(keys) == len(aligned) <= expected,
            f"{backend}: missing or duplicate timing export")
    require(all(group == doc["group_id"] + "/model" and type(seq) is int and 0 <= seq < expected
                for group, seq in keys), f"{backend}: timing export outside model sequence")
    paired = [r for r in aligned if "cross_rank_min_observed_ns" in r]
    require(len(paired) == doc["paired_model_calls"] <= expected, f"{backend}: pairing count mismatch")
    for row in paired:
        low, high = sorted(row["rank_device_union_ns"])
        require(low > 0 and row["cross_rank_min_observed_ns"] == low
                and row["cross_rank_max_observed_ns"] == high
                and row["cross_rank_difference_ns"] == high - low, f"{backend}: invalid device timing")
    differences = [r["cross_rank_difference_ns"] for r in paired]
    return dict(backend=backend, status=doc["status"], device_link_status=doc["device_link_status"],
                model_call_count=doc["model_call_count"], paired_model_calls=len(paired),
                control_calls=len(control), rank_counts=counts, unlinked=doc["unlinked_logical_calls"],
                median_diff_us=round(statistics.median(differences) / 1e3, 3) if paired else None,
                device_timing_complete=doc["device_link_status"] == "linked" and len(paired) == expected)


def main(cards):
    metrics = prepare(cards, 2)
    metrics["bkcl_inference"] = os.environ.get("BKCL_INFERENCE")
    wf = workflow(SCRIPTS / "comm_tp2.yaml", "job")
    artifacts = ["job/compare-report", "redrawn-perf", "negative-perf", "empty-declaration.json",
                 artifact(wf, "declaration").relative_to("/case/out")]
    checks = {}
    limits = []
    for side, backend in (("ref", "nccl"), ("cmp", "flagcx")):
        folder = Path("job/runs") / side
        report = folder / "report"
        ranks = []
        for rank in (0, 1):
            target = runner("job", side, "bfloat16", 1, 2, rank=rank, backend=backend)
            inspected = inspect_perf(read(artifact(wf, "inspection", side, rank)))
            ranks.append(dict(**target, **inspected, **device_report(report / f"rank-{rank}")))
        require(len(read(report / "result.json")["runner_summary"]["sources"]) == 2,
                f"{backend}: missing rank runner attachment")
        original = group_metrics(report, backend)
        verified, mapping = archive(backend, folder / "store")
        restored = Path(f"restored-report-{backend}")
        cli("report", mapping["group"] / "group.json", "--out", restored)
        require(group_metrics(restored, backend) == original, f"{backend}: group report changed after restore")
        metrics[backend] = dict(**original, ranks=ranks, archive=verified, restored="group-parity",
                                offline_html=redraw(report, backend))
        checks[f"{backend}_model_and_control_calls"] = True
        checks[f"{backend}_device_timing"] = original["device_timing_complete"]
        if not original["device_timing_complete"]:
            limits.append(f"{backend} 共 {original['model_call_count']} 次模型通信，"
                          f"{original['paired_model_calls']} 次同时取得两端设备计时。")
        checks[f"{backend}_archive_and_redraw"] = True
        artifacts.extend([report, f"archive-{backend}", f"redrawn-{backend}"])
    outputs, output_limits = output_checks(metrics)
    checks.update(outputs)
    limits.extend(output_limits)
    metrics["cross_backend_output_equal"] = outputs["cross_backend_output_equal"]
    metrics["comparison"] = perf_comparison("job", {"comm_backend", "communication"})
    checks.update(declared_backend_comparison=True, undeclared_difference_rejected=True)
    finish(metrics, checks, artifacts, limits)


if __name__ == "__main__":
    main(sys.argv[2:])
