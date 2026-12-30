"""F05 host agent, container target, UUID-bound telemetry and offline recovery."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import runpy
import time


HOST_LIBRARY = os.getenv("FLAGPROF_TELEMETRY_LIBRARY", "/lib/x86_64-linux-gnu/libxpunvidia-ml.so")
CHECKS = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                            "runtime-diagnosis-kunlunxin/scripts/monitor_checks.py"))
read, require = CHECKS["read"], CHECKS["require"]


@contextmanager
def target_user(ctx):
    # SO_PEERCRED enforces matching UIDs. The selected conda env is below /root.
    uid, gid = os.getuid(), os.getgid()
    setup = """
        set -eu
        stat -c %a /root > /tmp/fp-root-mode
        if [ "$1" != 0 ]; then
            chmod a+x /root
            # The image's XPyTorch startup hooks and BKCL are root-only.
            # Grant the target's group read/traverse in this disposable container.
            p=/root/miniconda/envs/python310_torch29_cuda/lib/python3.10/site-packages
            for dep in "$p"/torch_{xmlir,xray,plugin} "$p"/torch_{xmlir,xray}.pth \\
                       "$p"/{xpytorch,torch_xray}_import_hook.py /opt/kunlun/lib/libbkcl.so "$p"/flash_attn* "$p"/xpu_flash_attn*; do
                chgrp -R "$2" "$dep"
                chmod -R g+rX "$dep"
            done
            getent passwd "$1" >/dev/null || printf 'flagprof:x:%s:%s::/tmp/fp-home:/bin/bash\n' "$1" "$2" >>/etc/passwd
        fi
        install -d -m 700 -o "$1" -g "$2" /tmp/fp-home
    """
    try:
        ctx.exec(["bash", "-c", setup, "prepare", str(uid), str(gid)], log="target-setup.log")
        yield f"{uid}:{gid}"
    finally:
        ctx.exec(["bash", "-c", 'if test -f /tmp/fp-root-mode; then chmod "$(cat /tmp/fp-root-mode)" /root; fi'],
                 log="target-close.log")


def capture(ctx, watch):
    watch.check("host-telemetry-check.json")
    with target_user(ctx) as user:
        def run(command, log):
            # The temporary home avoids root-owned caches. Keep the controller's device binding.
            env = ["env", "HOME=/tmp/fp-home", "XDG_CACHE_HOME=/tmp/fp-home/cache",
                   "HF_HOME=/tmp/fp-home/hf", "HF_HUB_CACHE=/tmp/fp-home/hf/hub",
                   "TRITON_CACHE_DIR=/tmp/fp-home/triton", "TORCHINDUCTOR_CACHE_DIR=/tmp/fp-home/inductor",
                   "HF_HUB_OFFLINE=1", "TRANSFORMERS_OFFLINE=1", "OMP_NUM_THREADS=4"]
            ctx.exec([*env, "bash", "-euo", "pipefail", "-c", command, "target", ctx.python],
                     user=user, log=log, timeout=1200)

        run('"$1" -B -m flagprof telemetry check --vendor kunlunxin --devices all --json '
            '> /case/out/container-telemetry-check.json', "container-check.log")
        container = read(ctx.work / "container-telemetry-check.json")
        require(CHECKS["entity_for"](container, ctx.uuids[0]) == watch.entity,
                "host and container resolve different telemetry entities")
        with watch.running(ctx.scripts / "watch.json"):
            time.sleep(3)
            run("""
                "$1" -B -m flagprof run task.yaml --check > /case/out/check.log
                "$1" -B -m flagprof run task.yaml --dry-run --json > /case/out/dry-run.json
                "$1" -B -m flagprof run task.yaml --out /case/out/job --progress plain
            """, "workflow.log")
            time.sleep(3)
    return container


def model_result(work):
    job = read(work / "job/summary.json")
    require(job["status"] == "complete" and job["exit_code"] == 0 and
            all(s["exit_code"] == 0 for s in job["steps"]), "workflow did not complete")
    path = next(a["path"] for a in job["artifacts"] if a["type"] == "store")
    store = work / Path(path).relative_to("/case/out")
    runner = read(work / "job/runner-outputs/runner.json")
    identity = runner["oracle_identity"]
    model_sha256 = read(work / "versions.json")["model_sha256"]
    require(identity["model_files"]["model.safetensors"] == model_sha256, "Qwen weight SHA-256 changed")
    run, = runner["runs"]
    require(runner["batch_size"] == 4 and run["warmup"] == 3 and run["forwards"] == 40
            and len(run["outputs"]) == 40 and
            all(o["finite"] and o["shape"] == [4, 1024] for o in run["outputs"]), "invalid Qwen outputs")
    return store, dict(run_id=store.name, model_sha256=model_sha256, input_sha256=identity["inputs_sha256"],
                       batch_size=runner["batch_size"], warmup=run["warmup"], forwards=run["forwards"])


def check_series(series, entity, proc_key):
    chip = series[entity]
    process = "proc:{pid_ns}:{pid}:{proc_start_ticks}".format(**proc_key)
    proc = series.get(process, {})
    proc_dev = series.get(process + "/" + entity, {})
    host, = [rows for name, rows in series.items() if name.startswith("host:")]
    require(host["host.memory.available"]["valid"] > 0, "missing host memory samples")
    for key in ("process.cpu", "process.rss"):
        require(proc.get(key, {}).get("valid", 0) > 0, f"no valid {key} for {process}")
    for key in ("memory.used", "memory.total", "power.draw", "temperature.chip", "nvidia.gpu.activity"):
        require(chip.get(key, {}).get("valid", 0) > 0, f"no valid {key} samples on {entity}")
    delta = chip["memory.used"]["maximum"] - chip["memory.used"]["minimum"]
    require(delta >= 512 * 1024 * 1024, f"missing real Qwen memory increase: {delta}")
    require(chip["power.draw"]["maximum"] > 0 and chip["temperature.chip"]["maximum"] > 0
            and 0 <= chip["nvidia.gpu.activity"]["minimum"] <= chip["nvidia.gpu.activity"]["maximum"] <= 100,
            "invalid power, temperature or activity")
    ecc = chip.get("nvidia.ecc.uncorrected", {})
    if ecc.get("valid"):
        require(ecc["maximum"] == ecc["minimum"], "uncorrected ECC count changed")
    limits = []
    if not proc_dev.get("process.device_memory", {}).get("valid"):
        limits.append("P800 遥测库未返回有效的进程显存，显存变化按已绑定的设备统计。")
    if chip["nvidia.gpu.activity"]["maximum"] == 0:
        limits.append("当前采样周期内设备利用率始终为零。")
    return dict(host=host, process=proc, process_device=proc_dev, process_entity=process,
                memory_increase_bytes=delta), limits


def run(ctx):
    watch = CHECKS["Watch"](ctx.work, ctx.uuids[0], source=ctx.fp / "inference", library=HOST_LIBRARY)
    container = capture(ctx, watch)
    store, task = model_result(ctx.work)
    _, series = watch.node()
    results = watch.report(store, "task-report")["results"]
    for name in ("resource", "perf.layer", "perf.timeline"):
        require(results[name]["status"] == "ok", f"unavailable task panel: {name}")
    panel = results["resource"]
    coverage = panel["coverage"]
    mapping = watch.check_mapping(coverage)
    process_key = coverage["reference"]["worker_proc_key"]
    observations, limits = check_series(series, watch.entity, process_key)
    rows = len(panel["data"])
    require(rows > 0, "missing resource rows")
    task.update(mapping=mapping, resource_rows=rows, panels={k: v.get("status") for k, v in results.items()})
    restored, archive, offline = watch.roundtrip(store, "task-report")
    restored_panel = restored["results"]["resource"]
    require(restored_panel["status"] == "ok" and len(restored_panel["data"]) == rows,
            "resource rows missing after restoring the archive")
    watch.check_mapping(restored_panel["coverage"])
    require(offline.get("resource") == rows, "offline resource rows missing")
    CHECKS["html"](ctx.work / "node-report", "index.html")
    metrics = dict(node=watch.metrics, series=observations, task=task, archive=archive, offline_html=offline,
                   host_metric_count=len(watch.preflight["metrics"]), container_metric_count=len(container["metrics"]),
                   container_source=container["source"], container_library=container["library"],
                   calibration=watch.session["inventory"]["calibration_binding"],
                   minimum_interval_ms=watch.session["inventory"]["minimum_interval_ms"])
    (ctx.work / "verified.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
    return dict(metrics=metrics, limitations=limits,
                checks={"host_container_identity": True, "watch_and_40_forwards": True,
                        "device_and_process_telemetry": True, "task_resources": True, "archive_and_html": True},
                artifacts=["verified.json", "host-telemetry-check.json", "container-telemetry-check.json",
                           "watch-status.json", "node-report", "task-report", "archive", "verify.json",
                           "redrawn", "job/runner-outputs/runner.json"])
