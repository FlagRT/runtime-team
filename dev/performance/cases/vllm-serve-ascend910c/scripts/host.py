"""Run P2 lightweight vLLM serve_standard.sh observation on locked ascend-infer-vllm/v2/env/v0.

Demonstrates the 2026-12-29 on-demand delivery model:
  - Uses locked team inference image (`ascend-infer-vllm/v2/env/v0`) without modifying image or compose.
  - Installs locked `flagperf-inference 0.3.1` wheel at container startup via `install_in_container.py`
    and verifies zero parent-package drift.
  - Starts host-side `flagprof watch` (DCMI full telemetry) and launches team standard `serve_standard.sh`
    (`DC_BACKEND=ascend`, `SERVE_FORM=embed`, `GPU_MEM_UTIL=0.4`, `EAGER=1`).
  - Runs deterministic HTTP embedding load (`bench_vllm_embed.py`) under `flagprof record --preset monitor`
    to correlate serving latency/throughput with host DCMI telemetry and offline HTML reports.
"""
from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from typing import Any


CASE = Path(__file__).resolve().parents[1]
PERF_DIR = CASE.parents[1]
ROOT = PERF_DIR.parents[1]
TOOLS_DIR = PERF_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

LOCK = json.loads((PERF_DIR / "package.lock.json").read_text(encoding="utf-8"))
R3_VERSIONS = json.loads(
    (PERF_DIR / "delivery/ascend910c-comm-telemetry-replay-r3/versions.json").read_text(encoding="utf-8")
)
SPEC = R3_VERSIONS["environments"]["infer"]
SERVE_SCRIPT = ROOT / "dev/device-context/prototype/scripts/serve_standard.sh"
EVIDENCE = CASE / "evidence"

DEVICE_PROBE = """\
import errno, os, sys
node = sys.argv[1]
try:
    os.close(os.open(node, os.O_RDWR))
except OSError as exc:
    sys.exit(f"open {node}: {errno.errorcode.get(exc.errno, exc.errno)} ({exc.strerror})")
import torch_npu
count = torch_npu.npu.device_count()
print(f"open {node}: OK; device_count={count}")
sys.exit(0 if count == 1 else 1)
"""


def run(*args: str, **opts: Any) -> str:
    return subprocess.run(
        args,
        check=True,
        text=True,
        stdout=opts.pop("stdout", subprocess.PIPE),
        timeout=opts.pop("timeout", 180),
        **opts,
    ).stdout


