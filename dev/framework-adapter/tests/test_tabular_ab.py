"""CPU-only controls for reporting and input guards, not hardware validation."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
from examples import tabular_ab as tab


class Tabular(unittest.TestCase):
    def setUp(self):
        cache = TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.file = Path(cache.name) / "fixture.txt"
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for item in ("FLAGRT_ADAPTER_ENABLED", "FLAGRT_ADAPTER_MODE", "FLAGRT_ADAPTER_OPT_IN"):
            os.environ.pop(item, None)

    def arguments(self, name):
        if name == "esmm":
            lines = [f"meta,{i%2},{int(i==1)},101:{i+1}" for i in range(8)]
        else:
            lines = ["\t".join([str(i%2)] + [str(i+1)] * 13 + ["e"] * 26) for i in range(8)]
        self.file.write_text("\n".join(lines))
        return tab.parser().parse_args(["--model", name, "--data", str(self.file),
                                        "--batch", "2", "--steps", "3", "--queries", "2", "--trial"])

    def test_paths(self):
        for name, sites in (("esmm", 8), ("dlrm", 3)):
            result = tab.compare(self.arguments(name))
            self.assertEqual(result["status"], "cpu_control")
            for phase, count in (("train", 3), ("inference", 1)):
                for route, reason in (("fallback", "no_capability"), ("prefer_native", "prefer_native")):
                    summary = result["runs"][route][phase]["summary"]
                    self.assertEqual(summary["native_reasons"], {reason: count * sites})
                    self.assertEqual(summary["target"], 0)
                control = result["runs"]["aten_pair_control"]
                self.assertEqual(control[phase]["summary"]["target"], count * sites)
                self.assertEqual(max(control["max_abs"].values()), 0)
            if name == "esmm":
                self.assertIsNone(control["metrics"]["joint_purchase"]["auc"])

    def test_no_automatic_trial(self):
        args = self.arguments("dlrm")
        args.trial = False
        self.assertEqual(set(tab.compare(args)["runs"]), {"bare", "fallback"})

    def test_overlapping_features_rejected(self):
        self.arguments("esmm")
        self.file.write_text("a,1,0,101:3\nb,0,0,101:3\n")
        with self.assertRaisesRegex(ValueError, "insufficient"):
            tab.split("esmm", self.file, None, 1, 1)

    def test_missing_backward_does_not_grant_candidate(self):
        x = torch.randn(2, 39)
        x[:, 13:] = 1
        cfg, skipped = tab.trial_config(tab.Task("dlrm"), (x, torch.ones(2, 1)),
                                          tab.fa.Stack("cpu","cpu","cpu","local","test","test"),
                                          SimpleNamespace(relu=torch.relu))
        self.assertFalse(cfg.rules)
        self.assertEqual(skipped, {"relu": "missing_pair"})

    def test_overridden_switch_cannot_look_like_a_pass(self):
        os.environ["FLAGRT_ADAPTER_ENABLED"] = "0"
        with self.assertRaisesRegex(RuntimeError, "unexpected mode"):
            tab.compare(self.arguments("dlrm"))
