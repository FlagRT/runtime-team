import json
from pathlib import Path
import sys
import unittest

COMM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(COMM / "probes"))
from paired_training import verify_steps
from ple_compare import verify_gradients


class StepChecks(unittest.TestCase):
    def setUp(self):
        self.receipt = dict(steps=12, initial_sha256="00"*32, final_sha256="0c"*32)
        self.events = [[dict(rank=r, step=i, epoch=1+(i-1)//4, grad_norm=1.,
                             peak_allocated_bytes=40+r, weights=f"{i:02x}"*32)
                        for i in range(1, 13)] for r in range(2)]

    def test_twelve_ordered_steps(self):
        self.assertEqual(verify_steps(self.events, self.receipt, 4), [[40]*12, [41]*12])

    def test_missing_or_corrupted_step(self):
        for field, value in (("step", 4), ("rank", 0), ("epoch", 1), ("grad_norm", float("nan")),
                             ("peak_allocated_bytes", 0), ("weights", "fa"*32)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                original = self.events[1][4].copy()
                self.events[1][4][field] = value
                try:
                    verify_steps(self.events, self.receipt, 4)
                finally:
                    self.events[1][4] = original
        self.events[0].pop()
        with self.assertRaises(ValueError):
            verify_steps(self.events, self.receipt, 4)

    def test_stale_final_hash(self):
        self.receipt["final_sha256"] = "07"*32
        with self.assertRaises(ValueError):
            verify_steps(self.events, self.receipt, 4)


class BucketChecks(unittest.TestCase):
    def setUp(self):
        self.events = []
        for r in (0, 1):
            stream = []
            for i in range(4):
                info = dict(role="model", api="torch.distributed.all_reduce", error=None,
                            logical_input_bytes=12, logical_output_bytes=12, host_duration_ns=2)
                stream.append(dict(rank=r, group_seq=i, group="ple/model", step=i//2+1,
                                   bucket=i%2, last=i%2 == 1, lib="nccl", dev=f"cuda:{r}",
                                   t="comm", op="allreduce", phase="enqueue", dur=2,
                                   dtype="torch.float32", bytes=12, count=3,
                                   ext=dict(communication=info)))
            self.events.append(stream)

    def test_multibucket(self):
        self.assertEqual(verify_gradients(self.events, "kunlun", 6, 2)["paired_allreduces"], 4)

    def test_symmetric_missing(self):
        for stream in self.events:
            stream.pop()
        with self.assertRaises(ValueError):
            verify_gradients(self.events, "kunlun", 6, 2)

    def test_short_step(self):
        with self.assertRaises(ValueError):
            verify_gradients(self.events, "kunlun", 7, 2)

    def test_missing_peer(self):
        self.events[1].pop()
        with self.assertRaises(ValueError):
            verify_gradients(self.events, "kunlun", 6, 2)


class ArchivedTraining(unittest.TestCase):
    def test_long_training(self):
        paired = json.loads((COMM / "results/20261231-c15/ppu-retrieval.json").read_text())
        for key, steps, shards in (("text", 7191, 11), ("vl", 4992, 25)):
            receipt = paired[key]
            self.assertEqual((receipt["chip"], receipt["world_size"]), ("PPU-ZW810E", 2))
            self.assertEqual((receipt["launcher_exit"], receipt["epochs"], receipt["steps"]), (0, 3, steps))
            self.assertEqual(receipt["input_shards_verified"], shards)
            self.assertTrue(receipt["equal_replicas"])
            self.assertNotEqual(receipt["initial_sha256"], receipt["final_sha256"])
            self.assertIsNone(receipt["train_max_samples"])
            self.assertEqual(receipt["eval_max_samples"], 256)
            self.assertEqual(len(receipt["receipt_sha256"]), 4)

    def test_census_comparison(self):
        for file, platform in (("p800-ple", "kunlun"), ("cpu-ple", "cpu")):
            row = json.loads((COMM / f"results/20261231-c15/{file}.json").read_text())
            self.assertEqual(row["platform"], platform)
            self.assertEqual(row["launcher_exits"], [0, 0])
            self.assertTrue(row["equal_replicas"] and row["matches_native_ddp"])
            self.assertNotEqual(row["initial_digest"], row["final_digest"])
            trace = row["communication"]
            self.assertEqual(trace["verified_steps"], 1170)
            self.assertEqual(trace["paired_allreduces"], row["steps"])
            self.assertEqual(trace["events"], 2 * row["steps"])
            self.assertEqual(trace["gradient_input_bytes_per_rank"],
                             4 * row["gradient_elements"] * row["steps"])

    def test_negative_controls(self):
        summary = json.loads((COMM / "results/20261231-c15/fault-replay.json").read_text())
        for case, events in (("ascend_vl", 5968), ("p800_ple", 2340)):
            self.assertEqual(summary[case]["control_events"], events)
            self.assertEqual(len(summary[case]["rejected"]), 8)
