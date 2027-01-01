"""A complete logical AllReduce count cannot imply full device timing."""
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "oracle-kunlunxin" / "scripts"))
module = runpy.run_path(str(HERE / "verify.py"))
group_metrics = module["group_metrics"]
output_checks = module["output_checks"]


class GroupTest(unittest.TestCase):
    def test_cross_backend_mismatch_fails_even_with_identical_ranks(self):
        metrics = {backend: dict(ranks=[dict(output_sha256=["a", "b"]) for _ in (0, 1)])
                   for backend in ("nccl", "flagcx")}
        checks, limits = output_checks(metrics)
        self.assertTrue(all(checks.values()))
        self.assertFalse(limits)
        metrics["flagcx"]["ranks"][1]["output_sha256"][1] = "changed"
        checks, limits = output_checks(metrics)
        self.assertFalse(checks["flagcx_rank_outputs_and_traces"])
        self.assertFalse(checks["cross_backend_output_equal"])
        self.assertEqual(len(limits), 2)
        metrics["flagcx"]["ranks"][0]["output_sha256"][1] = "changed"
        checks, limits = output_checks(metrics)
        self.assertTrue(checks["flagcx_rank_outputs_and_traces"])
        self.assertTrue(checks["nccl_rank_outputs_and_traces"])
        self.assertFalse(checks["cross_backend_output_equal"])
        self.assertEqual(len(limits), 1)

    def test_missing_links_stay_unknown_and_control_is_separate(self):
        rank = dict(forwards=3, forward_phases=dict(warmup=1, measure=2, unknown=0),
                    model_call_phases=dict(warmup=56, measure=112, unknown=0),
                    model_count_matches=True, allreduce=168, expected_allreduce=168,
                    model_calls=168, logical_calls=169, control_calls_count=1, other_calls=0)
        controls = [dict(rank=i, group="control", group_seq=0, backend="gloo") for i in (0, 1)]
        doc = dict(schema="flagprof-group-report/1", backend="nccl", group_id="tp", status="complete",
                   execution_status="complete", issues=[], model_call_count=168, paired_model_calls=0,
                   rank_counts=[dict(rank, rank=i) for i in (0, 1)], control_calls=controls, device_calls=[],
                   unlinked_logical_calls={"0": 169, "1": 169}, device_link_status="explicit_link_unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "result.json").write_text(json.dumps(doc))
            exports = root / "exports"
            exports.mkdir()
            (exports / "communication-control-calls.jsonl").write_text("\n".join(map(json.dumps, controls)))
            linked = exports / "communication-aligned.jsonl"
            linked.write_text("")
            observed = group_metrics(root, "nccl")
            self.assertFalse(observed["device_timing_complete"])
            self.assertIsNone(observed["median_diff_us"])
            linked.write_text(json.dumps(controls[0]))
            with self.assertRaisesRegex(ValueError, "control calls mixed"):
                group_metrics(root, "nccl")
            timing = dict(group="tp/model", group_seq=0, rank_device_union_ns=[101, 201],
                          cross_rank_min_observed_ns=101, cross_rank_max_observed_ns=201,
                          cross_rank_difference_ns=100)
            doc.update(device_calls=[timing], paired_model_calls=1, device_link_status="partial")
            (root / "result.json").write_text(json.dumps(doc))
            linked.write_text("")
            with self.assertRaisesRegex(ValueError, "missing or duplicate"):
                group_metrics(root, "nccl")
            linked.write_text(json.dumps(timing))
            self.assertEqual(group_metrics(root, "nccl")["median_diff_us"], 0.1)
            for bad_key in (dict(group="other/model"), dict(group_seq=168)):
                wrong = dict(timing, **bad_key)
                (root / "result.json").write_text(json.dumps(dict(doc, device_calls=[wrong])))
                linked.write_text(json.dumps(wrong))
                with self.assertRaisesRegex(ValueError, "outside model sequence"):
                    group_metrics(root, "nccl")
            linked.write_text(json.dumps(timing))
            doc["paired_model_calls"] = 2
            (root / "result.json").write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "pairing count"):
                group_metrics(root, "nccl")
            doc["rank_counts"][1]["allreduce"] = 167
            (root / "result.json").write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "model/control counts for rank 1"):
                group_metrics(root, "nccl")


if __name__ == "__main__":
    unittest.main()
