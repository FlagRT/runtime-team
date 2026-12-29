# Copyright 2026 FlagOS Contributors
# Licensed under the Apache License, Version 2.0.
"""Offline unit tests for dev/performance/tools/run_with_host_watch.py."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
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

import run_with_host_watch as wrapper


class HostWatchWrapperTests(unittest.TestCase):
    def test_resolve_shared_mount_auto_detects_longest_rw_bind_mount(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            sub = root / "work" / "run1"
            sub.mkdir(parents=True)
            info = {
                "Name": "/flagrt-infer-v2-env-v0-910c",
                "State": {"Running": True},
                "Mounts": [
                    {"Type": "bind", "Source": str(root), "Destination": "/workspace/ro", "RW": False},
                    {"Type": "bind", "Source": str(root / "work"), "Destination": "/workspace/shared", "RW": True},
                ],
            }
            host_dir, cont_dir = wrapper.resolve_shared_mount(
                info, shared_host_dir=sub, shared_container_dir=None
            )
            self.assertEqual(host_dir, sub)
            self.assertEqual(cont_dir, "/workspace/shared/run1")

            # Reverse lookup by container path
            host_dir2, cont_dir2 = wrapper.resolve_shared_mount(
                info, shared_host_dir=None, shared_container_dir="/workspace/shared/run1"
            )
            self.assertEqual(host_dir2, sub)
            self.assertEqual(cont_dir2, "/workspace/shared/run1")

            # Unmounted host path gives actionable compose-override hint
            with self.assertRaisesRegex(RuntimeError, "compose-override"):
                wrapper.resolve_shared_mount(
                    info, shared_host_dir=root / "outside", shared_container_dir=None
                )

    def test_uid_sync_script_and_exec_command(self) -> None:
        script = wrapper.build_uid_sync_script(1005, 1005, "alice")
        self.assertIn("getent group 1005", script)
        self.assertIn("getent passwd 1005", script)
        self.assertIn("chown 1005:1005 /tmp/fp-home /tmp/flagrt-cache", script)

        cmd = wrapper.build_exec_command(
            container="demo",
            uid=1005,
            gid=1005,
            username="alice",
            container_node_dir="/workspace/shared/node",
            container_shared_dir="/workspace/shared",
            command=["python3", "-m", "flagprof", "run", "task.yaml"],
            workdir="/workspace/shared",
            extra_env=["HF_HUB_OFFLINE=1"],
            visible_devices="0",
        )
        self.assertEqual(cmd[:4], ["docker", "exec", "-u", "1005:1005"])
        self.assertIn("FLAGPROF_MONITOR_ROOT=/workspace/shared/node", cmd)
        self.assertIn("ASCEND_RT_VISIBLE_DEVICES=0", cmd)
        self.assertIn("HF_HUB_OFFLINE=1", cmd)
        self.assertEqual(cmd[-5:], ["python3", "-m", "flagprof", "run", "task.yaml"])

    def test_compose_override_subcommand(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "override.yml"
            shared = Path(tmp) / "shared"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                rc = wrapper.main([
                    "compose-override",
                    "--service", "runtime-infer",
                    "--shared-host-dir", str(shared),
                    "--shared-container-dir", "/workspace/shared",
                    "--out", str(out_file),
                ])
            self.assertEqual(rc, 0)
            body = out_file.read_text(encoding="utf-8")
            self.assertIn("runtime-infer:", body)
            self.assertIn(f"source: {shared.resolve()}", body)
            self.assertIn("target: /workspace/shared", body)
            self.assertIn("read_only: false", body)

    def test_dry_run_outputs_complete_plan_without_docker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shared = Path(tmp) / "shared"
            stdout = io.StringIO()
            with mock.patch.object(wrapper, "inspect_container", side_effect=AssertionError("no docker")), \
                 redirect_stdout(stdout):
                rc = wrapper.main([
                    "run",
                    "--container", "flagrt-infer-v2-env-v0-910c",
                    "--vendor", "ascend",
                    "--devices", "4",
                    "--shared-host-dir", str(shared),
                    "--shared-container-dir", "/workspace/shared",
                    "--dry-run",
                    "--", "python3", "-m", "flagprof", "run", "task.yaml",
                ])
            self.assertEqual(rc, 0)
            plan = json.loads(stdout.getvalue())
            self.assertEqual(plan["mode"], "dry-run")
            self.assertEqual(plan["host_node_dir"], str(shared.resolve() / "node"))
            self.assertEqual(plan["container_node_dir"], "/workspace/shared/node")
            self.assertIn("watch", plan["watch_command"])
            self.assertEqual(plan["exec_command"][:2], ["docker", "exec"])

    def test_run_lifecycle_starts_and_stops_watch_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shared = Path(tmp) / "shared"
            shared.mkdir()
            info = {
                "Name": "/demo-infer",
                "State": {"Running": True},
                "Mounts": [
                    {"Type": "bind", "Source": str(shared), "Destination": "/workspace/shared", "RW": True},
                ],
            }

            class FakeWatchProc:
                def __init__(self):
                    self.returncode = None
                    self.signaled = []
                def poll(self):
                    return self.returncode
                def send_signal(self, sig):
                    self.signaled.append(sig)
                    self.returncode = 0
                def wait(self, timeout=None):
                    return 0

            fake_watch = FakeWatchProc()
            calls: list[list[str]] = []

            def fake_run(cmd, **kwargs):
                calls.append(list(cmd))
                if "telemetry" in cmd and "check" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, '{"ok": true}\n', "")
                if "watch" in cmd and "status" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, '{"status": "running"}\n', "")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(wrapper, "inspect_container", return_value=info), \
                 mock.patch.object(wrapper, "resolve_flagprof_invocation", return_value=(["flagprof"], {})), \
                 mock.patch.object(wrapper.subprocess, "Popen", return_value=fake_watch) as popen_mock, \
                 mock.patch.object(wrapper.subprocess, "run", side_effect=fake_run), \
                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = wrapper.main([
                    "run",
                    "--container", "demo-infer",
                    "--vendor", "ascend",
                    "--devices", "0",
                    "--shared-host-dir", str(shared),
                    "--pre-idle-seconds", "0",
                    "--post-idle-seconds", "0",
                    "--", "echo", "hello",
                ])

            self.assertEqual(rc, 0)
            popen_mock.assert_called_once()
            self.assertTrue(fake_watch.signaled)
            self.assertTrue((shared / "node" / "watch.config.json").is_file())
            self.assertTrue((shared / "node" / "host-telemetry-check.json").is_file())
            # Verify telemetry check, UID sync, watch status, and user docker exec all ran
            self.assertTrue(any("telemetry" in c for c in calls))
            self.assertTrue(any(c[:2] == ["docker", "exec"] and "getent" in " ".join(c) for c in calls))
            self.assertTrue(any(c[:2] == ["docker", "exec"] and c[-2:] == ["echo", "hello"] for c in calls))

    def test_missing_flagprof_in_container_gives_actionable_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shared = Path(tmp) / "shared"
            shared.mkdir()
            info = {
                "Name": "/bare-infer",
                "State": {"Running": True},
                "Mounts": [
                    {"Type": "bind", "Source": str(shared), "Destination": "/workspace/shared", "RW": True},
                ],
            }
            stderr = io.StringIO()
            with mock.patch.object(wrapper, "inspect_container", return_value=info), \
                 mock.patch.object(wrapper, "resolve_flagprof_invocation", return_value=(["flagprof"], {})), \
                 mock.patch.object(wrapper.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)), \
                 redirect_stderr(stderr):
                rc = wrapper.main([
                    "run",
                    "--container", "bare-infer",
                    "--vendor", "ascend",
                    "--devices", "0",
                    "--shared-host-dir", str(shared),
                    "--", "python3", "-m", "flagprof", "run", "task.yaml",
                ])
            self.assertEqual(rc, 2)
            self.assertIn("--ensure-flagprof", stderr.getvalue())
            self.assertIn("install_in_container.py", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
