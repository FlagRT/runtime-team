"""Validate closed watch session, device telemetry, stall diagnosis, replay, archive and HTML."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stage(name):
    Path("/tmp/diag/stage").write_text(name)


def cli(*args):
    return subprocess.check_output([sys.executable, "-B", "-m", "flagprof", *args])


def offline_html(folder, filename, *, min_coverage_rows=1, expected_findings=0):
    text = (folder / filename).read_text(encoding="utf-8")
    require('id="report-config"' in text and "</html>" in text, f"missing HTML {folder / filename}")
    config = json.loads(re.search(r'<script id="report-config" type="application/json">(.*?)</script>',
                                  text, re.S)[1])
    require(config["meta"]["schema"] == "flagprof-result-view/1", "HTML schema")
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', text):
        require(src.startswith("data:") or (not src.startswith("/") and ".." not in src
                and (folder / src).is_file()), "missing offline asset " + src)
    rows = {}
    pattern = r'<script class="report-records" data-section="([^"]+)" type="application/json">(.*?)</script>'
    for section, body in re.findall(pattern, text, re.S):
        batch = json.loads(body)

        def unpack(item):
            if not isinstance(item, list):
                return item
            vals = [unpack(v) for v in item[1:]]
            return vals if item[0] is None else dict(zip(batch["keys"][item[0]], vals))

        rows.setdefault(section, []).extend(unpack(r) for r in batch["rows"])
    require(len(rows.get("diagnosis.coverage", ())) >= min_coverage_rows,
            f"HTML {filename} missing diagnosis.coverage rows")
    if expected_findings > 0:
        require(len(rows.get("diagnosis", ())) == expected_findings,
                f"HTML {filename} diagnosis row count mismatch")


def verify(root, device, tele, stores):
    stage("T06")
    node = read(root / "node-report/result.json")
    session = read(root / "node/session.json")
    replay = [json.loads(s) for s in (root / "replay/findings.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
    online = node["findings"]

    def key(row):
        return row["id"], row["revision"]

    require(node["status"] == "stopped" and node["raw_counter_events"] > 0,
            "node did not close with resource observations")
    chip_entity = f"chip:{device}"
    chip_series = {
        s["metric"]: dict(valid=s["valid"], missing=s["missing"], minimum=s["minimum"],
                          maximum=s["maximum"], unit=s["unit"])
        for s in node["series"] if s["entity"] == chip_entity
    }
    require(chip_series and sum(v["valid"] for v in chip_series.values()) > 0
            and chip_series.get("memory.used", {}).get("valid", 0) > 0
            and chip_series.get("memory.total", {}).get("valid", 0) > 0,
            f"device telemetry missing valid observations for {chip_entity}: {chip_series}")

    tasks = {}
    pause_findings = None
    for case in ("normal", "pause"):
        job = root / case
        summary = read(job / "summary.json")
        run_id = stores[case].name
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
        for line in (job / "logs" / Path(log).name).read_text(encoding="utf-8").splitlines():
            if line.startswith('{"probe_event":'):
                item = json.loads(line)
                events[item["probe_event"]] = item
        require(events["finished"]["requests"] > 0, case + ": no completed requests")
        tasks[case] = facts = dict(
            run_id=run_id,
            requests=events["finished"]["requests"],
            execution_observations=coverage["registered_execution"],
            returncode=coverage["returncode"],
            finding_revisions=len(findings),
            evidence_ids=len(expected),
        )
        if case == "normal":
            require(not findings, "normal: unexpected business Finding")
            continue
        pause_findings = findings
        stalls = [r for r in findings if r["rule"] == "hang.no_progress"]
        ids = {r["id"] for r in stalls}
        require(len(ids) == 1 and expected, "pause: expected one identifiable progress stall")
        ordered = sorted(stalls, key=key)
        states = [r["state"] for r in ordered]
        require(states[0] == "open" and states[-1] == "resolved", f"pause: unexpected states {states}")
        opened = min(r["observed_at"] for r in stalls if r["state"] == "open")
        cleared = max(r["observed_at"] for r in stalls if r["state"] == "resolved")
        start, resume = events["pause_start"], events["resume"]
        require(start["raw_ns"] <= opened < cleared and resume["raw_ns"] <= cleared
                and start["requests"] == resume["requests"] < events["finished"]["requests"],
                "pause: timestamps or request progress inconsistent")
        facts.update(
            finding_id=next(iter(ids)),
            states=states,
            observed_pause_s=round((resume["raw_ns"] - start["raw_ns"]) / 1e9, 3),
            detection_after_pause_s=round((opened - start["raw_ns"]) / 1e9, 3),
            clearance_after_resume_s=round((cleared - resume["raw_ns"]) / 1e9, 3),
        )

    stage("T07")
    require(len({key(row) for row in online}) == len(online)
            and sorted(online, key=key) == sorted(replay, key=key)
            and len(replay) == len(pause_findings),
            "online and replayed Finding revisions differ")

    stage("T08")
    archive_dir = Path("/tmp/diag/archive-pause")
    restored_dir = Path("/tmp/diag/restored-pause")
    cli("delivery", "publish", str(stores["pause"]), "--out", str(archive_dir))
    archive = json.loads(cli("delivery", "verify", str(archive_dir)))
    require(archive["status"] == "verified", "pause delivery verify")
    restored = json.loads(cli("delivery", "restore", str(archive_dir), "--out", str(restored_dir)))
    mapping = restored["mapping"]
    restored_run = mapping.get("run") or str(Path(mapping["monitor-reference"]).parent)
    cli("report", restored_run, "--out", "/tmp/diag/restored-pause-report")
    restored_diag = read("/tmp/diag/restored-pause-report/result.json")["diagnosis"]
    require(not restored_diag["missing_evidence"]
            and sorted(restored_diag["findings"], key=key) == sorted(pause_findings, key=key),
            "restored monitor-closure findings mismatch")
    Path("/tmp/diag/restored-pause-diag.json").write_text(
        json.dumps(restored_diag, ensure_ascii=False, indent=2), encoding="utf-8")

    offline_html(root / "node-report", "index.html", min_coverage_rows=2, expected_findings=len(online))
    offline_html(root / "normal-final", "report.html", min_coverage_rows=1, expected_findings=0)
    offline_html(root / "pause-final", "report.html", min_coverage_rows=1, expected_findings=len(pause_findings))
    cli("report", "render", "--source", str(root / "pause-final"), "--out", "/tmp/diag/pause-redrawn")
    offline_html(Path("/tmp/diag/pause-redrawn"), "report.html", min_coverage_rows=1,
                 expected_findings=len(pause_findings))

    return dict(
        device=read("/tmp/diag/device.json"),
        phyid=device,
        telemetry=dict(
            check_source=tele["source"],
            session_source=session["inventory"]["source"],
            initial_source_failure=session["inventory"].get("initial_source_failure"),
            effective_interval_ms=session["inventory"].get("effective_interval_ms"),
            chip_series=chip_series,
            capability_missing=node["capability_missing"],
        ),
        config_sha256=dict(
            task_yaml=hashlib.sha256(Path("/tmp/diag/task.yaml").read_bytes()).hexdigest(),
            watch_json=hashlib.sha256(Path("/tmp/diag/watch.json").read_bytes()).hexdigest(),
            workload_py=hashlib.sha256(Path("/tmp/diag/workload.py").read_bytes()).hexdigest(),
        ),
        node_session_id=node["session_id"],
        node_counter_events=node["raw_counter_events"],
        node_interruptions=node["gaps"],
        replayed_revisions=len(replay),
        tasks=tasks,
        archive=archive,
        restored="verified+monitor-closure-parity",
        offline="node+normal+pause+redrawn",
    )
