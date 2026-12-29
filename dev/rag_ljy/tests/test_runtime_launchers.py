"""Hardware-free launcher checks. Docker and xpu-smi never touch the host."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import unittest
from unittest.mock import Mock, call, patch
from tempfile import TemporaryDirectory

RUNTIME = Path(__file__).resolve().parents[1] / "scripts/runtime"
PLATFORMS = ("ascend", "p800", "ppu")


class Launchers(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.calls = self.root / "calls"
        self.env = dict(PATH=f"{self.root}:{os.environ['PATH']}", CALLS=str(self.calls))
        self.tool("docker", """
echo "$*" >> "$CALLS"
case "$1 $2" in
    'container inspect') exit 0 ;;
    'inspect --format'|'inspect -f')
        case "$3" in
            *State.Status*) echo "running healthy" ;;
            *) printf '%s\\n' "$MAPPING" ;;
        esac ;;
    'start '*|'exec '*) exit 0 ;;
    *) exit 9 ;;
esac
""")
        self.tool("xpu-smi", "echo 'unmapped device'")

    def tool(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/bash\nset -eu\n" + body + "\n")
        path.chmod(0o700)

    def launch(self, *args, mapping=""):
        return subprocess.run(["bash", str(RUNTIME / "start_workflow.sh"), *args],
                              env=dict(self.env, MAPPING=mapping), cwd=self.root,
                              capture_output=True, text=True, timeout=5)

    def test_platform_entrypoints(self):
        for name in PLATFORMS:
            for script in ("start_workflow.sh", "start_services.sh"):
                subprocess.run(["bash", "-n", str(RUNTIME / name / script)], check=True)
            self.assertEqual(self.launch(name, "--help").returncode, 0)
            for args in ([], ["--card", "-1"], ["--card", "1;exit"]):
                self.assertEqual(self.launch(name, *args).returncode, 2)
        self.assertEqual(self.launch("../ascend", "--card", "1").returncode, 2)
        self.assertFalse(self.calls.exists())

    def test_project_entry_uses_existing_ppu_and_routes_smoke_check(self):
        self.tool("python3", 'echo "$*" >> "$CALLS"')
        env = dict(self.env, MAPPING="/dev/alixpu_ppu0", PPU_API_PORT="18088")
        entry = RUNTIME.parents[1] / "start.sh"
        subprocess.run(["bash", str(entry), "ppu", "--card", "0", "--smoke"],
                       env=env, cwd=self.root, timeout=5, capture_output=True, check=True)
        calls = self.calls.read_text().splitlines()
        self.assertIn("container inspect rag-ljy-milvus-ppu112", calls)
        self.assertIn("container inspect rag-ljy-es-ppu112", calls)
        self.assertIn("start rag-ljy-ppu112", calls)
        self.assertEqual(calls[-1], "scripts/runtime/common/smoke.py ppu 0 18088")

    def test_noninteractive_entry_never_guesses_a_card(self):
        for args in ([], ["ascend"], ["p800", "ppu"], ["--card", "2"], ["npu", "--card", "8"]):
            result = subprocess.run(["bash", str(RUNTIME.parents[1] / "start.sh"), *args],
                                    stdin=subprocess.DEVNULL, capture_output=True,
                                    env=self.env, cwd=self.root, timeout=5)
            self.assertEqual(result.returncode, 2)
        self.assertFalse(self.calls.exists())

    def test_existing_ascend_container_uses_correct_pair(self):
        for entry in ("start_vllm_workflow.py", "ascend/start_services.sh"):
            mapping = ("RAG_WORKFLOW_GENERATION_DIE=6\nRAG_WORKFLOW_EMBEDDING_DIE=7\n"
                       f'["scripts/runtime/{entry}"]')
            result = self.launch("ascend", "--card", "3", mapping=mapping)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("start rag-ljy-vllm-910c", self.calls.read_text())
            self.calls.write_text("")
            self.assertNotEqual(self.launch("ascend", "--card", "0", mapping=mapping).returncode, 0)
            self.assertNotIn("start rag-", self.calls.read_text())

    def test_single_card_mapping_must_match(self):
        for mapping in ("/dev/alixpu_ppu1", "/dev/alixpu_ppu0\n/dev/alixpu_ppu1"):
            self.assertNotEqual(self.launch("ppu", "--card", "0", mapping=mapping).returncode, 0)
        self.assertNotEqual(self.launch("p800", "--card", "0").returncode, 0)
        self.assertNotIn("start rag-", self.calls.read_text())
        self.env["PPU_CONTAINER"] = "rag-ljy-ppu112"
        result = self.launch("ppu", "--card", "0", mapping="/dev/alixpu\n/dev/alixpu_ctl\n/dev/alixpu_ppu0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("rag-ljy-ppu112 bash scripts/runtime/ppu/start_services.sh", self.calls.read_text())

    def test_pooling_fix_is_shared_and_idempotent(self):
        worker = self.root / "worker.py"
        worker.write_text("            if isinstance(output, (ModelRunnerOutput, NoneType)):\n")
        for directory in ("common", "p800"):
            subprocess.run([sys.executable, str(RUNTIME / directory / "align_pooling.py"), str(worker)],
                           cwd=self.root, check=True)
        self.assertEqual(worker.read_text().count("import AsyncModelRunnerOutput"), 1)

    def test_smoke_polls_only_health_until_admission_recovers(self):
        with patch.object(sys, "path", [str(RUNTIME / "common"), *sys.path]):
            wait = runpy.run_path(str(RUNTIME / "common/smoke.py"))["wait_for_admission"]
        ready = {"enabled": True, "status": "ready", "config": {
            "high_watermark": .85, "low_watermark": .75, "safety_margin_mib": 5120}}

        def snapshot(**generation):
            reading = {"backend": "ascend", "status": "ok", "stale": False}
            return {
                "memory_estimation": {"fault": None},
                "device_memory_by_stage": {"embedding_rerank": dict(reading, physical_die=1),
                                           "generation": dict(reading, physical_die=0)},
                "memory_admission_by_stage": {"embedding_rerank": ready,
                                              "generation": dict(ready, **generation)},
            }

        paused = snapshot(status="paused", reason="memory_pressure")
        probe = Mock(side_effect=[paused, snapshot(pending_release_mib=42), snapshot()])
        with patch("time.sleep"):
            wait(probe, "ascend", 0)
        self.assertEqual(probe.call_args_list, [call("/health")] * 3)
        with self.assertRaisesRegex(SystemExit, "did not recover"):
            wait(Mock(return_value=paused), "ascend", 0, timeout=0)
        with self.assertRaisesRegex(SystemExit, "stale"):
            wait(Mock(return_value=snapshot(status="paused", reason="stale")), "ascend", 0)

    def test_shared_health_waits_for_samples_and_rejects_drift(self):
        validate = runpy.run_path(str(RUNTIME / "common/check_single_card.py"))["validate"]
        self.assertFalse(validate({"device_memory": {"status": "pending"}}, "ppu", 0))
        for backend in ("ppu", "kunlun"):
            health = {
                "status": "ready", "physical_card": 0, "memory_topology": "shared_device",
                "device_memory": {"source": "device-context.runtime.memory_stats", "backend": backend,
                                  "device": "cuda:0", "status": "ok", "stale": False},
                "retrieval_backends": ["milvus", "elasticsearch"],
                "generation": {"execution_profile": {"backend": "vllm"}},
                "memory_estimation": {"fault": None},
                "memory_admission": {"status": "ready", "enabled": True, "config": {
                    "estimate_requests": True, "high_watermark": .85, "low_watermark": .75,
                    "safety_margin_mib": 5120}},
            }
            self.assertTrue(validate(health, backend, 0))
            with self.assertRaises(RuntimeError):
                validate(health, backend, 1)
            health["memory_admission"]["config"]["high_watermark"] = .9
            with self.assertRaises(RuntimeError):
                validate(health, backend, 0)


if __name__ == "__main__":
    unittest.main()
