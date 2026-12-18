import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
from tabular_case import DLRM, ESMM, PLE, samples
from run_tabular_case import summary
from tabular_validation import auc


class Consumers(unittest.TestCase):
    def test_auc_ties(self):
        self.assertEqual(auc([0,1,0,1],[1,1,2,3]),.625)
        with self.assertRaises(ValueError):
            auc([0,0],[0.,.1])

    def test_first_ali_feature_is_not_metadata(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"rows.csv"
            p.write_text("a,0,0,101:1,121:2\nb,0,0,101:3,121:2\n")
            rows=list(samples("esmm",p,2))
            self.assertNotEqual(rows[0][0], rows[1][0])
    def test_task_and_shared_experts_receive_gradients(self):
        net = PLE()
        net.loss(torch.randn(8, 64), torch.randint(2,(8,2)).float()).backward()
        self.assertTrue(all(p.grad is not None and p.grad.isfinite().all() for p in net.parameters()))

    def test_invalid_conversion_is_rejected(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"train.csv"
            p.write_text("id,0,1,unused,101:45\n")
            with self.assertRaises(ValueError):
                list(samples("esmm", p, 1))

    def test_esmm_excludes_identifiers_and_labels(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"train.csv"
            p.write_text("x,0,0,z,101:45\ny,1,1,y,101:45\n")
            rows = list(samples("esmm", p, 2))
            self.assertEqual(rows[0][0], rows[1][0])
            vals = torch.tensor([r[0] for r in rows])
            loss=ESMM().loss(vals, torch.tensor([r[1] for r in rows]))
            self.assertTrue(loss.isfinite())

    def test_dlrm_interaction_and_sparse_update(self):
        model=DLRM()
        model.loss(torch.zeros(4,39),torch.zeros(4,1)).backward()
        self.assertTrue(all(t.weight.grad is not None for t in model.fields))

    def test_cannot_verify_one_rank(self):
        with TemporaryDirectory() as tmp:
            (Path(tmp)/"rank-0.json").write_text(json.dumps({"rank":0}))
            with self.assertRaises(FileNotFoundError):
                summary(Path(tmp))


if __name__ == "__main__":
    unittest.main()
