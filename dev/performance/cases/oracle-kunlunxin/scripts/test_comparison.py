"""Host-only negative guards for the shared P800 comparison receipts."""
import json
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import comparison as receipts
from comparison import artifact, inspect_perf, oracle_panels, restored_by_id


HERE = Path(__file__).resolve().parent


class HostTest(unittest.TestCase):
    def test_all_launchers_copy_the_actual_case_and_forward_host_cards(self):
        for name, group, cards in (("oracle", "native", [3]), ("oracle", "components", [3]),
                                   ("comm-tp2", "runtime", [2, 3]), ("components-replay", "runtime", [3])):
            with self.subTest(name=name, group=group), tempfile.TemporaryDirectory() as tmp:
                scripts = HERE.parents[1] / f"{name}-kunlunxin" / "scripts"
                ctx = SimpleNamespace(scripts=scripts, work=Path(tmp), cards=cards, group=group,
                                      python="/env/bin/python", exec=Mock())
                expected = dict(checks={"valid": True}, metrics={}, artifacts=[])
                (ctx.work / "verdict.json").write_text(json.dumps(expected))
                self.assertEqual(runpy.run_path(str(scripts / "case.py"))["run"](ctx), expected)
                self.assertEqual(ctx.exec.call_args.args[0], [
                    ctx.python, "-B", "/case/out/validator/verify.py", group, *map(str, cards)])
                for file in (scripts / "verify.py", HERE / "comparison.py"):
                    self.assertEqual((ctx.work / "validator" / file.name).read_bytes(), file.read_bytes())

    def test_physical_card_is_independent_of_device_minor(self):
        devices = [dict(physical_id=card, uuid=f"abc-{card}", pci_bdf=f"0000:{card}e:00.0",
                        host_device_node=f"/dev/xpu{i}", device_minor=i) for i, card in enumerate([2, 3])]
        observed = [dict(d, logical_device=i) for i, d in enumerate(devices)]
        with patch.dict(os.environ, {"FLAGPROF_P800_IDENTITY": "/case/identity.json",
                                     "CUDA_VISIBLE_DEVICES": "2,3"}, clear=True):
            for reverse in (False, True):
                with tempfile.TemporaryDirectory() as tmp, patch.object(receipts, "OUT", Path(tmp)), \
                     patch.object(receipts.os, "chdir"), patch.object(receipts, "read", side_effect=[
                         dict(devices=observed[::-1] if reverse else observed),
                         dict(source="xpu-smi", devices=devices), dict(model_sha256="abc", inputs_sha256="def")]):
                    if reverse:
                        with self.assertRaisesRegex(ValueError, "logical devices"):
                            receipts.prepare(["2", "3"], 2)
                    else:
                        self.assertEqual(receipts.prepare(["2", "3"], 2)["logical_devices"], [0, 1])


