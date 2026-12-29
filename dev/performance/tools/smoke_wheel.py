#!/usr/bin/env python3
"""Verify offline container-startup installation of flagperf-inference wheel on locked team images.

Runs short-lived, device-free, network-isolated containers (--network=none --runtime=runc)
against one or more locked team images and verifies:
  1. Parent image does not preinstall flagperf-inference.
  2. Offline `pip install --no-index --no-deps --no-cache-dir` adds ONLY flagperf-inference
     with zero dependency drift on any parent package.
  3. Under PYTHONSAFEPATH=1 from cwd=/tmp (no source checkout, no PYTHONPATH):
     - distribution version == flagprof.__version__ == expected_version
     - module loaded from image site-packages, owned by distribution, RECORD hash matches
     - zero shadow_paths
     - importing flagprof and flagprof.training.ObservationSession does not import torch
     - all 6 vendor contracts, workflow templates, and report static assets exist in site-packages
     - existing baked runtime components remain importable from image site-packages
  4. Installed CLI entrypoints (flagprof --version, init --list, telemetry check --help,
     python -m flagprof.training --help, flagprof-make-ctr --help, etc.) succeed.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import importlib
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import site
import subprocess
import sys
import sysconfig
import tempfile

DEFAULT_IMAGES = (
    "flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64",
    "flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64",
)
DEFAULT_PYTHON_BIN = "/usr/local/python3.11.15/bin/python3"
EXISTING_BAKED = (
    ("flagos-device-context", "runtime", "__component_version__"),
    ("flagmemory", "flagmemory", "__version__"),
    ("flagrt-framework-adapter", "flagrt_adapter", None),
)
RESULT_PREFIX = "FLAGPERF_WHEEL_SMOKE="


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _site_roots() -> list[Path]:
    roots = {Path(sysconfig.get_path(key)).resolve() for key in ("purelib", "platlib")}
    for p in site.getsitepackages():
        rp = Path(p).resolve()
        if rp.name == "site-packages":
            roots.add(rp)
    return sorted(roots)


def _pip_freeze_map() -> dict[str, str]:
    out = subprocess.check_output(
        [sys.executable, "-m", "pip", "list", "--format=json"], text=True
    )
    return {item["name"].lower(): item["version"] for item in json.loads(out)}


def _probe_safe_path(expected_version: str) -> dict:
    """Run inside a clean child python with PYTHONSAFEPATH=1 and cwd=/tmp."""
    roots = _site_roots()
    paths = [Path(entry or ".").resolve() for entry in sys.path]
    shadow_paths = [
        str(p)
        for p in paths
        if p not in roots and ((p / "flagprof").exists() or (p / "flagprof.py").exists())
    ]

    dists = list(metadata.distributions(name="flagperf-inference"))
    if len(dists) != 1:
        raise ValueError(f"expected 1 flagperf-inference distribution, got {len(dists)}")
    dist = dists[0]

    import flagprof
    from flagprof.training import ObservationSession

    torch_imported_on_load = "torch" in sys.modules
    obs = ObservationSession()
    if obs.enabled:
        raise ValueError("ObservationSession should be disabled when FLAGPROF_TRAIN_OBSERVE is unset")
    sentinel = object()
    with obs:
        with obs.phase("forward", step=0):
            pass
        if obs.register_model(sentinel) is not sentinel:
            raise ValueError("ObservationSession.register_model no-op mismatch")
    torch_imported_after_noop = "torch" in sys.modules

    module_path = Path(flagprof.__file__).resolve(strict=True)
    in_site_packages = any(root in module_path.parents for root in roots)
    owned = next(
        (entry for entry in (dist.files or ()) if entry.locate().resolve() == module_path),
        None,
    )
    record_hash_match = False
    if owned is not None and owned.hash is not None:
        digest = hashlib.new(owned.hash.mode, module_path.read_bytes()).digest()
        encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        record_hash_match = encoded == owned.hash.value

    from flagprof.vendors import adapter, vendor_names

    vendors = {}
    for vendor in vendor_names():
        importer = adapter(vendor, "importer")
        contracts = Path(importer.__file__).resolve().with_name("contracts")
        lock_file = contracts / "revisions.lock.json"
        if not lock_file.is_file():
            raise ValueError(f"missing vendor contract lock for {vendor}: {lock_file}")
        vendors[vendor] = str(importer.device_taxonomy().version)

    pkg_dir = module_path.parent
    required_assets = [
        "vendors/validation-index.json",
        "targets/model_registry.json",
        "workflow/templates/quickstart.yaml",
        "workflow/templates/tp2_launch.yaml",
        "workflow/templates/compare_components.yaml",
        "report/assets/report.css",
        "report/assets/report.js",
    ]
    missing_assets = [rel for rel in required_assets if not (pkg_dir / rel).is_file()]
    if missing_assets:
        raise ValueError(f"missing package data files: {missing_assets}")

    # Verify coexistence with already-baked runtime components
    coexistence = {}
    for dist_name, mod_name, ver_attr in EXISTING_BAKED:
        found = list(metadata.distributions(name=dist_name))
        if not found:
            coexistence[dist_name] = {"present": False}
            continue
        mod = importlib.import_module(mod_name)
        mod_path = Path(mod.__file__).resolve(strict=True)
        coexistence[dist_name] = {
            "present": True,
            "version": found[0].version,
            "module_version": getattr(mod, ver_attr, None) if ver_attr else None,
            "module_path": str(mod_path),
            "in_site_packages": any(root in mod_path.parents for root in roots),
        }

    # Check installed CLI entrypoints
    cli_checks = {}
    scripts_dir = Path(sys.executable).resolve().parent
    flagprof_bin = str(scripts_dir / "flagprof")
    tmp_init = Path(tempfile.mkdtemp(prefix="fp-smoke-init-", dir="/tmp"))
    try:
        commands = {
            "version": [flagprof_bin, "--version"],
            "init_list": [flagprof_bin, "init", "--list"],
            "init_quickstart": [flagprof_bin, "init", "--template", "quickstart", "-o", str(tmp_init / "flagprof.yaml")],
            "init_cpu_demo": [flagprof_bin, "init", "--template", "cpu-demo", "-o", str(tmp_init / "cpu_demo.yaml")],
            "run_cpu_demo": [flagprof_bin, "run", str(tmp_init / "cpu_demo.yaml"), "--out", str(tmp_init / "cpu-job"), "--json", "--progress", "plain"],
            "telemetry_help": [flagprof_bin, "telemetry", "check", "--help"],
            "training_module_help": [sys.executable, "-P", "-B", "-m", "flagprof.training", "--help"],
            "make_ctr_help": [str(scripts_dir / "flagprof-make-ctr"), "--help"],
            "batch_help": [str(scripts_dir / "flagprof-batch"), "--help"],
            "op_micro_help": [str(scripts_dir / "flagprof-op-micro"), "--help"],
        }
        clean_env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "FLAGPROF_TRAIN_OBSERVE")}
        clean_env["PYTHONSAFEPATH"] = "1"
        clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
        clean_env["TORCH_DEVICE_BACKEND_AUTOLOAD"] = "0"
        for key, cmd in commands.items():
            proc = subprocess.run(cmd, cwd="/tmp", env=clean_env, capture_output=True, text=True, timeout=120)
            cli_checks[key] = {
                "rc": proc.returncode,
                "stdout_head": proc.stdout.strip().splitlines()[:2],
                "stderr_head": proc.stderr.strip().splitlines()[:2],
            }
            if proc.returncode != 0:
                raise ValueError(f"CLI check {key} failed rc={proc.returncode}: {proc.stderr}")
        if cli_checks["version"]["stdout_head"] != [f"flagprof {expected_version}"]:
            raise ValueError(f"unexpected flagprof --version output: {cli_checks['version']}")
        if not (tmp_init / "flagprof.yaml").is_file():
            raise ValueError("flagprof init did not create flagprof.yaml")
        report_html = tmp_init / "cpu-job/report/report.html"
        if not report_html.is_file() or report_html.stat().st_size == 0:
            raise ValueError(f"cpu-demo workflow did not produce non-empty report.html: {report_html}")
        cli_checks["run_cpu_demo"]["report_html_bytes"] = report_html.stat().st_size
    finally:
        shutil.rmtree(tmp_init, ignore_errors=True)

    result = {
        "safe_path": bool(sys.flags.safe_path),
        "cwd": str(Path.cwd()),
        "interpreter": sys.executable,
        "distribution_version": dist.version,
        "module_version": flagprof.__version__,
        "version_match": dist.version == expected_version and flagprof.__version__ == expected_version,
        "module_path": str(module_path),
        "in_site_packages": in_site_packages,
        "owned_by_distribution": owned is not None,
        "record_hash_match": record_hash_match,
        "shadow_paths": shadow_paths,
        "torch_imported_on_load": torch_imported_on_load,
        "torch_imported_after_noop": torch_imported_after_noop,
        "vendors": vendors,
        "coexistence": coexistence,
        "cli_checks": cli_checks,
    }
    ok = (
        result["safe_path"]
        and result["version_match"]
        and result["in_site_packages"]
        and result["owned_by_distribution"]
        and result["record_hash_match"]
        and not result["shadow_paths"]
        and not result["torch_imported_on_load"]
        and not result["torch_imported_after_noop"]
        and len(vendors) == 6
        and all(
            (not item["present"]) or item["in_site_packages"]
            for item in coexistence.values()
        )
    )
    result["overall"] = "PASS" if ok else "FAIL"
    return result


def container_driver(wheel_path: str, expected_version: str) -> int:
    payload: dict = {"overall": "FAIL"}
    try:
        # 1. Confirm parent image does not preinstall flagperf-inference
        parent_show = subprocess.run(
            [sys.executable, "-m", "pip", "show", "flagperf-inference"],
            capture_output=True, text=True, check=False,
        )
        parent_absent = (
            parent_show.returncode == 1
            and not parent_show.stdout.strip()
            and "flagperf-inference" in parent_show.stderr
        )
        payload["parent_absent"] = parent_absent
        if not parent_absent:
            raise ValueError("parent image already has flagperf-inference installed")

        before_pkgs = _pip_freeze_map()

        # 2. Offline --no-deps install
        install = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "--no-cache-dir", wheel_path],
            capture_output=True, text=True, check=False,
        )
        payload["install"] = {
            "rc": install.returncode,
            "stdout": install.stdout.strip(),
            "stderr": install.stderr.strip(),
        }
        if install.returncode != 0:
            raise ValueError(f"pip install failed: {install.stderr}")

        after_pkgs = _pip_freeze_map()
        added = {k: v for k, v in after_pkgs.items() if k not in before_pkgs}
        removed = {k: v for k, v in before_pkgs.items() if k not in after_pkgs}
        changed = {
            k: {"before": before_pkgs[k], "after": after_pkgs[k]}
            for k in before_pkgs
            if k in after_pkgs and before_pkgs[k] != after_pkgs[k]
        }
        payload["package_diff"] = {"added": added, "removed": removed, "changed": changed}
        if added != {"flagperf-inference": expected_version} or removed or changed:
            raise ValueError(f"unexpected package diff: {payload['package_diff']}")

        # 3. Fresh subprocess with PYTHONSAFEPATH=1 from /tmp
        clean_env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "FLAGPROF_TRAIN_OBSERVE")}
        clean_env["PYTHONSAFEPATH"] = "1"
        clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
        clean_env["TORCH_DEVICE_BACKEND_AUTOLOAD"] = "0"
        probe_proc = subprocess.run(
            [sys.executable, "-P", "-B", "/tmp/smoke_wheel.py", "--internal-safe-probe", expected_version],
            cwd="/tmp", env=clean_env, capture_output=True, text=True, check=False,
        )
        if probe_proc.returncode != 0:
            raise ValueError(f"safe-path probe failed rc={probe_proc.returncode}: {probe_proc.stderr or probe_proc.stdout}")
        probe_line = next(
            (line[len(RESULT_PREFIX):] for line in probe_proc.stdout.splitlines() if line.startswith(RESULT_PREFIX)),
            None,
        )
        if not probe_line:
            raise ValueError("safe-path probe emitted no result payload")
        probe_data = json.loads(probe_line)
        payload["safe_probe"] = probe_data
        payload["overall"] = probe_data["overall"]
    except Exception as exc:
        payload["error"] = f"{type(exc).__name__}: {exc}"
        payload["overall"] = "FAIL"

    print(RESULT_PREFIX + json.dumps(payload, ensure_ascii=False))
    return 0 if payload["overall"] == "PASS" else 1


def run_host(args: argparse.Namespace) -> int:
    wheel = Path(args.wheel).resolve(strict=True)
    wheel_sha = sha256_file(wheel)
    script = Path(__file__).resolve()
    images = args.image or list(DEFAULT_IMAGES)
    report: dict = {
        "schema": "flagrt.wheel-smoke/v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "wheel": {
            "filename": wheel.name,
            "sha256": wheel_sha,
            "size_bytes": wheel.stat().st_size,
        },
        "expected_version": args.expected_version,
        "python_bin": args.python_bin,
        "images": {},
        "overall": "FAIL",
    }

    all_ok = True
    for ref in images:
        insp = json.loads(subprocess.check_output(["docker", "image", "inspect", ref], text=True))[0]
        image_id = insp["Id"]
        cmd = [
            "docker", "run", "--rm", "--network=none", "--pull=never", "--runtime=runc",
            "--env", "TORCH_DEVICE_BACKEND_AUTOLOAD=0",
            "--volume", f"{wheel}:/tmp/flagperf-wheel/{wheel.name}:ro",
            "--volume", f"{script}:/tmp/smoke_wheel.py:ro",
            "--entrypoint", args.python_bin,
            image_id,
            "/tmp/smoke_wheel.py", "--internal-container-driver",
            f"/tmp/flagperf-wheel/{wheel.name}", args.expected_version,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=240)
        entry: dict = {"ref": ref, "id": image_id, "rc": proc.returncode, "overall": "FAIL"}
        for line in proc.stdout.splitlines():
            if line.startswith(RESULT_PREFIX):
                entry.update(json.loads(line[len(RESULT_PREFIX):]))
                break
        if proc.stderr.strip():
            entry["stderr"] = proc.stderr.strip()
        report["images"][ref] = entry
        if proc.returncode != 0 or entry.get("overall") != "PASS":
            all_ok = False

    report["overall"] = "PASS" if (images and all_ok) else "FAIL"
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["overall"] == "PASS" else 1


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "--internal-container-driver":
        return container_driver(sys.argv[2], sys.argv[3])
    if len(sys.argv) == 3 and sys.argv[1] == "--internal-safe-probe":
        data = _probe_safe_path(sys.argv[2])
        print(RESULT_PREFIX + json.dumps(data, ensure_ascii=False))
        return 0 if data["overall"] == "PASS" else 1

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True, help="Path to flagperf_inference-*.whl")
    parser.add_argument("--expected-version", required=True, help="Expected package version")
    parser.add_argument("--image", action="append", help="Docker image ref/id (repeatable)")
    parser.add_argument("--python-bin", default=DEFAULT_PYTHON_BIN)
    parser.add_argument("--out", help="Optional JSON output path")
    return run_host(parser.parse_args())


if __name__ == "__main__":
    sys.exit(main())
