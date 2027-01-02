"""Cross-check the model/platform matrix against the archived summaries."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "results"
ASCEND = ROOT / "20261203-ascend-six"
PAIR = ROOT / "20261210-platforms"
P800 = ROOT / "20261217-p800"
TABLE = {"esmm": 50, "dlrm": 50, "ple": 50}
SIX = dict(TABLE, **{"qwen-text": 3, "qwen-vl": 6, "onerec": 4})


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class DecemberEvidence(unittest.TestCase):
    def test_ascend(self):
        runs = load(ASCEND / "training-gate.json")["short_paired_runs"]
        expected = {**SIX, "qwen-text": 20, "qwen-vl": 8}
        for backend in ("hccl", "flagcx"):
            rows = [r for r in runs if r["backend"] == backend]
            self.assertEqual(len(rows), 6)
            self.assertEqual({r["model"]: r["steps"] for r in rows}, expected)
            for row in rows:
                self.assertEqual(row["ranks"], 2)
                self.assertEqual(len(row["rank_receipt_sha256"]), 2)
                self.assertNotEqual(row["initial_sha256"], row["final_sha256"])

    def test_ppu(self):
        root = PAIR / "ppu"
        runs = load(root / "tabular/summary.json")
        for model, key in (("qwen-text", "qwen3_embedding_0_6b"),
                           ("qwen-vl", "qwen3_vl_embedding_8b")):
            runs[model] = load(root / model / "summary.json")[key]
        runs["onerec"] = load(root / "onerec/summary.json")
        self.assertEqual({m: r["steps"] for m, r in runs.items()}, SIX)
        for row in runs.values():
            self.assertIs(row["equal_final_weights"], True)

    def test_p800(self):
        tabular = load(P800 / "tabular.json")
        self.assertEqual(tabular["launcher_exit"], 0)
        for name, steps in TABLE.items():
            row = tabular["models"][name]
            self.assertEqual(row["steps"], steps)
            self.assertIs(row["equal_final_weights"], True)
        for name in ("qwen-text", "qwen-vl"):
            row = load(P800 / f"{name}.json")
            self.assertEqual(row["launcher_exit"], 0)
            self.assertEqual(row["steps"], SIX[name])
            self.assertIs(row["equal_final_weights"], True)
        sft = load(P800 / "onerec-sft.json")
        self.assertEqual(sft["steps"], SIX["onerec"])
        self.assertEqual({r["backend"] for r in sft["runs"]}, {"nccl", "flagcx"})
        for run in sft["runs"]:
            self.assertEqual(run["launcher_exit"], 0)
            self.assertTrue(run["equal_final_weights"] and run["both_ranks_verified"])

    def test_ple_full(self):
        scores = []
        for root, prefix in ((PAIR / "ascend", ""), (PAIR / "ppu", "ppu-"), (P800, "")):
            rows = [load(root / "ple-full" / f"{prefix}rank-{rank}.json") for rank in (0, 1)]
            for rank, row in enumerate(rows):
                self.assertEqual(row["rank"], rank)
                self.assertEqual((row["global_train_rows"], row["test_rows"], row["steps"]),
                                 (199523, 49881, 1170))
                self.assertNotEqual(row["initial_digest"], row["final_digest"])
            for field in ("final_digest", "selected_digest", "test_auc"):
                self.assertEqual(rows[0][field], rows[1][field])
            self.assertEqual(len(rows[0]["test_auc"]), 2)
            scores.append(rows[0]["test_auc"])
        for task in zip(*scores):
            self.assertLess(max(task) - min(task), 0.00004)
