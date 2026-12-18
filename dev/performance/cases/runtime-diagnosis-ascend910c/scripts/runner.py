"""Run monitored normal and paused Ascend workloads inside the locked container, then verify."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import time

from verify import read, require, stage, verify


def cancel_command(proc):
    for sig, seconds in ((signal.SIGINT, 8), (signal.SIGTERM, 3), (signal.SIGKILL, 1)):
        try:
            os.killpg(proc.pid, sig)
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                proc.poll()
                os.killpg(proc.pid, 0)
                time.sleep(0.1)
        except ProcessLookupError:
            break
    proc.wait(timeout=1)


def wait_until(ready, watch, seconds, message):
    began = time.monotonic()
    deadline = began + seconds
    print(f"{message} ...", flush=True)
    while watch.poll() is None and time.monotonic() < deadline:
        if ready():
            print(f"{message}: done in {time.monotonic()-began:.3f} s", flush=True)
            return
        time.sleep(0.5)
    raise RuntimeError(f"{message} failed after {time.monotonic()-began:.3f} s "
                       f"(watch returncode={watch.poll()}); see watch.log and node/session.json")


def run_case(out, device):
    from flagprof.store import StoreView

    stage("T04")
    tele = read(Path("/tmp/diag/telemetry-check.json"))
    require(tele.get("ok") is True and tele.get("source") in ("dsmi", "npu-smi", "dcmi")
            and any(e.get("entity") == f"chip:{device}" for e in tele.get("entities", ()))
            and len(tele.get("metrics", ())) > 0,
            f"device telemetry preflight failed: {tele}")

    out.mkdir(parents=True, exist_ok=False)
    logs = out / "logs"
    logs.mkdir()
    for name in ("workload.py", "task.yaml", "watch.json"):
        shutil.copyfile(Path(__file__).with_name(name), out / name)
    cli = [sys.executable, "-B", "-m", "flagprof"]
    # Inside the single-die container, logical device 0 maps to physical die `device`.
    env = dict(os.environ, ASCEND_RT_VISIBLE_DEVICES="0")
    timings = out / "commands.jsonl"
    started = time.monotonic()

    def receipt(step, argv, begin, code):
        row = dict(step=step, command=shlex.join(argv), seconds=round(time.monotonic() - begin, 3),
                   exit_code=code, physical_device=device)
        with timings.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{step}: {row['seconds']} s, exit {code}", flush=True)

    def command(step, *args):
        argv = cli + list(args)
        if args[0] in ("run", "report") and args[1] != "render":
            argv += ["--progress", "plain"]
        begin = time.monotonic()
        print(f"{step}: {shlex.join(argv)}", flush=True)
        with (logs / (step + ".log")).open("w") as output, (logs / (step + ".stderr")).open("w") as errors:
            with subprocess.Popen(argv, cwd=out, env=env, stdout=output, stderr=subprocess.PIPE,
                                  text=True, errors="replace", start_new_session=True) as proc:
                try:
                    for line in proc.stderr:
                        errors.write(line)
                        errors.flush()
                        print(line, end="", file=sys.stderr, flush=True)
                    proc.wait()
                except KeyboardInterrupt:
                    cancel_command(proc)
                    receipt(step, argv, begin, proc.returncode)
                    raise
        receipt(step, argv, begin, proc.returncode)
        if proc.returncode:
            raise RuntimeError(f"{step}: see {logs / (step + '.log')} and {logs / (step + '.stderr')}")

    stores = {}
    watch_args = cli + ["watch", "start", "--root", "node", "--vendor", "ascend",
                        "--devices", str(device), "--config", "watch.json"]
    session = out / "node/session.json"
    with (out / "watch.log").open("w") as stream:
        begin = time.monotonic()
        print(f"start watch: {shlex.join(watch_args)}", flush=True)
        watch = subprocess.Popen(watch_args, cwd=out, env=env, stdout=stream,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            wait_until(lambda: session.is_file() and read(session)["status"] == "running",
                       watch, 60, "waiting for node readiness")
            command("watch-status", "watch", "status", "--root", "node")
            stage("T05")
            for case in ("normal", "pause"):
                target = [sys.executable, "-B", "workload.py", case]
                request = ["run", "task.yaml", "--set", "target.command=" + json.dumps(target)]
                if case == "normal":
                    command("check", *request, "--check")
                command(case, *request, "--out", case)
                job = read(out / case / "summary.json")
                stores[case] = Path(next(a["path"] for a in job["artifacts"] if a["type"] == "store"))

            def exits_arrived():
                for store in stores.values():
                    with StoreView(store) as view:
                        if not any(r.get("returncode") is not None for r in view.iter_diagnostic_coverage()):
                            return False
                return True

            wait_until(exits_arrived, watch, 45, "waiting for both process exit receipts")
        finally:
            mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
            stopping = time.monotonic()
            print("closing this watch session ...", flush=True)
            if watch.poll() is None:
                watch.terminate()
            try:
                watch.wait(timeout=45)
            except subprocess.TimeoutExpired:
                os.killpg(watch.pid, signal.SIGKILL)
                watch.wait()
                raise RuntimeError("watch timed out while closing; see watch.log and node/session.json")
            finally:
                try:
                    receipt("watch", watch_args, begin, watch.returncode)
                    print(f"watch shutdown: {time.monotonic() - stopping:.3f} s", flush=True)
                finally:
                    signal.pthread_sigmask(signal.SIG_SETMASK, mask)
    if watch.returncode or read(session)["status"] != "stopped":
        raise RuntimeError("watch did not close cleanly; see watch.log and node/session.json")
    for case, store in stores.items():
        command(case + "-final", "report", str(store), "--out", case + "-final")
    command("node-report", "report", "node", "--out", "node-report")
    command("replay", "watch", "replay", "node", "--out", "replay")

    result = verify(out, device, tele, stores)
    result["elapsed_s"] = round(time.monotonic() - started, 3)
    (out / "verified.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path("/tmp/diag/metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {out / 'verified.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run_case(args.out.resolve(), args.device)


if __name__ == "__main__":
    main()