class ComparisonTest(unittest.TestCase):
    def test_partial_precision_panel_requires_recorded_cast_and_residual_sources(self):
        def row(key, op, sources, **kwargs):
            return dict(dict(call_key=key, boundary=f"op:aten::{op}/0/0", scope="<root>.layers.0",
                             level="full", status="ok", shape=[1, 9, 1024], ref_dtype="torch.float32",
                             cmp_dtype="torch.bfloat16", input_sources_ref=sources, input_sources_cmp=sources,
                             input_status="different", call_config_status="equal"), **kwargs)

        data = [row("x", "mul.Tensor", ["a", "b"])]
        data.extend(row(f"out{i}", "to.dtype", ["x"], call_config_status="different") for i in range(5))
        residual = "<root>.layers.0#0#in/0#0"
        for i in range(2):
            data.append(row(f"cast{i}", "to.dtype", [residual], cmp_dtype="torch.float32"))
            data.append(row(f"add{i}", "add.Tensor", [f"cast{i}", "x"],
                            input_status="misaligned_producer", input_sources_cmp=[residual, "x"]))
            residual = f"add{i}"
        alignment = dict(call_config_mismatch=5, misaligned_producer=2, source_unknown=0)

        def matches(rows):
            return receipts.precision_semantics(dict(data=rows, coverage=dict(alignment=alignment)))

        self.assertTrue(matches(data))
        for i, change in [(1, dict(boundary="op:aten::mul.Tensor/1/0")), (1, dict(level="digest")),
                          (1, dict(cmp_dtype="torch.float16")), (-2, dict(scope="another")),
                          (-2, dict(shape=[2])), (-1, dict(input_sources_cmp=["x", "x"])),
                          (-1, dict(input_sources_ref=["cast1", "absent"], input_sources_cmp=["add0", "absent"]))]:
            with self.subTest(i=i, change=change):
                changed = data.copy()
                changed[i] = dict(data[i], **change)
                self.assertFalse(matches(changed))
        self.assertFalse(matches(data[:-1]))
        self.assertFalse(matches(data + [data[0]]))
        alignment["source_unknown"] = 1
        self.assertFalse(matches(data))

    def test_only_declared_dtype_partial_can_satisfy_complete_pairing(self):
        oracle = dict(boundary_gaps={}, paired_boundaries=31, aligned=True, all_blobs_paired=True,
                      comparison_status="partial", first_status="ok", op_status="partial",
                      precision_semantics=True, declaration={"differences": ["dtype"]})
        checks, limits = receipts.oracle_checks(oracle)
        self.assertTrue(all(checks.values()))
        self.assertIn("partial", limits[0])
        for change in (dict(first_status="partial"), dict(precision_semantics=False), dict(aligned=False),
                       dict(boundary_gaps={"missing": ["output"]}), dict(all_blobs_paired=False),
                       dict(declaration={"differences": ["flaggems", "include"]})):
            with self.subTest(change=change):
                self.assertFalse(all(receipts.oracle_checks(dict(oracle, **change))[0].values()))

    def test_all_qwen_boundaries_required_even_when_both_sides_omit_the_same_row(self):
        rows = [dict(scope=f"<root>.layers.{i}", boundary="out", levels=["full"]) for i in range(28)]
        rows.extend([dict(scope="<root>.embed_tokens", boundary="out", levels=["full"]),
                     dict(scope="<root>", boundary="pooled", levels=["full"]),
                     dict(scope="<root>", boundary="output", levels=["full"])])

        def check(sample, **overrides):
            oracle = dict(boundary_gaps=receipts.boundary_gaps(sample), paired_boundaries=len(sample),
                          aligned=True, all_blobs_paired=True, first_status="ok", comparison_status="comparable")
            oracle.update(overrides)
            checks, limits = receipts.oracle_checks(oracle)
            self.assertEqual(all(checks.values()), not limits)
            return all(checks.values())

        self.assertTrue(check(rows))
        self.assertFalse(check(rows, first_status="partial"))
        self.assertFalse(check(rows, comparison_status="partial"))
        for i in (0, 27, 28, 29, 30):
            with self.subTest(omitted=rows[i]["scope"], boundary=rows[i]["boundary"]):
                self.assertFalse(check(rows[:i] + rows[i + 1:]))
        # Replacing a boundary with a duplicate still has the expected length.
        self.assertFalse(check([*rows[:-2], rows[0], rows[-1]]))
        self.assertFalse(check([*rows[1:], dict(rows[0], levels=["digest"])]))
        self.assertFalse(check(rows, aligned=False))
        self.assertFalse(check(rows, all_blobs_paired=False))

    def test_ambiguous_or_missing_rank(self):
        tag = dict(type="inspection", variant="cmp", rank=0, path="ref.json")
        wf = {"artifacts": [tag, tag]}
        for rank in (0, 1):
            with self.assertRaises(ValueError):
                artifact(wf, "inspection", "cmp", rank)

    def test_complete_import_with_unverified_trace_fails(self):
        trace = dict(import_status="complete", integrity="verified",
                     read_report={"writers": {"0": {"records": 7}}})
        doc = dict(schema="inspect/2", run=dict(run_id="a", manifest_status="complete"), traces=[trace])
        self.assertEqual(inspect_perf(doc)["trace_records"], 7)
        doc["traces"].append(dict(trace, integrity="unknown"))
        with self.assertRaises(ValueError):
            inspect_perf(doc)

    def test_missing_trace_or_device_events_fails(self):
        doc = dict(schema="inspect/2", run=dict(run_id="a", manifest_status="complete"), traces=[])
        with self.assertRaisesRegex(ValueError, "unverified performance trace"):
            inspect_perf(doc)
        for events, time_ns in ((0, 7), (1, 0), (1, None)):
            panel = dict(status="ok", data=[dict(events=events, device_work_ns=time_ns)])
            with patch.object(receipts, "read", return_value={"results": {"perf.device": panel}}):
                with self.assertRaisesRegex(ValueError, "missing device timing"):
                    receipts.device_report("report")

    def test_verify_failure_and_restore_file_count_drift_are_rejected(self):
        verified = dict(status="verified", files=5)
        with patch.object(receipts, "cli", side_effect=[None, json.dumps(dict(verified, status="failed"))]) as cli:
            with self.assertRaisesRegex(ValueError, "invalid sample archive"):
                receipts.archive("sample", "a", "b")
            self.assertEqual(cli.call_count, 2)
        with patch.object(receipts, "cli", side_effect=[None, json.dumps(verified),
                                                     json.dumps(dict(status="restored", files=4))]):
            with self.assertRaisesRegex(ValueError, "incomplete archive restore"):
                receipts.archive("sample", "a", "b")

    def test_undeclared_comparison_must_block_and_have_no_deltas(self):
        original = dict(schema="device-comparison/1", declaration={"differences": ["comm_backend"]},
                        comparisons=[dict(status="comparable")],
                        metric_comparisons=[dict(comparison_status="comparable", delta=1)])
        for status, reasons, delta in (("comparable", [], None), ("not_comparable", [], None),
                                       ("not_comparable", ["comm_backend"], 1)):
            negative = dict(comparisons=[dict(status=status, reasons=reasons)], metric_comparisons=[dict(delta=delta)])
            with patch.object(receipts, "read", side_effect=[original, negative]), \
                 patch.object(receipts, "cli"), patch.object(Path, "write_text"):
                with self.assertRaisesRegex(ValueError, "undeclared comparison"):
                    receipts.perf_comparison("job", {"comm_backend"})

    def test_restored_capture_is_not_a_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = {"root-0": root / "bundle", "root-1": root / "A"}
            paths["root-0"].mkdir()
            paths["root-1"].mkdir()
            (paths["root-0"] / "capture.json").write_text("{}")
            (paths["root-1"] / "manifest.json").write_text(json.dumps({"run_id": "A"}))
            self.assertEqual(restored_by_id(paths, [Path("A")]), {"A": root / "A"})
            with self.assertRaises(ValueError):
                restored_by_id(paths, [Path("A"), Path("B")])

    def test_different_model_is_not_an_allowed_dtype_change(self):
        entries = [dict(field="dtype", equal=False, declared=True, requirement="declare"),
                   dict(field="model_files", equal=False, requirement="must_equal")]
        doc = dict(schema="oracle-result/1", comparison_status="comparable", blocking_fields=[],
                   declaration=dict(differences=["dtype"]),
                   results={"oracle.identity_diff": dict(status="ok", data=entries)})
        with self.assertRaisesRegex(ValueError, "unmatched Oracle identities"):
            oracle_panels(doc, native=True)


if __name__ == "__main__":
    unittest.main()
