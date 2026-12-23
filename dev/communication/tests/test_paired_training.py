import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "probes"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
from paired_training import verify_events, verify_receipts
from replica_sync import sync_and_clip


def calls(rank):
    for seq, op in enumerate(("allgather", "allreduce", "allgather")):
        details = dict(api=op, logical_input_bytes=128, logical_output_bytes=256,
                       host_duration_ns=100, role="model", error=None)
        yield dict(rank=rank, group_seq=seq, group="test/model", lib="hccl",
                   t="comm", phase="enqueue", op=op, bytes=128, count=32,
                   dtype="torch.float32", dur=100, dev=f"npu:{rank}",
                   stage="sync" if seq == 1 else "init", ext=dict(communication=details))


class CommunicationChecks(unittest.TestCase):
    def setUp(self):
        self.streams = [list(calls(i)) for i in (0, 1)]

    def check_pair(self):
        return verify_events(self.streams, "hccl")

    def test_two_ranks_not_double_counted(self):
        self.assertEqual(self.check_pair()["paired_calls"], 3)

    def test_missing(self):
        self.streams[1].pop()
        with self.assertRaises(ValueError):
            self.check_pair()

    def test_wrong_identity_or_payload(self):
        for field, value in (("rank", 0), ("group_seq", 2), ("group", "other/model"),
                             ("dev", "npu:0"), ("dtype", "torch.bfloat16"), ("dur", 0)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.streams[1] = list(calls(1))
                self.streams[1][1][field] = value
                self.check_pair()

    def test_errored(self):
        self.streams[0][1]["ext"]["communication"]["error"] = "RuntimeError"
        with self.assertRaises(ValueError):
            self.check_pair()

    def test_failed_launcher(self):
        with self.assertRaises(ValueError):
            verify_receipts(None, 1)

    def test_wrong_weight(self):
        with TemporaryDirectory() as folder:
            for rank in (0, 1):
                (Path(folder) / f"comm-rank-{rank}.json").write_text(json.dumps(
                    dict(rank=rank, world_size=2, steps=1, initial_sha256="00"*32,
                         final_sha256=("ab" if rank else "cd")*32)))
            with self.assertRaisesRegex(ValueError, "replicas disagree"):
                verify_receipts(Path(folder), 0)


@patch("replica_sync.dist.get_world_size", return_value=2)
class GradientChecks(unittest.TestCase):
    def test_clip_after_averaging(self, _):
        p = torch.nn.Parameter(torch.zeros(3))
        p.grad = torch.tensor([6., 0., 0.])
        peer = iter([torch.tensor([1]), torch.tensor([0., 8.]), torch.tensor([0.])])
        with patch("replica_sync.dist.all_reduce", side_effect=lambda t: t.add_(next(peer))):
            norm = sync_and_clip([p], 1.0, chunk_bytes=8)
        torch.testing.assert_close(norm, torch.tensor(5.))
        torch.testing.assert_close(p.grad, torch.tensor([0.6, 0.8, 0.]))

    def test_mask_mismatch(self, _):
        p = torch.nn.Parameter(torch.zeros(2))
        p.grad = torch.ones(2)
        with patch("replica_sync.dist.all_reduce") as reduce, self.assertRaises(RuntimeError):
            sync_and_clip([p], 1.)
        self.assertEqual(reduce.call_count, 1)
