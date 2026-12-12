import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
from checkpoint_training_gate import average_ranks, verify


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
                {"steps_observed": []},
            ):
                self.receipts(path, **mismatch)
                with self.assertRaises(ValueError):
                    verify(path)