def save(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def resolve_baseline_python() -> str:
    """Find a host Python 3.8+ interpreter that has PyYAML for dev/lib/baseline.py."""
    candidates: list[str] = []
    if os.environ.get("FLAGRT_PYTHON"):
        candidates.append(os.environ["FLAGRT_PYTHON"])
    candidates.extend([sys.executable, "python3.12", "python3.11", "python3.10", "python3"])
    for cand in candidates:
        exe = shutil.which(cand) if "/" not in cand else cand
        if not exe or not Path(exe).exists():
            continue
        probe = subprocess.run(
            [exe, "-c", "import sys, yaml; sys.exit(0 if sys.version_info >= (3, 8) else 1)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if probe.returncode == 0:
            return exe
    return sys.executable


def prepare(work: Path, *, wheel_dir: Path | None = None, allow_download: bool = False) -> tuple[dict[str, str], Path, Path]:
    import install_in_container as fp_inst

    team = work / "runtime-team"
    payload = work / "vllm-serve-case"
    shared = work / "shared"
    payload.mkdir()
    shared.mkdir()
    os.chmod(work, 0o755)
    os.chmod(shared, 0o777)

    for name, digest in SPEC["sha256"].items():
        dest = team / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
        # Strictly lock frozen image/env files; record current dev/lib helper scripts without rejecting upstream updates.
        if name.startswith("dev/images/") and sha256_file(dest) != digest:
            raise ValueError("frozen env file changed: " + name)

    if not SERVE_SCRIPT.is_file():
        raise ValueError(f"missing team serve_standard.sh: {SERVE_SCRIPT}")
    shutil.copyfile(SERVE_SCRIPT, payload / "serve_standard.sh")
    os.chmod(payload / "serve_standard.sh", 0o755)
    shutil.copyfile(CASE / "scripts/bench_vllm_embed.py", payload / "bench_vllm_embed.py")
    os.chmod(payload / "bench_vllm_embed.py", 0o755)
    (work / "watch.json").write_text('{\n  "interval_ms": 1000\n}\n', encoding="utf-8")

    # Export pinned FlagPerf/inference at locked commit for host-side watch/report
    fp_host = work / "flagperf-host"
    fp_host.mkdir()
    archive = work / "flagperf-inference.tar"
    run(
        "git", "-C", str(ROOT / "FlagPerf"), "archive", "-o", str(archive),
        LOCK["commit"], "inference", "LICENSE.md",
    )
    run("tar", "-xf", str(archive), "-C", str(fp_host))

    wheel_path = fp_inst.prepare_wheel(
        LOCK,
        wheel_dir=wheel_dir,
        allow_download=allow_download,
        auto_build=True,
    )

    models = Path(os.environ.get("FLAGRT_MODELS_DIR", ROOT.parent / "models")).resolve()
    if not (models / "Qwen3-Embedding-0.6B/model.safetensors").is_file():
        raise ValueError("missing Qwen3-Embedding-0.6B in " + str(models))

    image = SPEC["image"]
    if run("docker", "image", "inspect", "-f", "{{.Id}}", image["ref"]).strip() != image["id"]:
        raise ValueError("image id mismatch")

    env = dict(
        os.environ,
        FLAGRT_MODELS_DIR=str(models),
        WORKSPACE_ROOT=str(team),
        FLAGRT_WORKSPACE_ROOT=str(team),
        COMPOSE_PROJECT_NAME="fv-" + work.name.lower(),
    )
    return env, wheel_path, fp_host / "inference"


def devices(path: Path) -> tuple[dict[int, dict[str, Any]], dict[int, int]]:
    output = run("npu-smi", "info", timeout=20)
    path.write_text(output, encoding="utf-8")
    dies: dict[int, dict[str, Any]] = {}
    mapping: dict[tuple[str, str], int] = {}
    pids: dict[int, int] = {}
    npu, health = "0", "OK"
    for line in output.splitlines():
        fields = [x.strip() for x in line.split("|")]
        if len(fields) < 4:
            continue
        pair = fields[1].split()
        if len(pair) == 2 and pair[1].startswith("Ascend910"):
            npu, health = pair[0], fields[2]
        elif re.match(r"[0-9a-fA-F]+:[0-9a-fA-F]+:", fields[2]):
            chip, die = pair
            mapping[npu, chip] = int(die)
            hbm = re.search(r"(\d+)\s*/\s*\d+\s*\|\s*$", line)
            assert hbm is not None
            dies[int(die)] = dict(
                npu=int(npu), health=health, core=int(fields[3].split()[0]),
                hbm_mb=int(hbm[1]), processes=0,
            )
        elif len(pair) == 2 and fields[2].isdigit():
            die_id = mapping[tuple(pair)]
            dies[die_id]["processes"] += 1
            pids[int(fields[2])] = int(pair[0])
    if not dies or "Process id" not in output:
        raise ValueError("unknown npu-smi output")
    return dies, pids


def active_container_conflict(selected_dies: tuple[int, ...], active_npu_pids: dict[int, int]) -> bool:
    ids = run("docker", "ps", "-q").split()
    if not ids:
        return False
    infos = json.loads(run("docker", "inspect", *ids))
    want_nodes = {f"/dev/davinci{d}" for d in selected_dies}
    for info in infos:
        host = info["HostConfig"]
        mapped = {
            d["PathOnHost"]
            for d in (host.get("Devices") or [])
            if d["PathOnHost"].startswith("/dev/davinci")
        }
        shares = bool(host.get("Privileged")) or bool(mapped & want_nodes)
        if not shares:
            continue
        rows = run("docker", "top", info["Id"], "-eo", "pid").splitlines()[1:]
        host_pids = {int(r.split()[0]) for r in rows if r.strip()}
        if host_pids & set(active_npu_pids):
            return True
    return False


def probe_die(work: Path, image_id: str, die: int) -> bool:
    node = f"/dev/davinci{die}"
    proc = subprocess.run(
        [
            "docker", "run", "--rm", "--pull=never", "--runtime=runc", "--network=host",
            "--label", f"io.flagrt.device-probe={work}", "--entrypoint", "python3",
            "--volume", "/usr/local/Ascend/driver:/usr/local/Ascend/driver:ro",
            "--device", node, "--device", "/dev/davinci_manager",
            "--device", "/dev/devmm_svm", "--device", "/dev/hisi_hdc",
            image_id, "-c", DEVICE_PROBE, node,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=90,
    )
    (work / f"device-probe-die-{die}.log").write_text(proc.stdout, encoding="utf-8")
    return proc.returncode == 0


def select_one_die(work: Path, rejected: set[int], budget: list[float | None]) -> dict[int, dict[str, Any]]:
    while True:
        before, pids = devices(work / "before.log")
        free = sorted(
            i for i, d in before.items()
            if i not in rejected and d["health"] == "OK"
            and not d["processes"] and not d["core"] and d["hbm_mb"] < 4096
        )
        for d in free:
            if active_container_conflict((d,), pids):
                continue
            if probe_die(work, SPEC["image"]["id"], d):
                return {d: before[d]}
        if budget[0] is None:
            budget[0] = time.monotonic() + 1800
            print("Waiting for 1 available 910C die (up to 30 min)", flush=True)
        left = budget[0] - time.monotonic()
        if left <= 0:
            raise TimeoutError("no available 1-die window")
        time.sleep(min(60, left))
        rejected.clear()


def cleanup_probes(work: Path) -> None:
    for pid in run("docker", "ps", "-aq", "--filter", f"label=io.flagrt.device-probe={work}").split():
        subprocess.run(["docker", "rm", "-f", pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _ensure_host_yaml(work: Path) -> dict[str, str]:
    """Return extra env providing pure-Python PyYAML if host Python lacks it."""
    probe = subprocess.run(
        [sys.executable, "-c", "import yaml"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if probe.returncode == 0:
        return {}
    yaml_dir = work / "host-pyyaml"
    if not (yaml_dir / "yaml" / "__init__.py").is_file():
        yaml_dir.mkdir(parents=True, exist_ok=True)
        # Extract pure-Python PyYAML from the locked image without touching host site-packages
        proc = subprocess.run(
            [
                "docker", "run", "--rm", "--network=none", "--pull=never", "--runtime=runc",
                "--entrypoint", "/usr/local/python3.11.15/bin/python3",
                SPEC["image"]["id"],
                "-c",
                "import io, os, sys, tarfile, yaml; root = os.path.dirname(yaml.__file__); "
                "buf = io.BytesIO(); "
                "tf = tarfile.open(fileobj=buf, mode='w'); "
                "tf.add(root, arcname='yaml', filter=lambda ti: None if ti.name.endswith('.so') or '__pycache__' in ti.name else ti); "
                "tf.close(); sys.stdout.buffer.write(buf.getvalue())",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            timeout=60,
        )
        import io
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as tf:
            tf.extractall(yaml_dir)
    existing = os.environ.get("PYTHONPATH")
    return {"PYTHONPATH": f"{yaml_dir}:{existing}" if existing else str(yaml_dir)}


def run_baseline_check(work: Path, team: Path, folder: Path, env: dict[str, str], log: Any) -> None:
    py = resolve_baseline_python()
    run_env = dict(env)
    probe = subprocess.run(
        [py, "-c", "import yaml"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if probe.returncode != 0:
        run_env.update(_ensure_host_yaml(work))
    proc = subprocess.run(
        [py, str(team / "dev/lib/baseline.py"), "check", str(folder)],
        cwd=team, env=run_env, stdout=log, stderr=subprocess.STDOUT, timeout=180, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"baseline.py check failed (rc={proc.returncode}, python={py}); see {work / 'up.log'}"
        )


def has_docker_compose() -> bool:
    proc = subprocess.run(
        ["docker", "compose", "version"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return proc.returncode == 0


def start_infer_container(
    *,
    work: Path,
    team: Path,
    folder: Path,
    override: Path,
    project: str,
    container: str,
    die: int,
    shared: Path,
    env: dict[str, str],
    log: Any,
) -> str:
    if has_docker_compose():
        compose = [
            "docker", "compose", "-p", project,
            "-f", str(folder / "docker-compose.yml"), "-f", str(override),
        ]
        run(*compose, "up", "-d", "--no-recreate", cwd=team, env=env,
            stdout=log, stderr=subprocess.STDOUT, timeout=180)
        return "docker-compose"

    # Fallback for hosts without the docker compose v2 CLI plugin; mirrors locked
    # dev/images/ascend-infer-vllm/v2/env/v0/docker-compose.yml verbatim.
    models = env["FLAGRT_MODELS_DIR"]
    cmd = [
        "docker", "run", "-d",
        "--name", container,
        "--runtime=runc",
        "--network=host",
        "--ipc=host",
        "--shm-size=512g",
        "--ulimit", "memlock=-1",
        "--cap-add=SYS_PTRACE",
        "-t", "-i",
        "--label", f"io.flagrt.case-run={work}",
        "--device", f"/dev/davinci{die}:/dev/davinci{die}",
        "--device", "/dev/davinci_manager:/dev/davinci_manager",
        "--device", "/dev/devmm_svm:/dev/devmm_svm",
        "--device", "/dev/hisi_hdc:/dev/hisi_hdc",
        "-v", "/usr/local/Ascend/driver:/usr/local/Ascend/driver:ro",
        "-v", f"{models}:/workspace/models:ro",
        "-v", f"{shared}:/workspace/shared:rw",
        "-e", "DO_NOT_TRACK=1",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "XDG_CACHE_HOME=/tmp/flagrt-cache",
        "-e", "VLLM_CACHE_ROOT=/tmp/flagrt-cache/vllm",
        "-e", "VLLM_ASSETS_CACHE=/tmp/flagrt-cache/vllm/assets",
        "-e", "TRITON_CACHE_DIR=/tmp/flagrt-cache/triton",
        "-e", "TORCHINDUCTOR_CACHE_DIR=/tmp/flagrt-cache/torchinductor",
        "-e", "HF_HOME=/tmp/flagrt-cache/huggingface",
        "-e", "HF_HUB_CACHE=/tmp/flagrt-cache/huggingface/hub",
        "-w", "/workspace",
        "--health-cmd", "grep -qx sleep /proc/1/comm",
        "--health-interval=2s",
        "--health-timeout=2s",
        "--health-retries=3",
        SPEC["image"]["id"],
        "sleep", "infinity",
    ]
    run(*cmd, cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    return "docker-run-mirror"


def execute(
    work: Path,
    env: dict[str, str],
    before: dict[int, dict[str, Any]],
    wheel_path: Path,
    fp_py: Path,
    result: dict[str, Any],
) -> None:
    import install_in_container as fp_inst
    import run_with_host_watch as hw

    team = work / "runtime-team"
    payload = work / "vllm-serve-case"
    shared = work / "shared"
    folder = team / SPEC["dir"]
    (die,) = list(before)
    project = env["COMPOSE_PROJECT_NAME"]
    container = f"{project}-910c"
    env.update(INFER_DIE=str(die))

    host_uid = os.getuid()
    host_gid = os.getgid()
    host_user = pwd.getpwuid(host_uid).pw_name
    fp_env = dict(env, PYTHONPATH=str(fp_py))
    fp_prefix = [sys.executable, "-B", "-S", "-m", "flagprof"]

    override = work / "compose.case.yml"
    override.write_text(
        f"services:\n"
        f"  runtime-infer:\n"
        f"    container_name: {container}\n"
        f"    labels:\n"
        f"      io.flagrt.case-run: {work}\n"
        f"    volumes:\n"
        f"      - type: bind\n"
        f"        source: {shared}\n"
        f"        target: /workspace/shared\n"
        f"        read_only: false\n",
        encoding="utf-8",
    )
    result["before"] = before
    result["stage"] = "T02"
    watch_proc = None
    watch_log = None
    port = find_free_port()
    result["vllm_port"] = port

    try:
        # T02: Start locked container & check baseline before/after
        with (work / "up.log").open("w", encoding="utf-8") as log:
            run_baseline_check(work, team, folder, env, log)
            result["container_launcher"] = start_infer_container(
                work=work, team=team, folder=folder, override=override,
                project=project, container=container, die=die, shared=shared,
                env=env, log=log,
            )
            for _ in range(45):
                st = run(
                    "docker", "inspect", "-f",
                    "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}",
                    container,
                ).strip()
                if st == "running healthy":
                    break
                if not st.startswith("running"):
                    raise RuntimeError(f"container stopped unexpectedly: {st}")
                time.sleep(1)
            else:
                raise TimeoutError("container did not become healthy within 45s")
            run_baseline_check(work, team, folder, env, log)
        if run("docker", "inspect", "-f", "{{.Image}}", container).strip() != SPEC["image"]["id"]:
            raise ValueError("running image changed")
        result["tests"]["T02"] = "pass"

        # T03: Capture base pip list, install locked flagperf-inference 0.3.1 on demand, verify zero drift
        result["stage"] = "T03"
        (work / "stage").write_text("T03", encoding="utf-8")
        before_pkgs = run("docker", "exec", container, "python3", "-m", "pip", "list", "--format=json")
        (shared / "packages-before.json").write_text(before_pkgs, encoding="utf-8")

        install_res = fp_inst.install_wheel_in_container(
            container,
            wheel_path,
            dist_name=LOCK["distribution"],
            expected_version=LOCK["version"],
            verify_flagprof=True,
        )
        save(work / "install-result.json", {"status": "ok", "results": [install_res]})

        after_pkgs = run("docker", "exec", container, "python3", "-m", "pip", "list", "--format=json")
        (shared / "packages-after.json").write_text(after_pkgs, encoding="utf-8")

        run("docker", "cp", str(payload), f"{container}:/tmp/")
        uid_sync = hw.build_uid_sync_script(host_uid, host_gid, host_user)
        run("docker", "exec", container, "bash", "-c", uid_sync, timeout=60)
        result["tests"]["T03"] = "pass"

        # T04: Host DCMI telemetry check & start host watch
        result["stage"] = "T04"
        (work / "stage").write_text("T04", encoding="utf-8")
        host_check = run(
            *fp_prefix, "telemetry", "check", "--vendor", "ascend", "--devices", str(die), "--json",
            env=fp_env, timeout=60,
        )
        (work / "host-telemetry-check.json").write_text(host_check, encoding="utf-8")

        watch_log = (work / "watch.log").open("w", encoding="utf-8")
        watch_proc = subprocess.Popen(
            [
                *fp_prefix, "watch", "start",
                "--root", str(shared / "node"),
                "--vendor", "ascend",
                "--devices", str(die),
                "--config", str(work / "watch.json"),
            ],
            env=fp_env,
            stdout=watch_log,
            stderr=subprocess.STDOUT,
        )
        watch_status = hw.wait_for_watch_running(
            watch_proc, fp_prefix, fp_env, shared / "node", timeout_s=30.0
        )
        save(work / "watch-status.json", watch_status)
        time.sleep(3)
        result["tests"]["T04"] = "pass"

        # T05: Start team standard serve_standard.sh (vLLM embedding, GPU_MEM_UTIL=0.4, EAGER=1)
        result["stage"] = "T05"
        (work / "stage").write_text("T05", encoding="utf-8")
        with (work / "serve-start.log").open("w", encoding="utf-8") as log:
            run(
                "docker", "exec",
                "-e", "DC_BACKEND=ascend",
                "-e", "SERVE_FORM=embed",
                "-e", "MODEL=/workspace/models/Qwen3-Embedding-0.6B",
                "-e", "SERVED_NAME=qwen3-embedding-0.6b",
                "-e", "DEV=0",
                "-e", f"PORT={port}",
                "-e", "TP=1",
                "-e", "EAGER=1",
                "-e", "GPU_MEM_UTIL=0.4",
                "-e", "STOP_AFTER=0",
                "-e", "READY_BUDGET=240",
                "-e", "SMOKE_TIMEOUT=180",
                "-e", "DC_OUT_DIR=/workspace/shared/serve",
                container,
                "bash", "/tmp/vllm-serve-case/serve_standard.sh",
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=420,
            )
        result["tests"]["T05"] = "pass"

        # T06: Run deterministic HTTP embedding load under `flagprof record --preset monitor`
        result["stage"] = "T06"
        (work / "stage").write_text("T06", encoding="utf-8")
        with (work / "bench.log").open("w", encoding="utf-8") as log:
            run(
                "docker", "exec",
                "-u", f"{host_uid}:{host_gid}",
                "-e", "HOME=/tmp/fp-home",
                "-e", f"USER={host_user}",
                "-e", "ASCEND_RT_VISIBLE_DEVICES=0",
                container,
                "python3", "-m", "flagprof", "record",
                "--vendor", "ascend",
                "--preset", "monitor",
                "--target-device", "npu:0",
                "--monitor", "on",
                "--monitor-topology", "agent",
                "--monitor-root", "/workspace/shared/node",
                "--store", "/workspace/shared/store",
                "--progress", "plain",
                "--",
                "python3", "/tmp/vllm-serve-case/bench_vllm_embed.py",
                "--base-url", f"http://127.0.0.1:{port}/v1",
                "--model", "qwen3-embedding-0.6b",
                "--expected-dim", "1024",
                "--warmup", "4",
                "--requests-c1", "40",
                "--requests-c4", "120",
                "--concurrency", "4",
                "--out", "/workspace/shared/bench.json",
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=600,
            )

        # Cleanly stop vLLM inside container so DCMI tail observes HBM teardown
        subprocess.run(
            [
                "docker", "exec", container, "bash", "-c",
                'P1=VLLM::Engin; pkill -9 -f "${P1}eCore" 2>/dev/null || true; '
                'pkill -9 -f "vllm serve" 2>/dev/null || true',
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=30,
        )
        time.sleep(3)
        hw.stop_watch_process(watch_proc, timeout_s=30.0)
        watch_proc = None
        if watch_log is not None:
            watch_log.close()
            watch_log = None

        # Verify T03–T08
        sys.path.insert(0, str(CASE / "scripts"))
        import verify as verify_mod
        result["metrics"] = verify_mod.verify(work, die, fp_py, expected_version=LOCK["version"])
        for test in result["tests"]:
            if test != "T09":
                result["tests"][test] = "pass"
        result["stage"] = "T09"
    finally:
        if watch_proc is not None and watch_proc.poll() is None:
            hw.stop_watch_process(watch_proc, timeout_s=15.0)
        if watch_log is not None:
            watch_log.close()
        with (work / "down.log").open("w", encoding="utf-8") as log:
            subprocess.run(["docker", "rm", "-f", container], stdout=log, stderr=subprocess.STDOUT)
            cleanup_probes(work)
        left = run("docker", "ps", "-aq", "--filter", f"label=io.flagrt.case-run={work}").split()
        if left:
            raise RuntimeError("container not removed")
        result["container_removed"] = True
        for _ in range(30):
            after, _ = devices(work / "after.log")
            if all(
                not after[i]["processes"]
                and after[i]["hbm_mb"] <= d["hbm_mb"] + 256
                and after[i]["health"] == "OK"
                and not after[i]["core"]
                for i, d in before.items()
            ):
                result["after"] = {i: after[i] for i in before}
                result["tests"]["T09"] = "pass"
                break
            time.sleep(3)
        else:
            raise RuntimeError("device did not return to idle")


def count(result: dict[str, Any]) -> None:
    items = list(result["tests"].values())
    result["counts"] = dict(
        total=len(items),
        passed=items.count("pass"),
        failed=items.count("fail"),
        errors=items.count("error"),
        skipped=items.count("skip"),
    )
    if items and set(items) == {"pass"}:
        result["result"] = "PASS"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lightweight vLLM serve_standard.sh observation on locked ascend-infer-vllm/v2/env/v0"
    )
    parser.add_argument(
        "--update-evidence", action="store_true",
        default=os.environ.get("FLAGPERF_UPDATE_EVIDENCE") == "1",
        help="Write verification summary back into tracked evidence/ directory",
    )
    parser.add_argument("--wheel-dir", type=Path, default=None, help="optional wheel cache directory")
    parser.add_argument("--allow-download", action="store_true", help="allow downloading locked wheel from GitHub Release")
    parser.add_argument("--dry-run", action="store_true", help="print static plan JSON without touching Docker or NPU")
    args = parser.parse_args(argv)

    plan = {
        "schema": "flagrt.case-plan/v1",
        "case": CASE.name,
        "mode": "on-demand-wheel-vllm-serve-dcmi",
        "delivery_mode": LOCK["delivery_mode"],
        "flagperf_package": f"{LOCK['distribution']}=={LOCK['version']}",
        "flagperf_commit": LOCK["commit"],
        "wheel_sha256": LOCK["wheel"]["sha256"],
        "image": SPEC["image"],
        "env_dir": SPEC["dir"],
        "serve_script": str(SERVE_SCRIPT.relative_to(ROOT)),
        "serve_script_sha256": sha256_file(SERVE_SCRIPT) if SERVE_SCRIPT.is_file() else None,
        "serve_config": {
            "DC_BACKEND": "ascend",
            "SERVE_FORM": "embed",
            "MODEL": "/workspace/models/Qwen3-Embedding-0.6B",
            "SERVED_NAME": "qwen3-embedding-0.6b",
            "GPU_MEM_UTIL": 0.4,
            "EAGER": 1,
            "TP": 1,
        },
        "benchmark": {
            "batch_size": 4,
            "warmup": 4,
            "requests_c1": 40,
            "requests_c4": 120,
            "concurrency": 4,
            "expected_dim": 1024,
        },
    }
    if args.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    lock_fh = open(f"/tmp/flagperf-910c-{os.getuid()}.lock", "a")
    fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    tests = {f"T{i:02d}": "skip" for i in range(1, 10)}
    result: dict[str, Any] = dict(
        schema="flagrt.case-summary/v1",
        case=CASE.name,
        mode="on-demand-wheel-vllm-serve-dcmi",
        executed_at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        flagperf=LOCK["commit"],
        flagperf_package=f"{LOCK['distribution']}=={LOCK['version']}",
        wheel_sha256=LOCK["wheel"]["sha256"],
        delivery_mode=LOCK["delivery_mode"],
        serve_script_sha256=sha256_file(SERVE_SCRIPT),
        result="FAIL",
        criteria="REPORT.md#criteria",
        image=SPEC["image"],
        env=dict(dir=SPEC["dir"], mounted_repos=SPEC["mounted_repos"], baked_packages=SPEC["baked_packages"]),
        tests=tests,
    )
    budget: list[float | None] = [None]
    rejected: set[int] = set()
    work = Path(tempfile.mkdtemp(prefix=time.strftime("vllm-serve-ascend910c-%Y%m%d-%H%M%S-"), dir="/tmp"))
    print("vllm-serve", work, flush=True)
    result.update(log_directory=work.name, stage="T01")
    try:
        env, wheel_path, fp_py = prepare(
            work, wheel_dir=args.wheel_dir, allow_download=args.allow_download
        )
        tests["T01"] = "pass"
        result["stage"] = "T02"
        before = select_one_die(work, rejected, budget)
        execute(work, env, before, wheel_path, fp_py, result)
        result.pop("stage", None)
        rc = 0
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        trace = work / "stage"
        stage_name = trace.read_text(encoding="utf-8").strip() if trace.exists() else result.get("stage", "T01")
        if result.get("stage") == "T09" or stage_name == "T09" or ("before" in result and tests["T09"] != "pass"):
            stage_name = "T09"
        result["stage"] = stage_name
        rc = 2 if stage_name in ("T01", "T02") else 1
        tests[stage_name] = "error" if rc == 2 else "fail"
    finally:
        count(result)
        save(work / "summary.json", result)
        if args.update_evidence:
            save(EVIDENCE / "summary.json", result)
        print(f"overall: {result['result']} (summary: {work / 'summary.json'})", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
