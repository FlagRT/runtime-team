"""F03 host entry. All actions use the controller's temporary native container."""
import json


def run(ctx):
    ctx.exec([ctx.python, "-B", "diagnosis.py", ctx.uuids[0]], log="diagnosis.log", timeout=600)
    metrics = json.loads((ctx.work / "verified.json").read_bytes())
    return dict(checks={"device_telemetry": True, "agent_and_exit_receipts": True,
                        "normal_and_pause": True, "watch_replay": True, "archive_and_html": True},
                metrics=metrics,
                artifacts=["verified.json", "container-telemetry-check.json", "watch-status.json",
                           "node-report", "normal-report", "pause-report", "replay", "archive",
                           "verify.json", "redrawn"])
