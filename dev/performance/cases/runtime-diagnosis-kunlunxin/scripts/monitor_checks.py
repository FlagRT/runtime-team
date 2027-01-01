"""Shared P800 watch lifecycle and evidence checks for F03 and F05."""
import json
import os
from contextlib import contextmanager
from pathlib import Path
import re
import signal
import subprocess
import sys
import time


def read(path):
    return json.loads(Path(path).read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(uuid):
    return re.sub(r"^(gpu|p800)-", "", uuid.strip().lower())


def entity_for(report, uuid):
    require(report.get("ok") and report["source"] == "kunlunxin-nvml-compat",
            f"P800 device telemetry unavailable: {report}")
    matches = [e["entity"] for e in report["entities"] if e["entity"].startswith("chip:")
               and canonical(e["entity"][5:]) == canonical(uuid)]
    require(len(matches) == 1 and canonical(uuid), f"missing or ambiguous chip {uuid}: {matches}")
    metrics = {row["name"] for row in report["metrics"]}
    require({"memory.total", "memory.used"} <= metrics, "P800 memory metrics missing")
    return matches[0]


def html(folder, filename):
    text = (folder / filename).read_text(encoding="utf-8")
    match = re.search(r'<script id="report-config" type="application/json">(.*?)</script>', text, re.S)
    require("</html>" in text and match and
            json.loads(match[1])["meta"]["schema"] == "flagprof-result-view/1",
            f"incomplete HTML {folder / filename}")
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', text):
        require(src.startswith("data:") or (not src.startswith("/") and ".." not in src
                and (folder / src).is_file()), f"missing offline asset {src}")
    pattern = r'<script class="report-records" data-section="([^"]+)" type="application/json">(.*?)</script>'
    counts = {}
    for section, batch in re.findall(pattern, text, re.S):
        counts[section] = counts.get(section, 0) + len(json.loads(batch)["rows"])
    require(counts, f"no offline records in {folder / filename}")
    return counts


class Watch:
    def __init__(self, root, uuid, *, source=None, library=None):
        self.root = Path(root).resolve()
        self.uuid = uuid
        self.env = dict(os.environ)
        self.cli = [sys.executable, "-B"]
        if source:
            self.cli.append("-S")
            self.env["PYTHONPATH"] = str(source)
        if library:
            self.env["FLAGPROF_TELEMETRY_LIBRARY"] = str(library)
        self.cli += ["-m", "flagprof"]

    def command(self, log, *argv, timeout=180):
        with (self.root / log).open("wb") as out, (self.root / "monitor.stderr").open("ab") as err:
            subprocess.run([*self.cli, *argv], cwd=self.root, env=self.env, stdout=out, stderr=err,
                           check=True, timeout=timeout)

    def check(self, name):
        self.command(name, "telemetry", "check", "--vendor", "kunlunxin", "--devices", "all", "--json")
        self.preflight = read(self.root / name)
        self.entity = entity_for(self.preflight, self.uuid)

    def wait(self, predicate, description, seconds=60):
        deadline = time.monotonic() + seconds
        while self.proc.poll() is None and time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.5)
        raise RuntimeError(f"{description} failed, watch rc={self.proc.poll()}, see watch.log")

    @contextmanager
    def running(self, config):
        session = self.root / "node/session.json"
        args = [*self.cli, "watch", "start", "--root", "node", "--vendor", "kunlunxin",
                "--devices", self.entity[5:], "--config", str(config)]
        with (self.root / "watch.log").open("wb") as log:
            self.proc = subprocess.Popen(args, env=self.env, cwd=self.root, stdout=log,
                                         stderr=subprocess.STDOUT, start_new_session=True)
            try:
                self.wait(lambda: session.is_file() and read(session)["status"] == "running",
                          "waiting for P800 watch")
                self.command("watch-status.json", "watch", "status", "--root", "node")
                require(read(self.root / "watch-status.json")["status"] == "running", "watch not running")
                inv = read(session)["inventory"]
                require(inv["source"] == self.preflight["source"] and
                        [e["entity"] for e in inv["entities"]] == [self.entity],
                        f"watch source or physical device changed: {inv.get('entities')}")
                yield
            finally:
                if self.proc.poll() is None:
                    self.proc.terminate()
                try:
                    self.proc.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                    self.proc.wait()
                    raise
        state = read(session)
        require(self.proc.returncode == 0 and state["status"] == "stopped" and not state["gaps"],
                "watch failed to close cleanly or telemetry was interrupted")

    def report(self, source, dest):
        self.command(dest + ".log", "report", str(source), "--out", dest, "--progress", "plain")
        return read(self.root / dest / "result.json")

    def node(self):
        report = self.report("node", "node-report")
        require(report["status"] == "stopped" and report["raw_counter_events"] > 0 and not report["gaps"],
                "node did not close with uninterrupted resource observations")
        self.session = read(self.root / "node/session.json")
        require(report["session_id"] == self.session["id"], "node session mismatch")
        inv = self.session["inventory"]
        series = {}
        for s in report["series"]:
            series.setdefault(s["entity"], {})[s["metric"]] = {
                key: s[key] for key in ("valid", "missing", "minimum", "maximum", "unit")}
        chip = series[self.entity]
        for key in ("memory.used", "memory.total"):
            require(chip[key]["valid"] > 0 and chip[key]["unit"] == "B", f"invalid {key}")
        require(0 <= chip["memory.used"]["maximum"] <= chip["memory.total"]["maximum"] > 0,
                "invalid chip capacity")
        self.metrics = dict(session_id=report["session_id"], source=inv["source"], entity=self.entity,
                            library=inv["library"], driver=inv["driver_version"],
                            interval_ms=inv["effective_interval_ms"], raw_counter_events=report["raw_counter_events"],
                            gaps=report["gaps"], capability_missing=report.get("capability_missing"), chip=chip)
        return report, series

    def check_mapping(self, coverage):
        ref = coverage["reference"]
        devices = ref["devices"]
        require(ref.get("session_id") == self.session["id"] and len(devices) == 1
                and devices[0].get("logical_device") == "cuda:0" and devices[0].get("status") == "available"
                and devices[0].get("entity") == self.entity, f"unverified device mapping: {devices}")
        return devices[0]

    def roundtrip(self, store, report):
        require((store / "monitor-ref.json").is_file(), "missing monitor reference")
        self.command("publish.json", "delivery", "publish", str(store), "--out", "archive")
        self.command("verify.json", "delivery", "verify", "archive")
        verified = read(self.root / "verify.json")
        require(verified["status"] == "verified" and verified["files"] > 0, "archive verify failed")
        self.command("restore.json", "delivery", "restore", "archive", "--out", "restored")
        mapping = read(self.root / "restore.json")["mapping"]
        restored = mapping.get("run") or str(Path(mapping["monitor-reference"]).parent)
        restored_report = self.report(restored, "restored-report")
        self.command("render.log", "report", "render", "--source", report, "--out", "redrawn")
        original = html(self.root / report, "report.html")
        require(original == html(self.root / "redrawn", "report.html"), "redrawn HTML record counts changed")
        return restored_report, verified, original
