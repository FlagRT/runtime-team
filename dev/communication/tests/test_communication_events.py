import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "probes"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
from communication_events import summarize
from p800_pair import checked_chip


class PairTests(unittest.TestCase):
    def test_uuid_not_generic_gpu_name(self):
        ids = [UUID(int=i) for i in (1, 2)]
        cuda = SimpleNamespace(device_count=lambda: 2,
                               get_device_properties=lambda i: SimpleNamespace(uuid=ids[i]))
        with patch.dict("os.environ", P800_UUIDS=f"GPU-{ids[1]},GPU-{ids[0]}"):
            self.assertEqual(checked_chip(cuda), "Kunlun P800")
            ids[0] = ids[1]
            with self.assertRaises(ValueError):
                checked_chip(cuda)


class JournalTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        (self.path / "launcher.exit").write_text("0")
        for rank in range(2):
            rows = [dict(event="start", backend="flagcx", rank=rank, device=f"cuda:{rank}"),
                    dict(event="bound"), dict(event="opening")]
            for count in (8, 2048):
                for repeat in range(5):
                    for op in ("all_reduce", "all_gather"):
                        base = dict(op=op, rank=rank, group="world", group_seq=(len(rows)-3)//2,
                                    repeat=repeat, count=count, bytes=4*count)
                        rows.extend([dict(event="enter", **base),
                                     dict(event="checked", error=None, host_duration_ns=120, **base)])
            rows.extend([dict(event="closing"), dict(event="closed")])
            self.write(rank, rows)
        self.second = rows

    def write(self, rank, rows):
        (self.path / f"rank-{rank}.jsonl").write_text("\n".join(map(json.dumps, rows)))

    def test_split_launcher_outcome(self):
        result = summarize(self.path)
        self.assertTrue(result["passed"])
        self.assertEqual((result["paired_operations"], len(result["events"])), (20, 40))
        (self.path / "launcher.exit").write_text("1")
        self.assertFalse(summarize(self.path)["passed"])
        (self.path / "launcher.exit").unlink()
        with self.assertRaises(FileNotFoundError):
            summarize(self.path)

    def test_reject_malformed_event(self):
        for key, val in (("rank", 0), ("group", "other"), ("group_seq", 1), ("op", "all_gather"),
                         ("bytes", 64), ("host_duration_ns", 0), ("error", "RuntimeError")):
            with self.subTest(key=key):
                rows = self.second.copy()
                rows[4] = dict(rows[4], **{key: val})
                self.write(1, rows)
                with self.assertRaises(ValueError):
                    summarize(self.path)
        self.write(1, self.second[:-1])
        with self.assertRaises(ValueError):
            summarize(self.path)
