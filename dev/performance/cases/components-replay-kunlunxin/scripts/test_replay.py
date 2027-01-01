"""Only different captured inputs with verified self-reproduction qualify."""
from pathlib import Path
import runpy
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "oracle-kunlunxin" / "scripts"))
module = runpy.run_path(str(HERE / "verify.py"))
candidates = module["candidates"]
replay_checks = module["replay_checks"]
replay_result = module["replay_result"]


class ReplayTest(unittest.TestCase):
    def test_real_divergence_and_four_ready_calls_are_independent(self):
        oracle = dict(boundary_gaps={}, paired_boundaries=31, aligned=True, all_blobs_paired=True,
                      first_status="ok", comparison_status="comparable")
        for first in (None, False, True):
            for count in (0, 2, 3, 4, 13):
                with self.subTest(first=first, count=count):
                    oracle["first_divergence"] = None if first is None else dict(numeric_difference_observed=first)
                    oracle["replay_statuses"] = {"replay_ready": count} if count else {"replay_same_input": 4}
                    checks, limits = replay_checks(oracle)
                    self.assertEqual(checks["numeric_component_divergence"], first is True)
                    self.assertEqual(checks["at_least_four_ready_calls"], count >= 4)
                    self.assertEqual(len(limits), (first is not True) + (count < 4))

    def test_only_ready_and_supported_targets_are_selected(self):
        key = "<root>.layers.9#0#op:aten::pow.Tensor_Scalar/0/0#0"
        rows = [dict(call_key=key, replay_status="replay_same_input", max_abs=10),
                dict(call_key=key.replace("pow.Tensor_Scalar", "rsqrt"), replay_status="replay_ready")]
        self.assertEqual(candidates(rows), {})
        rows.append(dict(call_key=key, replay_status="replay_ready", max_abs=0))
        self.assertEqual(candidates(rows), {"pow": key})

    def test_distinct_inputs_self_check_and_observed_route(self):
        def row(side):
            clean = dict(observed=[], observation_errors=[])
            hit = dict(function="pow_tensor_scalar", key="pow.Tensor_Scalar")
            return dict(input_side=side, call_key="key", input_digest=side, valid=True, reasons=[],
                        self_reproduction={s: dict(digest_equal=True) for s in ("ref", "cmp")},
                        routes=dict(ref=dict(clean, condition="off"), cmp=dict(clean, condition="on", observed=[hit])),
                        metrics=dict(digest_equal=True, max_abs=0, relative_l2=0, ulp_max=0))

        rows = [row("ref"), row("cmp")]
        doc = {"results": {"oracle.replay": dict(status="ok", data=rows)}}
        self.assertTrue(replay_result(doc, "pow", "key", with_perf=False)["ref"]["digest_equal"])
        rows[1]["input_digest"] = "ref"
        with self.assertRaisesRegex(ValueError, "identical source"):
            replay_result(doc, "pow", "key", with_perf=False)
        rows[1] = row("cmp")
        rows[1]["self_reproduction"]["cmp"]["digest_equal"] = False
        with self.assertRaisesRegex(ValueError, "side reproduction"):
            replay_result(doc, "pow", "key", with_perf=False)
        rows[1] = row("cmp")
        rows[1]["routes"]["cmp"]["observed"] = []
        with self.assertRaisesRegex(ValueError, "not observed"):
            replay_result(doc, "pow", "key", with_perf=False)


if __name__ == "__main__":
    unittest.main()
