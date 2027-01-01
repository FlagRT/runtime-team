#!/usr/bin/env python3
# Copyright 2026 FlagOS Contributors
# Licensed under the Apache License, Version 2.0.
"""On-demand installer & compose-override generator for locked FlagPerf artifacts.

Following the 2026-12-29 base-image policy (FlagPerf is not baked into team base
images; install/mount on demand at container startup), this stdlib-only tool reads
`dev/performance/package.lock.json` as the single source of truth and provides:

  1. `prepare`          : locate/download/offline-build the locked wheel & verify SHA-256.
  2. `install`          : idempotently install `flagperf-inference` (and optional
                          `accelerate==1.10.1` for TP2) into running container(s)
                          and/or the host Python environment with `--no-index --no-deps`.
  3. `compose-override` : emit a docker compose override YAML mounting the wheel cache
                          and/or the FlagPerf repo root (ENV-SPEC §3.4 compliant) without
                          modifying any locked `docker-compose.yml`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import tempfile
from typing import Any, Sequence
import urllib.request


TOOLS_DIR = Path(__file__).resolve().parent
PERF_DIR = TOOLS_DIR.parent
REPO_ROOT = PERF_DIR.parents[1]
DEFAULT_LOCK_PATH = PERF_DIR / "package.lock.json"
DEFAULT_BUILD_SCRIPT = TOOLS_DIR / "build_wheel.sh"
DEFAULT_FLAGPERF_DIR = REPO_ROOT / "FlagPerf"
DEFAULT_WHEEL_CACHE = Path.home() / ".cache" / "flagperf-wheels"

ACCELERATE_LOCK = {
    "distribution": "accelerate",
    "version": "1.10.1",
    "filename": "accelerate-1.10.1-py3-none-any.whl",
    "sha256": "3621cff60b9a27ce798857ece05e2b9f56fcc71631cfb31ccf71f0359c311f11",
    "url": (
        "https://files.pythonhosted.org/packages/25/18/"
        "f42c44d8f21b42654605568621c51065620c11a8431b5b4e131274e5e151/"
        "accelerate-1.10.1-py3-none-any.whl"
    ),
}

VERIFY_SNIPPET = """\
import importlib.metadata as md, json, sys
import flagprof
from flagprof.training import ObservationSession
dist_ver = md.version('flagperf-inference')
assert dist_ver == flagprof.__version__, f'version mismatch: {dist_ver} vs {flagprof.__version__}'
print(json.dumps({
    'distribution_version': dist_ver,
    'module_version': flagprof.__version__,
    'module_file': getattr(flagprof, '__file__', None),
    'torch_imported': 'torch' in sys.modules,
    'observation_session': ObservationSession.__name__,
}))
"""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_package_lock(path: Path = DEFAULT_LOCK_PATH) -> dict[str, Any]:
    resolved = path.expanduser().resolve()
    data = json.loads(resolved.read_text(encoding="utf-8"))
    for key in ("distribution", "version", "wheel"):
        if key not in data:
            raise RuntimeError(f"Invalid package lock {resolved}: missing {key!r}")
    for key in ("filename", "sha256", "url"):
        if key not in data["wheel"]:
            raise RuntimeError(f"Invalid package lock {resolved}: missing wheel.{key!r}")
    return data


def _download_with_sha256(url: str, dest: Path, expected_sha256: str) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".downloading")
    try:
        with urllib.request.urlopen(url, timeout=60) as resp, tmp.open("wb") as out:
            while True:
                chunk = resp.read(1 << 18)
                if not chunk:
                    break
                out.write(chunk)
        actual = sha256_file(tmp)
        if actual != expected_sha256:
            raise RuntimeError(
                f"Downloaded {dest.name} SHA-256 mismatch: expected {expected_sha256}, got {actual}"
            )
        tmp.replace(dest)
        return dest
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def find_cached_wheel(
    filename: str,
    expected_sha256: str,
    *,
    explicit_wheel: Path | None = None,
    wheel_dir: Path | None = None,
    extra_dirs: Sequence[Path] = (),
    verify_sha: bool = True,
) -> Path | None:
    if explicit_wheel is not None:
        candidate = explicit_wheel.expanduser().resolve()
        if not candidate.is_file():
            raise RuntimeError(f"Explicit wheel does not exist: {candidate}")
        if verify_sha:
            actual = sha256_file(candidate)
            if actual != expected_sha256:
                raise RuntimeError(
                    f"Wheel SHA-256 mismatch for {candidate}: "
                    f"expected {expected_sha256}, got {actual}"
                )
        return candidate

    search_dirs: list[Path] = []
    if wheel_dir is not None:
        search_dirs.append(wheel_dir.expanduser())
    search_dirs.extend([
        DEFAULT_WHEEL_CACHE,
        DEFAULT_FLAGPERF_DIR / "inference" / "dist",
        Path("/tmp/flagperf-wheels"),
        *extra_dirs,
    ])
    seen: set[Path] = set()
    for directory in search_dirs:
        resolved_dir = directory.resolve()
        if resolved_dir in seen or not resolved_dir.is_dir():
            continue
        seen.add(resolved_dir)
        cand = resolved_dir / filename
        if not cand.is_file():
            continue
        if not verify_sha or sha256_file(cand) == expected_sha256:
            return cand
    return None


def prepare_wheel(
    lock: dict[str, Any],
    *,
    explicit_wheel: Path | None = None,
    wheel_dir: Path | None = None,
    allow_download: bool = False,
    auto_build: bool = True,
    verify_sha: bool = True,
    build_script: Path = DEFAULT_BUILD_SCRIPT,
) -> Path:
    filename = lock["wheel"]["filename"]
    expected_sha = lock["wheel"]["sha256"]
    cached = find_cached_wheel(
        filename,
        expected_sha,
        explicit_wheel=explicit_wheel,
        wheel_dir=wheel_dir,
        verify_sha=verify_sha,
    )
    if cached is not None:
        return cached

    target_dir = (wheel_dir or DEFAULT_WHEEL_CACHE).expanduser().resolve()
    target_path = target_dir / filename

    if allow_download:
        return _download_with_sha256(lock["wheel"]["url"], target_path, expected_sha)

    if auto_build and build_script.is_file():
        target_dir.mkdir(parents=True, exist_ok=True)
        build_env = dict(os.environ)
        sde = (lock.get("build") or {}).get("SOURCE_DATE_EPOCH")
        if sde is not None:
            build_env["SOURCE_DATE_EPOCH"] = str(sde)
        proc = subprocess.run(
            ["bash", str(build_script), "--out", str(target_dir), "--ref", lock["tag"]],
            env=build_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and target_path.is_file():
            if not verify_sha or sha256_file(target_path) == expected_sha:
                return target_path
        raise RuntimeError(
            f"Offline wheel build via {build_script} did not produce {target_path} "
            f"(rc={proc.returncode}).\n{proc.stdout[-1200:]}\n"
            "Options: pass --wheel <path>, --allow-download, or --from-source."
        )

    raise RuntimeError(
        f"Locked wheel {filename} (sha256={expected_sha[:12]}…) not found in local cache. "
        "Pass --wheel <path>, --allow-download, --auto-build (default), or --from-source."
    )


def prepare_accelerate_wheel(
    *,
    explicit_wheel: Path | None = None,
    wheel_dir: Path | None = None,
    allow_download: bool = False,
    verify_sha: bool = True,
) -> Path:
    cached = find_cached_wheel(
        ACCELERATE_LOCK["filename"],
        ACCELERATE_LOCK["sha256"],
        explicit_wheel=explicit_wheel,
        wheel_dir=wheel_dir,
        verify_sha=verify_sha,
    )
    if cached is not None:
        return cached
    target_dir = (wheel_dir or DEFAULT_WHEEL_CACHE).expanduser().resolve()
    target_path = target_dir / ACCELERATE_LOCK["filename"]
    if allow_download:
        return _download_with_sha256(
            ACCELERATE_LOCK["url"], target_path, ACCELERATE_LOCK["sha256"]
        )
    raise RuntimeError(
        f"Companion wheel {ACCELERATE_LOCK['filename']} "
        f"(sha256={ACCELERATE_LOCK['sha256'][:12]}…) not found in local cache. "
        "Pass --accelerate-wheel <path> or --allow-download."
    )


def inspect_running_container(container: str) -> dict[str, Any]:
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
        raise RuntimeError(f"docker inspect returned no metadata for {container!r}")
    info = records[0]
    if not (info.get("State") or {}).get("Running"):
        raise RuntimeError(f"Container is not running: {container}")
    return info


def container_dist_version(container: str, dist_name: str, *, python_bin: str = "python3") -> str | None:
    proc = subprocess.run(
        [
            "docker", "exec", container, python_bin, "-c",
            f"import importlib.metadata as m; print(m.version({dist_name!r}))",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip() or None


def host_dist_version(dist_name: str, *, python_bin: str = sys.executable) -> str | None:
    proc = subprocess.run(
        [
            python_bin, "-c",
            f"import importlib.metadata as m; print(m.version({dist_name!r}))",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip() or None


def install_wheel_in_container(
    container: str,
    wheel_path: Path,
    *,
    dist_name: str,
    expected_version: str,
    python_bin: str = "python3",
    force: bool = False,
    verify_flagprof: bool = True,
) -> dict[str, Any]:
    current = container_dist_version(container, dist_name, python_bin=python_bin)
    action = "skipped"
    if current != expected_version or force:
        remote_dir = f"/tmp/fp-install-{os.getpid()}"
        remote_tmp = f"{remote_dir}/{wheel_path.name}"
        try:
            subprocess.run(
                ["docker", "exec", container, "mkdir", "-p", remote_dir],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            subprocess.run(
                ["docker", "cp", str(wheel_path), f"{container}:{remote_tmp}"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            pip_cmd = [
                "docker", "exec", container, python_bin, "-m", "pip", "install",
                "--no-index", "--no-deps", "--no-cache-dir",
            ]
            if force:
                pip_cmd.append("--force-reinstall")
            pip_cmd.append(remote_tmp)
            proc = subprocess.run(
                pip_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"pip install failed inside {container} (rc={proc.returncode}):\n{proc.stdout}"
                )
            action = "installed" if current is None else "reinstalled"
        finally:
            subprocess.run(
                ["docker", "exec", container, "rm", "-rf", remote_dir],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

    result: dict[str, Any] = {
        "target": f"container:{container}",
        "distribution": dist_name,
        "version": expected_version,
        "previous_version": current,
        "action": action,
        "source": str(wheel_path),
    }
    if verify_flagprof:
        vproc = subprocess.run(
            [
                "docker", "exec", "-e", "PYTHONSAFEPATH=1", "-w", "/tmp",
                container, python_bin, "-c", VERIFY_SNIPPET,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        if vproc.returncode != 0:
            raise RuntimeError(
                f"Post-install verification failed inside {container}:\n{vproc.stderr or vproc.stdout}"
            )
        result["verified"] = json.loads(vproc.stdout.strip().splitlines()[-1])
        if result["verified"].get("torch_imported"):
            raise RuntimeError(f"Unexpected torch import during flagprof load inside {container}")
    else:
        got = container_dist_version(container, dist_name, python_bin=python_bin)
        if got != expected_version:
            raise RuntimeError(
                f"Post-install version mismatch for {dist_name} in {container}: "
                f"expected {expected_version}, got {got}"
            )
        result["verified"] = {"distribution_version": got}
    return result


def install_source_in_container(
    container: str,
    src_dir: Path,
    *,
    dist_name: str,
    expected_version: str | None = None,
    python_bin: str = "python3",
    force: bool = False,
) -> dict[str, Any]:
    resolved_src = src_dir.expanduser().resolve()
    if not (resolved_src / "pyproject.toml").is_file() or not (resolved_src / "flagprof").is_dir():
        raise RuntimeError(f"Invalid FlagPerf/inference source directory: {resolved_src}")

    current = container_dist_version(container, dist_name, python_bin=python_bin)
    action = "skipped"
    if current is None or (expected_version and current != expected_version) or force:
        excluded = {"__pycache__", ".git", "results", "dist", "build", ".pytest_cache"}

        def _filter(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
            parts = Path(info.name).parts
            if any(part in excluded or part.endswith(".egg-info") for part in parts) or info.name.endswith(".pyc"):
                return None
            return info

        remote_root = f"/tmp/fp-src-{os.getpid()}"
        remote_tar = f"{remote_root}.tar"
        with tempfile.NamedTemporaryFile(prefix="fp-src-", suffix=".tar", delete=False) as tmp:
            local_tar = Path(tmp.name)
        try:
            with tarfile.open(local_tar, "w") as archive:
                archive.add(resolved_src, arcname=".", filter=_filter)
            subprocess.run(
                ["docker", "cp", str(local_tar), f"{container}:{remote_tar}"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            install_flags = "--no-index --no-deps --no-build-isolation --no-cache-dir"
            if force:
                install_flags += " --force-reinstall"
            cmd = (
                f"set -euo pipefail; mkdir -p {shlex.quote(remote_root)}; "
                f"tar -xf {shlex.quote(remote_tar)} -C {shlex.quote(remote_root)}; "
                f"{shlex.quote(python_bin)} -m pip install {install_flags} {shlex.quote(remote_root)}"
            )
            proc = subprocess.run(
                ["docker", "exec", container, "bash", "-c", cmd],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Source install failed inside {container} (rc={proc.returncode}):\n{proc.stdout}"
                )
            action = "installed-from-source" if current is None else "reinstalled-from-source"
        finally:
            local_tar.unlink(missing_ok=True)
            subprocess.run(
                ["docker", "exec", container, "rm", "-rf", remote_root, remote_tar],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

    vproc = subprocess.run(
        [
            "docker", "exec", "-e", "PYTHONSAFEPATH=1", "-w", "/tmp",
            container, python_bin, "-c", VERIFY_SNIPPET,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if vproc.returncode != 0:
        raise RuntimeError(
            f"Post-install verification failed inside {container}:\n{vproc.stderr or vproc.stdout}"
        )
    verified = json.loads(vproc.stdout.strip().splitlines()[-1])
    return {
        "target": f"container:{container}",
        "distribution": dist_name,
        "version": verified["distribution_version"],
        "previous_version": current,
        "action": action,
        "source": str(resolved_src),
        "verified": verified,
    }


def install_wheel_on_host(
    wheel_path: Path,
    *,
    dist_name: str,
    expected_version: str,
    python_bin: str = sys.executable,
    force: bool = False,
) -> dict[str, Any]:
    current = host_dist_version(dist_name, python_bin=python_bin)
    action = "skipped"
    if current != expected_version or force:
        pip_cmd = [
            python_bin, "-m", "pip", "install",
            "--user", "--no-index", "--no-deps", "--no-cache-dir",
        ]
        if force:
            pip_cmd.append("--force-reinstall")
        pip_cmd.append(str(wheel_path))
        proc = subprocess.run(
            pip_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Host pip install failed (rc={proc.returncode}):\n{proc.stdout}")
        action = "installed" if current is None else "reinstalled"
    vproc = subprocess.run(
        [python_bin, "-c", VERIFY_SNIPPET],
        cwd="/tmp",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if vproc.returncode != 0:
        raise RuntimeError(f"Host post-install verification failed:\n{vproc.stderr or vproc.stdout}")
    verified = json.loads(vproc.stdout.strip().splitlines()[-1])
    return {
        "target": "host",
        "distribution": dist_name,
        "version": expected_version,
        "previous_version": current,
        "action": action,
        "source": str(wheel_path),
        "verified": verified,
    }


def format_startup_compose_override(
    lock: dict[str, Any],
    *,
    service: str = "runtime-infer",
    mode: str = "wheel",
    wheel_dir: Path = DEFAULT_WHEEL_CACHE,
    flagperf_dir: Path = DEFAULT_FLAGPERF_DIR,
    shared_host_dir: Path | None = None,
    shared_container_dir: str = "/workspace/shared",
    container_name: str | None = None,
    with_accelerate: bool = False,
    entrypoint_cmd: str = "exec sleep infinity",
    python_bin: str = "python3",
) -> str:
    """Emit a docker compose override YAML for on-demand wheel install and/or repo mount."""
    if mode not in ("wheel", "repo", "both"):
        raise ValueError(f"Unsupported compose-override mode: {mode!r}")

    volumes: list[tuple[str, str, bool]] = []
    if mode in ("wheel", "both"):
        volumes.append((str(wheel_dir.expanduser().resolve()), "/opt/flagperf-wheels", True))
    if mode in ("repo", "both"):
        # ENV-SPEC §3.4: mount the FlagPerf git repository root, never an arbitrary subdirectory.
        volumes.append((str(flagperf_dir.expanduser().resolve()), "/workspace/FlagPerf", True))
    if shared_host_dir is not None:
        volumes.append((str(shared_host_dir.expanduser().resolve()), shared_container_dir, False))

    lines = [
        "# Generated by dev/performance/tools/install_in_container.py (FlagPerf on-demand overlay).",
        "# Use alongside a locked env compose file without modifying the locked docker-compose.yml:",
        "#   docker compose -f <env-dir>/docker-compose.yml -f <this-file> up -d",
        "services:",
        f"  {service}:",
    ]
    if container_name:
        lines.append(f"    container_name: {container_name}")
    lines.append("    volumes:")
    for src, dst, ro in volumes:
        lines.extend([
            "      - type: bind",
            f"        source: {src}",
            f"        target: {dst}",
            f"        read_only: {'true' if ro else 'false'}",
        ])

    if mode in ("wheel", "both"):
        whl = lock["wheel"]["filename"]
        dist = lock["distribution"]
        install_lines = [
            f"{python_bin} -m pip show {dist} >/dev/null 2>&1 || \\",
            f"  {python_bin} -m pip install --no-index --no-deps --no-cache-dir /opt/flagperf-wheels/{whl}",
        ]
        if with_accelerate:
            acc_whl = ACCELERATE_LOCK["filename"]
            install_lines.extend([
                f"{python_bin} -m pip show accelerate >/dev/null 2>&1 || \\",
                f"  {python_bin} -m pip install --no-index --no-deps --no-cache-dir /opt/flagperf-wheels/{acc_whl}",
            ])
        install_lines.append(entrypoint_cmd)
        lines.extend([
            "    command:",
            "      - bash",
            "      - -ec",
            "      - |",
            *[f"        {line}" for line in install_lines],
        ])
    return "\n".join(lines) + "\n"


def cmd_prepare(args: argparse.Namespace) -> int:
    lock = load_package_lock(args.lock)
    wheel = prepare_wheel(
        lock,
        explicit_wheel=args.wheel,
        wheel_dir=args.wheel_dir,
        allow_download=args.allow_download,
        auto_build=not args.no_auto_build,
        verify_sha=not args.skip_sha_check,
    )
    out: dict[str, Any] = {
        "distribution": lock["distribution"],
        "version": lock["version"],
        "wheel": str(wheel),
        "sha256": sha256_file(wheel),
    }
    if args.with_accelerate:
        acc = prepare_accelerate_wheel(
            explicit_wheel=args.accelerate_wheel,
            wheel_dir=args.wheel_dir,
            allow_download=args.allow_download,
            verify_sha=not args.skip_sha_check,
        )
        out["accelerate_wheel"] = str(acc)
        out["accelerate_sha256"] = sha256_file(acc)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    if not args.container and not args.host:
        raise RuntimeError("Specify at least one target: --container <name> and/or --host")
    lock = load_package_lock(args.lock)
    dist = lock["distribution"]
    version = lock["version"]

    plan = {
        "mode": "dry-run" if args.dry_run else "install",
        "distribution": dist,
        "version": version,
        "lock_path": str(args.lock.expanduser().resolve()),
        "containers": list(args.container or []),
        "host": bool(args.host),
        "from_source": bool(args.from_source),
        "with_accelerate": bool(args.with_accelerate),
        "wheel_filename": lock["wheel"]["filename"],
        "wheel_sha256": lock["wheel"]["sha256"],
    }
    if args.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    wheel_path: Path | None = None
    if not args.from_source:
        wheel_path = prepare_wheel(
            lock,
            explicit_wheel=args.wheel,
            wheel_dir=args.wheel_dir,
            allow_download=args.allow_download,
            auto_build=not args.no_auto_build,
            verify_sha=not args.skip_sha_check,
        )
    acc_wheel: Path | None = None
    if args.with_accelerate:
        acc_wheel = prepare_accelerate_wheel(
            explicit_wheel=args.accelerate_wheel,
            wheel_dir=args.wheel_dir,
            allow_download=args.allow_download,
            verify_sha=not args.skip_sha_check,
        )

    results: list[dict[str, Any]] = []
    for container in args.container or []:
        inspect_running_container(container)
        if args.from_source:
            results.append(
                install_source_in_container(
                    container,
                    args.flagperf_src,
                    dist_name=dist,
                    expected_version=version,
                    python_bin=args.python,
                    force=args.force,
                )
            )
        else:
            assert wheel_path is not None
            results.append(
                install_wheel_in_container(
                    container,
                    wheel_path,
                    dist_name=dist,
                    expected_version=version,
                    python_bin=args.python,
                    force=args.force,
                    verify_flagprof=True,
                )
            )
        if acc_wheel is not None:
            results.append(
                install_wheel_in_container(
                    container,
                    acc_wheel,
                    dist_name=ACCELERATE_LOCK["distribution"],
                    expected_version=ACCELERATE_LOCK["version"],
                    python_bin=args.python,
                    force=args.force,
                    verify_flagprof=False,
                )
            )

    if args.host:
        if args.from_source:
            raise RuntimeError("--host currently requires wheel mode (omit --from-source)")
        assert wheel_path is not None
        results.append(
            install_wheel_on_host(
                wheel_path,
                dist_name=dist,
                expected_version=version,
                python_bin=args.host_python or sys.executable,
                force=args.force,
            )
        )

    print(json.dumps({"status": "ok", "results": results}, ensure_ascii=False, indent=2))
    return 0


def cmd_compose_override(args: argparse.Namespace) -> int:
    lock = load_package_lock(args.lock)
    text = format_startup_compose_override(
        lock,
        service=args.service,
        mode=args.mode,
        wheel_dir=args.wheel_dir,
        flagperf_dir=args.flagperf_dir,
        shared_host_dir=args.shared_host_dir,
        shared_container_dir=args.shared_container_dir,
        container_name=args.container_name,
        with_accelerate=args.with_accelerate,
        entrypoint_cmd=args.entrypoint_cmd,
        python_bin=args.python,
    )
    if args.out:
        out_path = args.out.expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote compose override: {out_path}")
    else:
        print(text, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "On-demand installer and compose-override generator for locked "
            "flagperf-inference artifacts (container-startup-install policy)."
        )
    )
    parser.add_argument(
        "--lock", type=Path, default=DEFAULT_LOCK_PATH,
        help=f"path to package.lock.json (default: {DEFAULT_LOCK_PATH})",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_prep = sub.add_parser("prepare", help="prepare & verify locked wheel in local cache")
    p_prep.add_argument("--wheel", type=Path, help="explicit path to flagperf-inference wheel")
    p_prep.add_argument("--wheel-dir", type=Path, default=DEFAULT_WHEEL_CACHE, help="wheel cache directory")
    p_prep.add_argument("--allow-download", action="store_true", help="download wheel from Release URL when missing")
    p_prep.add_argument("--no-auto-build", action="store_true", help="do not invoke tools/build_wheel.sh offline")
    p_prep.add_argument("--skip-sha-check", action="store_true", help="skip SHA-256 verification (for local dev wheels)")
    p_prep.add_argument("--with-accelerate", action="store_true", help="also prepare companion accelerate==1.10.1 wheel")
    p_prep.add_argument("--accelerate-wheel", type=Path, help="explicit path to accelerate wheel")
    p_prep.set_defaults(handler=cmd_prepare)

    p_inst = sub.add_parser("install", help="idempotently install flagperf-inference into container(s) and/or host")
    p_inst.add_argument("--container", action="append", help="running container name or ID (repeatable)")
    p_inst.add_argument("--host", action="store_true", help="also install for current host user (--user)")
    p_inst.add_argument("--wheel", type=Path, help="explicit path to flagperf-inference wheel")
    p_inst.add_argument("--wheel-dir", type=Path, default=DEFAULT_WHEEL_CACHE, help="wheel cache directory")
    p_inst.add_argument("--allow-download", action="store_true", help="allow downloading locked wheel from GitHub Release")
    p_inst.add_argument("--no-auto-build", action="store_true", help="do not invoke tools/build_wheel.sh offline")
    p_inst.add_argument("--from-source", action="store_true", help="install offline directly from FlagPerf/inference source directory")
    p_inst.add_argument("--flagperf-src", type=Path, default=DEFAULT_FLAGPERF_DIR / "inference", help="FlagPerf/inference source path for --from-source")
    p_inst.add_argument("--with-accelerate", action="store_true", help="also install companion accelerate==1.10.1 (for TP2)")
    p_inst.add_argument("--accelerate-wheel", type=Path, help="explicit path to accelerate wheel")
    p_inst.add_argument("--python", default="python3", help="Python binary inside target container (default: python3)")
    p_inst.add_argument("--host-python", default=None, help="host Python binary when --host is set")
    p_inst.add_argument("--force", action="store_true", help="reinstall even when expected version is already present")
    p_inst.add_argument("--skip-sha-check", action="store_true", help="skip SHA-256 verification")
    p_inst.add_argument("--dry-run", action="store_true", help="print install plan JSON without touching Docker or pip")
    p_inst.set_defaults(handler=cmd_install)

    p_ov = sub.add_parser("compose-override", help="generate docker compose override YAML for startup install/mount")
    p_ov.add_argument("--service", default="runtime-infer", help="compose service name (default: runtime-infer)")
    p_ov.add_argument("--mode", choices=("wheel", "repo", "both"), default="wheel", help="wheel (startup pip install), repo (ro FlagPerf mount), or both")
    p_ov.add_argument("--wheel-dir", type=Path, default=DEFAULT_WHEEL_CACHE, help="host wheel directory to mount read-only")
    p_ov.add_argument("--flagperf-dir", type=Path, default=DEFAULT_FLAGPERF_DIR, help="host FlagPerf git repository root (ENV-SPEC §3.4)")
    p_ov.add_argument("--shared-host-dir", type=Path, help="optional host directory bind-mounted rw for watch/artifacts")
    p_ov.add_argument("--shared-container-dir", default="/workspace/shared", help="container target for --shared-host-dir")
    p_ov.add_argument("--container-name", help="optional container_name override")
    p_ov.add_argument("--with-accelerate", action="store_true", help="also install accelerate==1.10.1 at container startup")
    p_ov.add_argument("--entrypoint-cmd", default="exec sleep infinity", help="command appended after startup pip install")
    p_ov.add_argument("--python", default="python3", help="Python binary inside container")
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
