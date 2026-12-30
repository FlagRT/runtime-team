"""CPU contracts only; these checks do not grant Ascend capabilities."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
from torch import nn

from examples import qwen_projection as proj


class Projection(unittest.TestCase):
    def test_library_conventions(self):
        a, w = torch.randn(2, 3), torch.randn(5, 3)
        lib = SimpleNamespace(
            npu_linear=nn.functional.linear, npu_bmmV2=lambda x, y, sizes: x @ y,
            LinearParam=SimpleNamespace,
            Operation=lambda p: SimpleNamespace(forward=lambda args: [
                args[0] @ (args[1].T if p.transpose_b else args[1])]))
        for name in ("npu_linear", "npu_bmmV2", "atb"):
            mm = proj.vendor_plugin(name).factories["linear"](lib)
            torch.testing.assert_close(mm(a, w.T), a @ w.T)

    def test_both_projections_must_win(self):
        fast = {"forward": dict(ratio=.95, wins=4)}
        self.assertTrue(proj.worth_trial(dict(gate_proj=fast, up_proj=fast)))
        self.assertFalse(proj.worth_trial(dict(gate_proj=fast)))
        for ratio, wins in [(.9, 3), (1., 6)]:
            slow = {"forward": dict(ratio=ratio, wins=wins)}
            self.assertFalse(proj.worth_trial(dict(gate_proj=slow, up_proj=fast)))

    def test_time_order(self):
        calls = []
        proj.paired_times(lambda: calls.append("A"), lambda: calls.append("B"),
                          lambda _: None, warmup=1, repeat=1)
        self.assertEqual("".join(calls), "AB" + "ABBA" * 3)

    def test_three_arms_on_cpu_and_restoration(self):
        model = nn.ModuleList([nn.Linear(1024, 3072, bias=False) for _ in range(2)]
                              + [nn.Linear(1024, 2) for _ in range(5)])
        model.config = SimpleNamespace(num_hidden_layers=1)
        batches = [torch.randn(1, 1, 1024) for _ in range(2)]
        plugin = proj.fa.Plugin("cpu_probe", "torch", lambda: torch, {"linear": lambda lib: lib.mm},
                                tier="vendor")
        info = dict(backend="cpu", device="cpu", chip="cpu", image_id="local")

        def score(net, x):
            return torch.cat([layer(x).flatten()[:2] for layer in net])

        with torch.inference_mode(), patch.object(proj.q, "score", score):
            result = proj.sweep(model, batches, None, info, plugin, lambda _: None)
        self.assertTrue(all(len(times) == 6 for times in result["ms_per_query"].values()))
        self.assertTrue(all("forward" not in vars(layer) for layer in model))
        self.assertEqual(result["trial"]["max_abs"], 0)
