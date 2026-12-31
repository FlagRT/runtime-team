"""Offline tests for F05 attribution, capability limits and measured Qwen outputs."""
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest


CASE = runpy.run_path(str(Path(__file__).with_name("case.py")))


class TelemetryChecks(unittest.TestCase):
    def setUp(self):
        self.chip = "chip:GPU-abc"
        self.proc = "proc:100:300:400"
        self.key = dict(pid_ns=100, pid=300, proc_start_ticks=400)
        self.series = {
            self.chip: {
                "memory.used": dict(valid=3, minimum=0, maximum=1024**3),
                "memory.total": dict(valid=3, minimum=96 * 1024**3, maximum=96 * 1024**3),
                "power.draw": dict(valid=3, maximum=250),
                "temperature.chip": dict(valid=1, maximum=49),
                "nvidia.gpu.activity": dict(valid=3, minimum=0, maximum=80),
            },
            self.proc: {"process.cpu": dict(valid=1), "process.rss": dict(valid=1)},
            "host:local": {"host.memory.available": dict(valid=3)},
        }

    def test_optional_process_memory(self):
        observed, limits = CASE["check_series"](self.series, self.chip, self.key)
        self.assertEqual(observed["process_device"], {})
        self.assertTrue(limits)
        self.series[self.proc + "/" + self.chip] = {"process.device_memory": dict(valid=2)}
        self.assertFalse(CASE["check_series"](self.series, self.chip, self.key)[1])

    def test_reject_reused_pid(self):
        self.key["proc_start_ticks"] += 1
        with self.assertRaises(ValueError):
            CASE["check_series"](self.series, self.chip, self.key)

    def test_reject_empty_or_small_load(self):
        self.series[self.chip]["memory.used"]["maximum"] = 128 * 1024**2
        with self.assertRaises(ValueError):
            CASE["check_series"](self.series, self.chip, self.key)

    def test_reject_ecc_growth(self):
        self.series[self.chip]["nvidia.ecc.uncorrected"] = dict(valid=2, minimum=0, maximum=1)
        with self.assertRaises(ValueError):
            CASE["check_series"](self.series, self.chip, self.key)

    def test_model_shape_finiteness_and_hash(self):
        job = dict(status="complete", exit_code=0, steps=[dict(exit_code=0)],
                   artifacts=[dict(type="store", path="/case/out/job/store/test")])
        outputs = [dict(finite=True, shape=[4, 1024]) for _ in range(40)]
        runner = dict(batch_size=4, oracle_identity=dict(model_files={"model.safetensors": "same"},
                                                        inputs_sha256="input"),
                      runs=[dict(warmup=3, forwards=40, outputs=outputs)])
        with TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "job/runner-outputs").mkdir(parents=True)
            (work / "job/summary.json").write_text(json.dumps(job))
            lock, path = work / "versions.json", work / "job/runner-outputs/runner.json"
            lock.write_text(json.dumps(dict(model_sha256="same")))
            path.write_text(json.dumps(runner))
            self.assertEqual(CASE["model_result"](work)[0], work / "job/store/test")
            for changed in (dict(finite=False, shape=[4, 1024]), dict(finite=True, shape=[4, 64])):
                outputs[-1] = changed
                path.write_text(json.dumps(runner))
                with self.assertRaises(ValueError):
                    CASE["model_result"](work)
            lock.write_text(json.dumps(dict(model_sha256="different")))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                CASE["model_result"](work)


if __name__ == "__main__":
    unittest.main()
