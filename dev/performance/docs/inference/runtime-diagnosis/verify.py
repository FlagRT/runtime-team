"""Validate a closed node session using its public reports and workflow receipts."""
import argparse
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(root, device):
    node = read(root / "node-report/result.json")
    replay = [json.loads(s) for s in (root / "replay/findings.jsonl").read_text().splitlines()]
    online = node["findings"]
    def key(row):
        return row["id"], row["revision"]

    require(node["status"] == "stopped" and node["raw_counter_events"] > 0,
            "node did not close with resource observations")
    require(len({key(row) for row in online}) == len(online)
            and sorted(online, key=key) == sorted(replay, key=key),
            "online and replayed Finding revisions differ")
    result = {"device": device, "node_counter_events": node["raw_counter_events"],
              "replayed_revisions": len(replay), "node_interruptions": node["gaps"], "tasks": {}}
    for case in ("normal", "pause"):
        job = root / case
        summary = read(job / "summary.json")
        run_id = Path(next(a["path"] for a in summary["artifacts"] if a["type"] == "store")).name
        panel = read(root / (case + "-final") / "result.json")["diagnosis"]
        coverage, = [r for r in panel["progress_coverage"] if r["run_id"] == run_id]
        require(summary["status"] == "complete" and coverage.get("returncode") == 0
                and coverage["registered_execution"] > 0, case + ": execution coverage or exit receipt missing")
        require(any(d.get("status") == "available" and d.get("phyid") == device
                    and d.get("logical_device") == "npu:0" for d in panel["coverage"]["reference"]["devices"]),
                case + ": device identity mismatch")
        findings = panel["findings"]
        require(all(r.get("run_id") == run_id for r in findings), case + ": foreign Finding")
        expected = {tuple(e) for r in findings for e in r["evidence"]}
        require(not panel["missing_evidence"] and expected == {tuple(e["identity"]) for e in panel["evidence"]},
                case + ": original evidence missing")
        log = next(s["log"] for s in summary["steps"] if s["id"] == "record")
        events = {}
        for line in (job / "logs" / Path(log).name).read_text().splitlines():
            if line.startswith('{"probe_event":'):
                item = json.loads(line)
                events[item["probe_event"]] = item
        require(events["finished"]["requests"] > 0, case + ": no completed requests")
        result["tasks"][case] = facts = dict(run_id=run_id, requests=events["finished"]["requests"],
            execution_observations=coverage["registered_execution"], returncode=coverage["returncode"],
            finding_revisions=len(findings), evidence_ids=len(expected))
        if case == "normal":
            require(not findings, "normal: unexpected business Finding")
            continue
        stalls = [r for r in findings if r["rule"] == "hang.no_progress"]
        ids = {r["id"] for r in stalls}
        require(len(ids) == 1 and expected, "pause: expected one identifiable progress stall")
        opened = min(r["observed_at"] for r in stalls if r["state"] == "open")
        cleared = max(r["observed_at"] for r in stalls if r["state"] == "resolved")
        start, resume = events["pause_start"], events["resume"]
        require(start["raw_ns"] <= opened < cleared and resume["raw_ns"] <= cleared
                and start["requests"] == resume["requests"] < events["finished"]["requests"],
                "pause: timestamps or request progress inconsistent")
        facts.update(finding_id=next(iter(ids)), states=[r["state"] for r in sorted(stalls, key=key)],
                     observed_pause_s=round((resume["raw_ns"]-start["raw_ns"])/1e9, 3),
                     detection_after_pause_s=round((opened-start["raw_ns"])/1e9, 3),
                     clearance_after_resume_s=round((cleared-resume["raw_ns"])/1e9, 3))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--device", type=int, required=True, help="Ascend physical chip ID used for this run")
    args = parser.parse_args()
    print(json.dumps(verify(args.run, args.device), ensure_ascii=False, indent=2))
