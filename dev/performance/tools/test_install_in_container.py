# Copyright 2026 FlagOS Contributors
# Licensed under the Apache License, Version 2.0.
"""Offline unit tests for dev/performance/tools/install_in_container.py."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import install_in_container as inst


class InstallInContainerTests(unittest.TestCase):
    def test_load_package_lock_reads_repo_lock(self) -> None:
        lock = inst.load_package_lock()
        self.assertEqual(lock["distribution"], "flagperf-inference")
        self.assertEqual(lock["version"], "0.3.1")
        self.assertEqual(lock["delivery_mode"], "container-startup-install")
        self.assertEqual(len(lock["wheel"]["sha256"]), 64)

    def test_find_cached_wheel_verifies_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wdir = Path(tmp)
            payload = b"synthetic-wheel-bytes"
            sha = hashlib.sha256(payload).hexdigest()
            whl = wdir / "flagperf_inference-0.3.1-py3-none-any.whl"
            whl.write_bytes(payload)

            found = inst.find_cached_wheel(whl.name, sha, wheel_dir=wdir)
            self.assertEqual(found, whl.resolve())

            # Corrupt hash in explicit wheel fails closed
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                inst.find_cached_wheel(whl.name, "0" * 64, explicit_wheel=whl)

    def test_prepare_wheel_auto_build_uses_build_wheel_cli_flags(self) -> None:
        lock = inst.load_package_lock()
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            seen: list[list[str]] = []
            seen_env: list[dict[str, str]] = []

            def fake_build(cmd, **kwargs):
                seen.append(list(cmd))
                seen_env.append(dict(kwargs.get("env") or {}))
                out_dir = Path(cmd[cmd.index("--out") + 1])
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / lock["wheel"]["filename"]).write_bytes(b"built")
                return subprocess.CompletedProcess(cmd, 0, "ok\n", "")

            with mock.patch.object(inst, "find_cached_wheel", return_value=None), \
                 mock.patch.object(inst.subprocess, "run", side_effect=fake_build):
                path = inst.prepare_wheel(lock, wheel_dir=cache, auto_build=True, verify_sha=False)
            self.assertEqual(path, cache.resolve() / lock["wheel"]["filename"])
            self.assertEqual(len(seen), 1)
            self.assertIn("--out", seen[0])
            self.assertIn("--ref", seen[0])
            self.assertIn(lock["tag"], seen[0])
            self.assertEqual(seen_env[0].get("SOURCE_DATE_EPOCH"), str(lock["build"]["SOURCE_DATE_EPOCH"]))

    def test_compose_override_modes(self) -> None:
        lock = inst.load_package_lock()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            text_wheel = inst.format_startup_compose_override(
                lock,
                service="runtime-infer",
                mode="wheel",
                wheel_dir=root / "wheels",
                shared_host_dir=root / "shared",
                with_accelerate=True,
            )
            self.assertIn("runtime-infer:", text_wheel)
            self.assertIn("/opt/flagperf-wheels", text_wheel)
            self.assertIn("/workspace/shared", text_wheel)
            self.assertIn(lock["wheel"]["filename"], text_wheel)
            self.assertIn("accelerate-1.10.1-py3-none-any.whl", text_wheel)
            self.assertNotIn("/workspace/FlagPerf", text_wheel)

            text_repo = inst.format_startup_compose_override(
                lock,
                service="runtime-dev",
                mode="repo",
                flagperf_dir=root / "FlagPerf",
            )
            self.assertIn("/workspace/FlagPerf", text_repo)
            self.assertNotIn("command:", text_repo)

    def test_install_dry_run_has_no_side_effects(self) -> None:
        stdout = io.StringIO()
        with mock.patch.object(inst, "inspect_running_container", side_effect=AssertionError("no docker")), \
             redirect_stdout(stdout):
            rc = inst.main([
                "install", "--container", "demo-infer", "--with-accelerate", "--dry-run",
            ])
        self.assertEqual(rc, 0)
        plan = json.loads(stdout.getvalue())
        self.assertEqual(plan["mode"], "dry-run")
        self.assertEqual(plan["version"], "0.3.1")
        self.assertTrue(plan["with_accelerate"])

    def test_install_wheel_in_container_is_idempotent_and_cleans_tmp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            whl = Path(tmp) / "flagperf_inference-0.3.1-py3-none-any.whl"
            whl.write_bytes(b"wheel")
            calls: list[list[str]] = []

            def fake_run(cmd, **kwargs):
                calls.append(list(cmd))
                if any("VERIFY" in c or "ObservationSession" in c for c in cmd):
                    return subprocess.CompletedProcess(
                        cmd, 0,
                        json.dumps({
                            "distribution_version": "0.3.1",
                            "module_version": "0.3.1",
                            "module_file": "/usr/local/lib/python3.11/site-packages/flagprof/__init__.py",
                            "torch_imported": False,
                            "observation_session": "ObservationSession",
                        }) + "\n",
                        "",
                    )
                return subprocess.CompletedProcess(cmd, 0, "ok\n", "")

            # First install (not yet installed)
            with mock.patch.object(inst, "container_dist_version", return_value=None), \
                 mock.patch.object(inst.subprocess, "run", side_effect=fake_run):
                res = inst.install_wheel_in_container(
                    "demo-c", whl, dist_name="flagperf-inference", expected_version="0.3.1"
                )
            self.assertEqual(res["action"], "installed")
            self.assertFalse(res["verified"]["torch_imported"])
            self.assertTrue(any(c[:2] == ["docker", "cp"] and c[3].endswith(f"/{whl.name}") for c in calls))
            self.assertTrue(any("pip" in c and "--no-deps" in c for c in calls))
            self.assertTrue(any("rm" in c and "-rf" in c for c in calls))

            # Second call when already installed -> idempotent skip
            calls.clear()
            with mock.patch.object(inst, "container_dist_version", return_value="0.3.1"), \
                 mock.patch.object(inst.subprocess, "run", side_effect=fake_run):
                res2 = inst.install_wheel_in_container(
                    "demo-c", whl, dist_name="flagperf-inference", expected_version="0.3.1"
                )
            self.assertEqual(res2["action"], "skipped")
            self.assertFalse(any(c[:2] == ["docker", "cp"] for c in calls))


if __name__ == "__main__":
    unittest.main()
