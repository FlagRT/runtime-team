"""Native model census: no activation rewrites and no optimizer noise."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import torch

from examples import operator_inventory as inv
from examples import qwen_t2ranking as q


class Census(TestCase):
    def test_dlrm_native_loss_and_calls(self):
        torch.set_num_threads(1)
        g = torch.Generator().manual_seed(9)
        x = torch.randint(0, 7, (200, 39), generator=g).float()
        y = torch.randint(0, 2, (200, 1), generator=g).float()
        data = x[:160], y[:160], x[160:], y[160:]
        with patch.object(inv.tab, "split", return_value=data):
            report, metrics = inv.tabular("dlrm", None)
        torch.manual_seed(1203)
        _, bare = inv.tab.measure(inv.tab.Task("dlrm"), data, 8, None, None)
        self.assertEqual(metrics["loss"], bare["loss"])
        counts = {(r["phase"], r["op"]): r["calls"] for r in report["rows"]}
        self.assertEqual(counts["forward", "aten::relu.default"], 60)
        self.assertEqual(counts["forward", "aten::embedding.default"], 520)
        self.assertEqual(counts["backward", "aten::embedding_dense_backward.default"], 520)
        self.assertEqual(counts["inference", "aten::sigmoid.default"], 5)

    def test_qwen_objective_still_matches_original_step(self):
        torch.manual_seed(1)
        hidden = torch.randn(1, 5, 8, requires_grad=True)
        model = torch.nn.Linear(8, 8)
        model.q_proj = torch.nn.Linear(8, 8, bias=False)
        model.v_proj = torch.nn.Linear(8, 8, bias=False)
        model.config = SimpleNamespace(num_hidden_layers=1)
        with (patch.object(q.AutoTokenizer, "from_pretrained"),
              patch.object(q.AutoModel, "from_pretrained", return_value=model),
              patch.object(q, "batches", return_value=([{}] * 3, [{}] * 3)),
              patch.object(q, "vectors", return_value=hidden),
              patch.object(q, "score", return_value=torch.arange(16))):
            report, result = inv.qwen(None, None)
            loss = q.step(model, {}, torch.optim.SGD(model.parameters(), lr=.01))
        self.assertEqual(result["loss"], [loss.item()] * 3)
        self.assertEqual(result["ranks"], [16] * 3)
        self.assertEqual({r["phase"] for r in report["rows"]}, {"forward", "backward", "inference"})
