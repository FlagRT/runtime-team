#!/usr/bin/env python3
# Copyright 2026 FlagOS Contributors
# Licensed under the Apache License, Version 2.0.
"""Run a container workload alongside host-side `flagprof watch` DCMI/telemetry.

Automates the cross-container setup required by F05 (`flagprof watch` on host +
workload inside a non-privileged team container):
  1. Resolves host `flagprof` (installed wheel or repo FlagPerf/inference fallback).
  2. Checks host telemetry readiness (`flagprof telemetry check`).
  3. Resolves the shared read-write bind mount between host and container via
     `docker inspect` (or generates a compose override snippet via `compose-override`).
  4. Starts host `flagprof watch start` and waits for `status == "running"`.
  5. Aligns host UID/GID inside the container so Unix socket `SO_PEERCRED` auth
     succeeds without modifying the base image.
  6. Executes the target command via `docker exec -u <uid>:<gid>` with
     `FLAGPROF_MONITOR_ROOT` pointing to the container-visible node directory.
  7. Gracefully stops `flagprof watch` on normal exit, error, or SIGINT/SIGTERM.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import pwd
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any, Sequence


TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parents[2]
DEFAULT_FLAGPERF_INFERENCE = REPO_ROOT / "FlagPerf" / "inference"


def resolve_flagprof_invocation(
    *,
    python_exe: str | None = None,
    flagprof_src: Path | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Return (argv_prefix, extra_env) for invoking `flagprof` on the host."""
    env: dict[str, str] = {}
    if flagprof_src is not None:
        src = flagprof_src.expanduser().resolve()
        if not (src / "flagprof").is_dir():
            raise RuntimeError(f"--flagprof-src does not contain flagprof/: {src}")
        py = python_exe or sys.executable
        env["PYTHONPATH"] = (
            f"{src}:{os.environ['PYTHONPATH']}"
            if os.environ.get("PYTHONPATH")
            else str(src)
        )
        return [py, "-B", "-S", "-m", "flagprof"], env

    if python_exe is None:
        cli_bin = shutil.which("flagprof")
        if cli_bin:
            return [cli_bin], env

    py = python_exe or sys.executable
    probe = subprocess.run(
        [py, "-B", "-S", "-c", "import flagprof"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if probe.returncode == 0:
        return [py, "-B", "-S", "-m", "flagprof"], env

    if (DEFAULT_FLAGPERF_INFERENCE / "flagprof").is_dir():
        env["PYTHONPATH"] = (
            f"{DEFAULT_FLAGPERF_INFERENCE}:{os.environ['PYTHONPATH']}"
            if os.environ.get("PYTHONPATH")
            else str(DEFAULT_FLAGPERF_INFERENCE)
        )
        return [py, "-B", "-S", "-m", "flagprof"], env

    raise RuntimeError(
        "Unable to locate host flagprof (install flagperf-inference wheel or pass --flagprof-src)"
    )


def inspect_container(container: str) -> dict[str, Any]:
    proc = subprocess.run(
        ["docker", "inspect", container],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"docker inspect failed for {container!r}: {proc.stderr.strip()}"
        )
    records = json.loads(proc.stdout)
    if not isinstance(records, list) or not records:
        raise RuntimeError(f"docker inspect returned no data for {container!r}")
    return records[0]


def format_compose_override(
    *,
    service: str,
    shared_host_dir: Path,
    shared_container_dir: str = "/workspace/shared",
    container_name: str | None = None,
) -> str:
    host_resolved = shared_host_dir.expanduser().resolve()
    lines = [
        "services:",
        f"  {service}:",
    ]
    if container_name:
        lines.append(f"    container_name: {container_name}")
    lines.extend([
        "    volumes:",
        "      - type: bind",
        f"        source: {host_resolved}",
        f"        target: {shared_container_dir}",
        "        read_only: false",
    ])
    return "\n".join(lines) + "\n"


def resolve_shared_mount(
    container_info: dict[str, Any],
    *,
    shared_host_dir: Path | None,
    shared_container_dir: str | None,
) -> tuple[Path, str]:
    """Resolve matching (host_dir, container_dir) backed by a writable bind mount."""
    mounts = [
        m for m in (container_info.get("Mounts") or [])
        if isinstance(m, dict) and m.get("Type") == "bind" and m.get("RW") is not False
    ]

    if shared_host_dir is not None:
        host_resolved = shared_host_dir.expanduser().resolve()
        if shared_container_dir is not None:
            return host_resolved, shared_container_dir.rstrip("/") or "/"
        best: tuple[int, str] | None = None
        for m in mounts:
            src = m.get("Source")
            dst = m.get("Destination")
            if not isinstance(src, str) or not isinstance(dst, str):
                continue
            src_path = Path(src).resolve()
            try:
                rel = host_resolved.relative_to(src_path)
            except ValueError:
                continue
            mapped = dst.rstrip("/") or "/"
            if rel.parts:
                mapped = mapped.rstrip("/") + "/" + rel.as_posix()
            score = len(src_path.parts)
            if best is None or score > best[0]:
                best = (score, mapped)
        if best is not None:
            return host_resolved, best[1]
        snippet = format_compose_override(
            service="runtime-infer",
            shared_host_dir=host_resolved,
            shared_container_dir="/workspace/shared",
        )
        raise RuntimeError(
            f"Host directory {host_resolved} is not inside any writable bind mount of container "
            f"{container_info.get('Name', '').lstrip('/')!r}.\n"
            "Start the container with a shared read-write bind mount (for example via "
            "`run_with_host_watch.py compose-override`), such as:\n\n"
            + snippet
        )

    if shared_container_dir is not None:
        target = shared_container_dir.rstrip("/") or "/"
        best_host: tuple[int, Path] | None = None
        for m in mounts:
            src = m.get("Source")
            dst = m.get("Destination")
            if not isinstance(src, str) or not isinstance(dst, str):
                continue
            dst_norm = dst.rstrip("/") or "/"
            if target == dst_norm:
                rel_part = ""
            elif target.startswith(dst_norm + "/"):
                rel_part = target[len(dst_norm) + 1:]
            else:
                continue
            mapped_host = (Path(src).resolve() / rel_part) if rel_part else Path(src).resolve()
            score = len(Path(dst_norm).parts)
            if best_host is None or score > best_host[0]:
                best_host = (score, mapped_host)
        if best_host is not None:
            return best_host[1], target
        raise RuntimeError(
            f"Container path {target!r} is not inside any writable bind mount of container "
            f"{container_info.get('Name', '').lstrip('/')!r}; pass --shared-host-dir explicitly "
            "or start the container with a writable bind mount."
        )

    raise RuntimeError(
        "Specify --shared-host-dir (and optionally --shared-container-dir) pointing to a "
        "host/container writable bind mount for the host watch socket and telemetry files."
    )


def build_uid_sync_script(
    uid: int,
    gid: int,
    username: str,
    *,
    home_dir: str = "/tmp/fp-home",
    cache_dir: str = "/tmp/flagrt-cache",
) -> str:
    """Return an idempotent bash snippet aligning host UID/GID inside the container."""
    safe_user = "".join(c for c in username if c.isalnum() or c in ("_", "-", ".")) or f"uid{uid}"
    q_home = shlex.quote(home_dir)
    q_cache = shlex.quote(cache_dir)
    return (
        "set -euo pipefail; "
        f'getent group {gid} >/dev/null 2>&1 || echo "{safe_user}:x:{gid}:" >> /etc/group; '
        f'getent passwd {uid} >/dev/null 2>&1 || echo "{safe_user}:x:{uid}:{gid}::{home_dir}:/bin/bash" >> /etc/passwd; '
        f"mkdir -p {q_home} {q_cache}; "
        f"chown {uid}:{gid} {q_home} {q_cache}"
    )


def build_exec_command(
    *,
    container: str,
    uid: int,
    gid: int,
    username: str,
    container_node_dir: str,
    container_shared_dir: str,
    command: Sequence[str],
    workdir: str | None = None,
    extra_env: Sequence[str] = (),
    visible_devices: str | None = None,
    home_dir: str = "/tmp/fp-home",
    tty: bool = False,
) -> list[str]:
    argv = ["docker", "exec"]
    if tty:
        argv.extend(["-it"])
    argv.extend([
        "-u", f"{uid}:{gid}",
        "-e", f"HOME={home_dir}",
        "-e", f"USER={username}",
        "-e", f"FLAGPROF_MONITOR_ROOT={container_node_dir}",
        "-e", f"FLAGPROF_SHARED_DIR={container_shared_dir}",
    ])
    if visible_devices is not None:
        argv.extend(["-e", f"ASCEND_RT_VISIBLE_DEVICES={visible_devices}"])
    for item in extra_env:
        argv.extend(["-e", item])
    if workdir:
        argv.extend(["-w", workdir])
    argv.append(container)
    argv.extend(command)
    return argv


def wait_for_watch_running(
    watch_proc: subprocess.Popen[Any],
    fp_prefix: Sequence[str],
    fp_env: dict[str, str],
    host_node_dir: Path,
    *,
    timeout_s: float = 30.0,
    poll_interval_s: float = 0.5,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    last_out = ""
    while time.monotonic() < deadline:
        if watch_proc.poll() is not None:
            raise RuntimeError(
                f"host flagprof watch exited prematurely (rc={watch_proc.returncode})"
            )
        proc = subprocess.run(
            [*fp_prefix, "watch", "status", "--root", str(host_node_dir)],
            env=fp_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        last_out = proc.stdout or ""
        if proc.returncode == 0:
            try:
                payload = json.loads(last_out)
                if isinstance(payload, dict) and payload.get("status") == "running":
                    return payload
            except ValueError:
                pass
        time.sleep(poll_interval_s)
    raise TimeoutError(
        f"host flagprof watch did not reach running state within {timeout_s:.1f}s "
        f"(last status output: {last_out.strip()!r})"
    )


def stop_watch_process(watch_proc: subprocess.Popen[Any], *, timeout_s: float = 20.0) -> None:
    if watch_proc.poll() is not None:
        return
    watch_proc.send_signal(signal.SIGTERM)
    try:
        watch_proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        watch_proc.kill()
        watch_proc.wait(timeout=10)


def cmd_compose_override(args: argparse.Namespace) -> int:
    text = format_compose_override(
        service=args.service,
        shared_host_dir=args.shared_host_dir,
        shared_container_dir=args.shared_container_dir,
        container_name=args.container_name,
    )
    if args.out:
        out_path = args.out.expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote compose override: {out_path}")
    else:
        print(text, end="")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    user_cmd = list(args.command)
    if user_cmd and user_cmd[0] == "--":
        user_cmd = user_cmd[1:]
    if not user_cmd:
        raise RuntimeError(
            "Missing container command; pass it after `--`, for example: "
            "... -- python3 -m flagprof run task.yaml --out /workspace/shared/job"
        )

    fp_prefix, extra_fp_env = resolve_flagprof_invocation(
        python_exe=args.flagprof_python,
        flagprof_src=args.flagprof_src,
    )
    fp_env = {**os.environ, **extra_fp_env}

    if args.dry_run and args.shared_host_dir and args.shared_container_dir:
        host_shared = args.shared_host_dir.expanduser().resolve()
        cont_shared = args.shared_container_dir.rstrip("/") or "/"
        container_name = args.container
    else:
        info = inspect_container(args.container)
        if not (info.get("State") or {}).get("Running"):
            raise RuntimeError(f"Container is not running: {args.container}")
        container_name = (info.get("Name") or "").lstrip("/") or args.container
        host_shared, cont_shared = resolve_shared_mount(
            info,
            shared_host_dir=args.shared_host_dir,
            shared_container_dir=args.shared_container_dir,
        )

    node_subdir = args.node_subdir.strip("/")
    host_node_dir = host_shared / node_subdir if node_subdir else host_shared
    cont_node_dir = (
        f"{cont_shared.rstrip('/')}/{node_subdir}" if node_subdir else cont_shared
    )

    uid = os.getuid()
    gid = os.getgid()
    try:
        username = pwd.getpwuid(uid).pw_name
    except KeyError:
        username = os.environ.get("USER", f"uid{uid}")

    watch_cfg_path = (
        args.watch_config.expanduser().resolve()
        if args.watch_config
        else host_node_dir / "watch.config.json"
    )
    watch_cmd = [
        *fp_prefix, "watch", "start",
        "--root", str(host_node_dir),
        "--vendor", args.vendor,
        "--devices", args.devices,
        "--config", str(watch_cfg_path),
    ]
    uid_sync_script = build_uid_sync_script(uid, gid, username)
    exec_cmd = build_exec_command(
        container=container_name,
        uid=uid,
        gid=gid,
        username=username,
        container_node_dir=cont_node_dir,
        container_shared_dir=cont_shared,
        command=user_cmd,
        workdir=args.workdir or cont_shared,
        extra_env=args.env,
        visible_devices=args.visible_devices,
        tty=args.tty,
    )

    plan = {
        "mode": "dry-run" if args.dry_run else "run",
        "container": container_name,
        "vendor": args.vendor,
        "devices": args.devices,
        "host_uid": uid,
        "host_gid": gid,
        "host_user": username,
        "shared_host_dir": str(host_shared),
        "shared_container_dir": cont_shared,
        "host_node_dir": str(host_node_dir),
        "container_node_dir": cont_node_dir,
        "watch_config": str(watch_cfg_path),
        "interval_ms": args.interval_ms,
        "sync_uid": not args.no_sync_uid,
        "ensure_flagprof": bool(args.ensure_flagprof),
        "watch_command": watch_cmd,
        "exec_command": exec_cmd,
    }
    if args.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    if args.ensure_flagprof:
        if str(TOOLS_DIR) not in sys.path:
            sys.path.insert(0, str(TOOLS_DIR))
        import install_in_container as fp_installer
        lock = fp_installer.load_package_lock()
        if args.from_source:
            fp_installer.install_source_in_container(
                container_name,
                args.flagprof_src or (REPO_ROOT / "FlagPerf" / "inference"),
                dist_name=lock["distribution"],
                expected_version=lock["version"],
            )
        else:
            whl = fp_installer.prepare_wheel(
                lock,
                wheel_dir=args.wheel_dir,
                allow_download=args.allow_download,
            )
            fp_installer.install_wheel_in_container(
                container_name,
                whl,
                dist_name=lock["distribution"],
                expected_version=lock["version"],
            )
    elif _command_uses_flagprof(user_cmd):
        probe = subprocess.run(
            ["docker", "exec", container_name, "python3", "-c", "import flagprof"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if probe.returncode != 0:
            raise RuntimeError(
                f"Container {container_name!r} does not have `flagprof` installed "
                "(FlagPerf is installed on demand rather than baked into base images).\n"
                "Re-run with `--ensure-flagprof` or install first via:\n"
                f"  python3 dev/performance/tools/install_in_container.py install --container {container_name}"
            )

    host_shared.mkdir(parents=True, exist_ok=True)
    host_node_dir.mkdir(parents=True, exist_ok=True)
    if args.watch_config is None:
        watch_cfg_path.write_text(
            json.dumps({"interval_ms": args.interval_ms}, indent=2) + "\n",
            encoding="utf-8",
        )

    if not args.skip_telemetry_check:
        check_cmd = [
            *fp_prefix, "telemetry", "check",
            "--vendor", args.vendor,
            "--devices", args.devices,
            "--json",
        ]
        check_proc = subprocess.run(
            check_cmd,
            env=fp_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=60,
            check=False,
        )
        if check_proc.returncode != 0:
            raise RuntimeError(
                "Host telemetry pre-check failed:\n"
                + (check_proc.stdout or "")
                + (check_proc.stderr or "")
            )
        (host_node_dir / "host-telemetry-check.json").write_text(
            check_proc.stdout, encoding="utf-8"
        )

    if not args.no_sync_uid:
        sync_proc = subprocess.run(
            ["docker", "exec", container_name, "bash", "-c", uid_sync_script],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=30,
            check=False,
        )
        if sync_proc.returncode != 0:
            raise RuntimeError(
                f"Failed to align host UID/GID inside {container_name}: {sync_proc.stdout}"
            )

    watch_log_path = (
        args.watch_log.expanduser().resolve()
        if args.watch_log
        else host_node_dir / "watch-host.log"
    )
    watch_log_path.parent.mkdir(parents=True, exist_ok=True)
    watch_log = watch_log_path.open("w", encoding="utf-8")
    watch_proc: subprocess.Popen[Any] | None = None
    interrupted = False

    def _handle_signal(signum: int, _frame: Any) -> None:
        nonlocal interrupted
        interrupted = True
        raise KeyboardInterrupt(f"received signal {signum}")

    prev_sigterm = signal.signal(signal.SIGTERM, _handle_signal)
    rc = 1
    try:
        watch_proc = subprocess.Popen(
            watch_cmd,
            env=fp_env,
            stdout=watch_log,
            stderr=subprocess.STDOUT,
        )
        status = wait_for_watch_running(
            watch_proc,
            fp_prefix,
            fp_env,
            host_node_dir,
            timeout_s=args.startup_timeout,
        )
        print(
            f"[host-watch] running (vendor={args.vendor}, devices={args.devices}, "
            f"host_node={host_node_dir}, container_node={cont_node_dir})",
            flush=True,
        )
        if args.pre_idle_seconds > 0:
            time.sleep(args.pre_idle_seconds)

        proc = subprocess.run(exec_cmd, check=False)
        rc = proc.returncode

        if args.post_idle_seconds > 0 and not interrupted:
            time.sleep(args.post_idle_seconds)
    except KeyboardInterrupt:
        rc = 130
    finally:
        signal.signal(signal.SIGTERM, prev_sigterm)
        if watch_proc is not None:
            stop_watch_process(watch_proc)
        watch_log.close()

    print(
        f"[host-watch] stopped (rc={rc}). Node telemetry saved under: {host_node_dir}\n"
        f"[host-watch] watch log: {watch_log_path}",
        flush=True,
    )
    return rc


def _command_uses_flagprof(command: Sequence[str]) -> bool:
    joined = " ".join(command)
    return "flagprof" in joined


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Cross-container wrapper for host-side `flagprof watch` telemetry + "
            "non-privileged container workloads (F05)."
        )
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_run = sub.add_parser(
        "run",
        help="start host `flagprof watch`, align container UID/GID, execute command, and stop watch cleanly",
    )
    p_run.add_argument("--container", required=True, help="running container name or ID")
    p_run.add_argument("--vendor", default="ascend", help="telemetry vendor (default: ascend)")
    p_run.add_argument(
        "--devices", required=True,
        help="host device IDs for `flagprof watch`, e.g. '0' or '4,6' or 'all'",
    )
    p_run.add_argument(
        "--shared-host-dir", type=Path,
        help="host directory bind-mounted read-write into --container",
    )
    p_run.add_argument(
        "--shared-container-dir",
        help="container path corresponding to --shared-host-dir (auto-detected from docker inspect when omitted)",
    )
    p_run.add_argument(
        "--node-subdir", default="node",
        help="subdirectory inside shared dir for flagprof watch root (default: node)",
    )
    p_run.add_argument(
        "--interval-ms", type=int, default=1000,
        help="telemetry sampling interval in ms when --watch-config is omitted (default: 1000)",
    )
    p_run.add_argument(
        "--watch-config", type=Path,
        help="optional explicit JSON config file passed to `flagprof watch start --config`",
    )
    p_run.add_argument("--watch-log", type=Path, help="optional path for host watch log")
    p_run.add_argument("--workdir", help="working directory inside container (defaults to shared container dir)")
    p_run.add_argument(
        "--visible-devices", default=None,
        help="optional ASCEND_RT_VISIBLE_DEVICES value passed to container exec (e.g. 0)",
    )
    p_run.add_argument(
        "-e", "--env", action="append", default=[],
        help="extra KEY=VALUE environment variable passed to `docker exec` (repeatable)",
    )
    p_run.add_argument("--pre-idle-seconds", type=float, default=2.0, help="idle baseline window before workload (default: 2.0s)")
    p_run.add_argument("--post-idle-seconds", type=float, default=2.0, help="idle tail window after workload (default: 2.0s)")
    p_run.add_argument("--startup-timeout", type=float, default=30.0, help="seconds to wait for watch running status")
    p_run.add_argument("--no-sync-uid", action="store_true", help="skip aligning host UID/GID in container /etc/passwd and /etc/group")
    p_run.add_argument("--skip-telemetry-check", action="store_true", help="skip `flagprof telemetry check` preflight")
    p_run.add_argument(
        "--ensure-flagprof", action="store_true",
        help="idempotently install locked flagperf-inference into --container before running the workload",
    )
    p_run.add_argument("--wheel-dir", type=Path, default=None, help="local wheel cache directory for --ensure-flagprof")
    p_run.add_argument("--allow-download", action="store_true", help="allow downloading locked wheel when --ensure-flagprof is set")
    p_run.add_argument("--from-source", action="store_true", help="install flagperf-inference from FlagPerf/inference source when --ensure-flagprof is set")
    p_run.add_argument("--flagprof-python", help="explicit host Python interpreter for running flagprof")
    p_run.add_argument("--flagprof-src", type=Path, help="explicit FlagPerf/inference directory when flagprof is not installed on host")
    p_run.add_argument("--tty", action="store_true", help="pass -it to docker exec")
    p_run.add_argument("--dry-run", action="store_true", help="print resolved JSON plan without starting watch or running docker exec")
    p_run.add_argument("command", nargs=argparse.REMAINDER, help="container command after `--`")
    p_run.set_defaults(handler=cmd_run)

    p_ov = sub.add_parser(
        "compose-override",
        help="generate a docker compose override YAML adding a shared read-write bind mount",
    )
    p_ov.add_argument("--service", default="runtime-infer", help="compose service name (default: runtime-infer)")
    p_ov.add_argument("--shared-host-dir", type=Path, required=True, help="host directory to bind-mount rw")
    p_ov.add_argument("--shared-container-dir", default="/workspace/shared", help="target mount path inside container")
    p_ov.add_argument("--container-name", help="optional container_name override")
    p_ov.add_argument("--out", type=Path, help="write YAML to file instead of stdout")
    p_ov.set_defaults(handler=cmd_compose_override)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
