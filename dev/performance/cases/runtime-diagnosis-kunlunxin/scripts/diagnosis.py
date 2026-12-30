"""Execute, replay and restore the two F03 workloads in a single P800 watch session."""
import json
from pathlib import Path
import sys

from monitor_checks import Watch, html, read, require


def check_pause(events, findings):
    require(len(findings) == 2 and {r["rule"] for r in findings} == {"hang.no_progress"}
            and len({r["id"] for r in findings}) == 1, "expected one stall with two revisions")
    ordered = sorted(findings, key=lambda row: row["revision"])
    states = [r["state"] for r in ordered]
    require(states == ["open", "resolved"], f"unexpected stall progression: {states}")
    start, resume, end = (events[k] for k in ("pause_start", "resume", "finished"))
    opened, cleared = [row["observed_at"] for row in ordered]
    require(start["raw_ns"] <= opened < resume["raw_ns"] <= cleared and
            resume["raw_ns"] - start["raw_ns"] >= 9_000_000_000 and
            start["requests"] == resume["requests"] < end["requests"],
            "pause timestamps or request progress inconsistent")
    return dict(finding_id=ordered[0]["id"], states=states,
                observed_pause_s=round((resume["raw_ns"] - start["raw_ns"]) / 1e9, 3),
                detection_after_pause_s=round((opened - start["raw_ns"]) / 1e9, 3),
                clearance_after_resume_s=round((cleared - resume["raw_ns"]) / 1e9, 3))


def check_task(watch, case, store):
    job = watch.root / case
    report = watch.report(store, case + "-report")
    panel = report["diagnosis"]
    coverage, = [row for row in panel["progress_coverage"] if row["run_id"] == store.name]
    require(coverage.get("returncode") == 0 and coverage["registered_execution"] > 0,
            f"{case}: missing exit receipt or measured heartbeats")
    mapping = watch.check_mapping(panel["coverage"])
    findings = panel["findings"]
    require(all(row["run_id"] == store.name for row in findings), "unrelated Finding")
    expected = {tuple(ref) for row in findings for ref in row["evidence"]}
    require(not panel["missing_evidence"] and expected == {tuple(e["identity"]) for e in panel["evidence"]},
            "missing original evidence")
    log = next(s["log"] for s in read(job / "summary.json")["steps"] if s["id"] == "record")
    events = {}
    for line in (job / "logs" / Path(log).name).read_text(encoding="utf-8").splitlines():
        if line.startswith('{"probe_event":'):
            item = json.loads(line)
            events[item["probe_event"]] = item
    require(events["finished"]["requests"] > 0, "no completed request")
    facts = dict(run_id=store.name, mapping=mapping, requests=events["finished"]["requests"],
                 execution_observations=coverage["registered_execution"], returncode=coverage["returncode"],
                 finding_revisions=len(findings), evidence_ids=len(expected), events=events)
    if case == "normal":
        require(not findings, "unexpected normal-task alert")
    else:
        facts.update(check_pause(events, findings))
        require(len(expected) == 4, "expected four original evidence records")
    counts = html(watch.root / (case + "-report"), "report.html")
    require(counts.get("diagnosis.coverage", 0) and counts.get("diagnosis", 0) == len(findings),
            "HTML diagnosis count mismatch")
    return facts, findings


def run(uuid):
    from flagprof.store import StoreView

    root = Path("/case/out")
    scripts = Path(__file__).resolve().parent
    watch = Watch(root, uuid)
    watch.check("container-telemetry-check.json")
    stores = {}

    def exits_arrived():
        for store in stores.values():
            with StoreView(store) as view:
                if not any(row.get("returncode") is not None for row in view.iter_diagnostic_coverage()):
                    return False
        return True

    with watch.running(scripts / "watch.json"):
        for case in ("normal", "pause"):
            target = [sys.executable, "-B", str(scripts / "workload.py"), case]
            args = ["run", str(scripts / "task.yaml"), "--set", "target.command=" + json.dumps(target)]
            watch.command(case + "-check.log", *args, "--check")
            watch.command(case + ".log", *args, "--out", str(root / case), "--progress", "plain")
            job = read(root / case / "summary.json")
            require(job["status"] == "complete" and job["exit_code"] == 0, f"job failed: {case}")
            stores[case] = Path(next(a["path"] for a in job["artifacts"] if a["type"] == "store"))
        watch.wait(exits_arrived, "waiting for both subprocess.wait receipts", seconds=45)

    node, _ = watch.node()
    normal, _ = check_task(watch, "normal", stores["normal"])
    pause, findings = check_task(watch, "pause", stores["pause"])
    watch.command("replay.log", "watch", "replay", "node", "--out", "replay")
    replay = [json.loads(s) for s in (root / "replay/findings.jsonl").read_text().splitlines() if s.strip()]

    def ordered(rows):
        return sorted(rows, key=lambda r: (r["id"], r["revision"]))

    require(ordered(node["findings"]) == ordered(replay) == ordered(findings),
            "online and replayed Finding revisions differ")
    counts = html(root / "node-report", "index.html")
    require(counts.get("diagnosis.coverage", 0) >= 2 and counts.get("diagnosis") == len(findings),
            "node HTML coverage mismatch")
    restored, archive, offline = watch.roundtrip(stores["pause"], "pause-report")
    diag = restored["diagnosis"]
    require(not diag["missing_evidence"] and len(diag["evidence"]) == pause["evidence_ids"] and
            ordered(diag["findings"]) == ordered(findings), "restored monitor evidence mismatch")
    result = dict(node=watch.metrics, normal=normal, pause=pause, replayed_revisions=len(replay),
                  archive=archive, restored_evidence=len(diag["evidence"]), offline_html=offline)
    (root / "verified.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    run(sys.argv[1])
