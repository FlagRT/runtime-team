import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
from checkpoint_training_gate import average_ranks, bind_pair, verify


class CheckpointPair(unittest.TestCase):
    def setUp(self):
        self.runtime = Mock()
        self.runtime.current.return_value = SimpleNamespace(name="kunlun", device_type="cuda")
        self.runtime.device_count.return_value = 2
        self.ids = [str(UUID(int=i)) for i in (1, 2)]
        self.vendor = Mock()
        self.vendor.device_count.return_value = 2
        self.vendor.get_device_properties.side_effect = lambda i: SimpleNamespace(uuid=self.ids[i])

    def test_kunlun_requires_verified_pair_for_both_backends(self):
        with patch("checkpoint_training_gate.torch.cuda", self.vendor):
            for route in ("nccl", "flagcx"):
                with self.subTest(route=route), patch.dict(os.environ, P800_UUIDS=",".join(self.ids)):
                    dev, vendor, chip = bind_pair(self.runtime, "kunlun", 1, route)
                    self.assertEqual((str(dev), chip), ("cuda:1", "Kunlun P800"))
                    self.assertIs(vendor, self.vendor)
                    os.environ["P800_UUIDS"] = self.ids[0] + "," + str(UUID(int=3))
                    with self.assertRaisesRegex(ValueError, "visible pair"):
                        bind_pair(self.runtime, "kunlun", 1, route)

    def test_wrong_backend_or_card_count_is_rejected(self):
        for platform, route in (("kunlun", "hccl"), ("ppu", "flagcx"), ("ascend", "nccl")):
            with self.subTest(platform=platform), self.assertRaisesRegex(ValueError, "unsupported"):
                bind_pair(self.runtime, platform, 0, route)
        self.runtime.device_count.return_value = 3
        with self.assertRaisesRegex(ValueError, "exactly one pair"):
            bind_pair(self.runtime, "kunlun", 0, "nccl")


class Gate(unittest.TestCase):
    def test_tied_rank(self):
        self.assertEqual(
            average_ranks([5.0, 3.0, 3.0, 7.0]).tolist(), [2.0, 0.5, 0.5, 3.0]
        )

    def receipts(self, path, **overrides):
        for i in (0, 1):
            r = {
                "rank": i,
                "steps": 1,
                "steps_observed": [{"step": 1}],
                "initial_sha256": "a",
                "final_sha256": "b",
                "before": {"token_nll": 1.25 + i * 1.0e-7},
                "after": {"token_nll": 1.18},
                "model": "onerec",
                "chip": "Kunlun P800",
                "backend": "nccl",
                "data_sha256": {"train": "train-a", "held": "held-a"},
                "mode": "full",
                "trainable_parameters": 8391013376,
                "base_parameters": 8391013376,
            }
            if i:
                r.update(overrides)
            (path / f"rank-{i}.json").write_text(json.dumps(r))

    def test_weights_exact_eval_is_fp32(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.receipts(path)
            self.assertEqual(verify(path)["ranks"], 2)
            for mismatch in (
                {"final_sha256": "c"},
                {"after": {"token_nll": 1.181}},
                {"trainable_parameters": 4096},
                {"chip": "PPU-ZW810E"},
                {"backend": "flagcx"},
                {"data_sha256": {"train": "train-a", "held": "held-b"}},
                {"steps_observed": []},
            ):
                self.receipts(path, **mismatch)
                with self.assertRaises(ValueError):
                    verify(path)
