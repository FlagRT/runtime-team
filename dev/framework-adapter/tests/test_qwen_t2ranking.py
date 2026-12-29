"""CPU regression tests for the Qwen sample and the 0.4.0 image-side policy."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch

from examples import qwen_t2ranking as q
from examples.adapter_policy import configure


def args(*extra):
    return q.parser_for_run().parse_args(["--model", "model", "--shard", "shard", *extra])


class QwenSampleTests(unittest.TestCase):
    def setUp(self):
        clean = patch.dict(os.environ)
        clean.start()
        self.addCleanup(clean.stop)
        for key in ("FLAGRT_ADAPTER_OPT_IN", "FLAGRT_ADAPTER_ENABLED", "FLAGRT_ADAPTER_MODE"):
            os.environ.pop(key, None)

    def test_no_grant_on_hardware(self):
        for device in ("ascend", "kunlun", "ppu"):
            for op in ("silu", "rms_norm"):
                routes, policy = q.route_plan(args("--device", device, "--opt-in", op))
                self.assertEqual(list(routes), ["bare", "fallback"])
                self.assertFalse(routes["fallback"].rules)
                blocked = device == "ascend" and op == "rms_norm"
                self.assertEqual(policy["candidate_skipped"], "blocked" if blocked else "no_capability")

    def test_ascend_blacklist_applies_even_to_injected_rule(self):
        base = q.norm_control()
        rule = base.rules[0]
        rule = replace(rule, stack=replace(rule.stack, backend="ascend", device="npu"))
        base = replace(base, provider="flag_gems", rules=(rule,))
        os.environ["FLAGRT_ADAPTER_OPT_IN"] = "rms_norm"
        actual, settings = configure("ascend", base)
        self.assertEqual(settings["rms_norm"], "blocked")
        self.assertEqual(actual.rules, ())

    def test_cli_env_and_master_switch(self):
        os.environ["FLAGRT_ADAPTER_OPT_IN"] = "rms_norm"
        routes, _ = q.route_plan(args())
        self.assertEqual(list(routes), ["bare", "fallback", "opt_in"])
        with self.assertRaises(ValueError):
            q.route_plan(args("--force-native", "silu"))
        os.environ["FLAGRT_ADAPTER_ENABLED"] = "0"
        routes, policy = q.route_plan(args())
        self.assertEqual(policy["candidate_skipped"], "disabled")
        self.assertNotIn("opt_in", routes)
        os.environ["FLAGRT_ADAPTER_OPT_IN"] = "*"
        with self.assertRaises(ValueError):
            q.route_plan(args())

    def test_cpu_preference_is_not_a_grant(self):
        base = q.fa.cpu_control()
        rule = replace(base.rules[0], prefer_native=True)
        model = torch.nn.SiLU()

        def route(rule, **kwargs):
            config, _ = configure("cpu", replace(base, rules=(rule,)), **kwargs)
            with q.fa.attach(model, config=config) as run:
                model(torch.ones(3))
            return run.report()["policy"]["silu"]

        self.assertEqual(route(rule), "prefer_native")
        self.assertEqual(route(rule, opt_in=("silu",)), "opt_in")
        self.assertEqual(route(rule, force_native=("silu",)), "no_capability")
        for field, reason in (("verified", "unverified"), ("backward", "no_backward")):
            self.assertEqual(route(replace(rule, **{field: False}), opt_in=("silu",)), reason)

    def test_backend_identity(self):
        for backend, name in (("ascend", "Ascend910_9382"), ("kunlun", "P800"), ("ppu", "PPU-ZW810E")):
            self.assertEqual(q.check_chip(backend, name, {}), name)
        for backend, name in (("kunlun", "GPU"), ("ppu", "P800"), ("kunlun", "PPU-ZW810E")):
            with self.assertRaises(ValueError):
                q.check_chip(backend, name, {})

    def test_generic_gpu_requires_mapping_and_both_vendor_markers(self):
        proof = dict(chip="P800", smi_index=0, pci_bus="0000:03:00.0",
                     device_node="/dev/xpu0", resource_sha256="a" * 64)
        host = dict(backend="kunlun", physical_device=0, chip_evidence=proof)
        with patch.object(q.util, "find_spec", return_value=True) as vendor, \
                patch.object(Path, "is_dir", return_value=True) as driver:
            self.assertEqual(q.check_chip("kunlun", "GPU", host), "P800")
            for index in (False, 1):
                with self.assertRaises(ValueError):
                    q.check_chip("kunlun", "GPU", dict(host, chip_evidence=dict(proof, smi_index=index)))
            for module, present in ((None, True), (True, False)):
                vendor.return_value, driver.return_value = module, present
                with self.assertRaises(ValueError):
                    q.check_chip("kunlun", "GPU", host)

    def test_wrong_image_or_missing_driver_rejected_before_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "host.json"
            record = dict(backend="kunlun", image_id="sha256:" + "a" * 64, physical_device=1)
            path.write_text(json.dumps(record))
            cli = ["--device", "kunlun", "--host-info", str(path)]
            with self.assertRaisesRegex(ValueError, "launcher"):
                q.select_device(args(*cli))
            path.write_text(json.dumps(dict(record, driver_id="fixture")))
            with self.assertRaisesRegex(ValueError, "launcher"):
                q.select_device(args(*cli, "--image-id", "sha256:" + "b" * 64))

    def test_device_selection_uses_group_runtime_and_rejects_shared_visibility(self):
        import runtime

        # Only discovery and backend names are real here; no device API may run.
        for backend, name in (("ascend", "Ascend910_9382"), ("kunlun", "P800"), ("ppu", "PPU-ZW810E")):
            kind = "npu" if backend == "ascend" else "cuda"
            api = SimpleNamespace(get_device_name=lambda i: name, current_device=lambda: 0)
            with patch.dict(sys.modules, torch_npu=SimpleNamespace(__version__="fixture")), \
                    patch.object(torch, kind, api, create=True), \
                    patch.object(runtime, "device_count", return_value=1) as count, \
                    patch.object(runtime, "set_device") as bind:
                command = args("--device", backend)
                rt, info = q.select_device(command)
                self.assertEqual((rt.current().name, info["device"], info["chip"]), (backend, kind, name))
                bind.assert_called_once_with(0)
                for n in (0, 2):
                    count.return_value = n
                    with self.assertRaisesRegex(RuntimeError, "exactly one"):
                        q.select_device(command)
                bind.assert_called_once_with(0)

    def test_real_context_registry_without_device_calls(self):
        import runtime

        for backend, device in (("ascend", "npu"), ("kunlun", "cuda"), ("ppu", "cuda")):
            runtime.use(backend)
            module = torch.nn.SiLU()
            with (patch.object(runtime, "synchronize", side_effect=AssertionError),
                  patch.object(runtime, "current", wraps=runtime.current) as current,
                  q.fa.attach(module, runtime=runtime) as run):
                module(torch.ones(2, 3))
                current.assert_called_once_with()
            data = run.report()
            self.assertEqual((data["backend"], data["device"]), (backend, device))
            self.assertEqual(data["summary"]["native_reasons"], {"no_capability": 1})
            if "device_context" in data:
                self.assertEqual(data["device_context"], runtime.__component_version__)

    def test_force_native_does_not_schedule_a_third_run(self):
        routes, policy = q.route_plan(args("--force-native", "silu"))
        self.assertEqual(policy["candidate_skipped"], "native")
        self.assertEqual(list(routes), ["bare", "fallback"])
        self.assertFalse(any(rule.op == "silu" for rule in routes["fallback"].rules))

    def test_inference_only_uses_frozen_model_and_reports_no_training(self):
        model = torch.nn.Sequential(torch.nn.Linear(3, 3), torch.nn.SiLU())
        model.config = SimpleNamespace(num_hidden_layers=1)
        initial = [p.detach().clone() for p in model.parameters()]

        def held_out(options, tokenizer):
            self.assertEqual((options.steps, options.warmup), (0, 0))
            return [], [torch.eye(3)]

        def rank(net, batch):
            self.assertFalse(net.training)
            self.assertTrue(torch.is_inference_mode_enabled())
            return net(batch)[0]

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "result.json"
            with patch.object(q.AutoTokenizer, "from_pretrained"), \
                    patch.object(q.AutoModel, "from_pretrained", return_value=model), \
                    patch.object(q, "batches", held_out), patch.object(q, "score", rank), \
                    patch.object(torch.optim, "AdamW", side_effect=AssertionError("unexpected optimizer")):
                q.main(args("--inference-only", "--rounds", "1", "--queries", "1", "--out", str(path)))
            report = json.loads(path.read_text())
        self.assertEqual(report["trainable"], 0)
        self.assertTrue(all(not p.requires_grad and torch.equal(p, old)
                            for p, old in zip(model.parameters(), initial)))
        self.assertIsNone(report["train"])
        self.assertEqual(report["runs"][1]["inference"]["summary"]["calls"], 2)
        for pair in report["paired"]:
            self.assertTrue(pair["same_ranks"])
            self.assertIsNone(pair["max_loss_delta"])
            self.assertIsNone(pair["train_pct"])

    def test_inference_only_rejects_training_settings(self):
        for flag in ("--steps", "--warmup", "--profile-dir"):
            with self.assertRaisesRegex(ValueError, "--inference-only"):
                q.main(args("--inference-only", flag, "2"))

    def test_ppu_and_kunlun_do_not_share_rules(self):
        config = q.fa.cpu_control()
        rule = config.rules[0]
        rule = replace(rule, stack=replace(rule.stack, backend="kunlun", device="cuda"))
        config = replace(config, provider="flag_gems", rules=(rule,))
        self.assertTrue(configure("kunlun", config)[0].rules[0].prefer_native)
        self.assertFalse(configure("ppu", config, opt_in=("silu",))[0].rules)

    def test_failure_preserves_previous_results_without_computing_overhead(self):
        def interrupt(args, model, training, validation, route, runtime, config):
            if route == "control":
                raise RuntimeError("injected")
            with torch.no_grad():
                model.weight.add_(1)
            return dict(route=route, loss=[1.], ranks=[1], train_ms=1., infer_ms=1., mrr10=1., hit1=1.)

        model = torch.nn.Linear(1, 1, bias=False)
        model.config = type("Config", (), {"num_hidden_layers": 1})()

        def fail_run(args, runtime, routes, report, progress):
            q.compare_routes(args, model, [], [], runtime, [model.weight], routes, report, progress)

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "result.json"
            command = args("--out", str(path))
            with patch.object(q, "run_model", fail_run), patch.object(q, "measure", interrupt), \
                    patch.object(q, "validate_calls"), self.assertRaisesRegex(RuntimeError, "injected"):
                q.main(command)
            report = json.loads(path.read_text())
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["current"], {"round": 1, "route": "control"})
            self.assertNotIn("train", report)
            self.assertEqual([row["route"] for row in report["runs"]], ["bare", "fallback"])
            events = [json.loads(line) for line in Path(str(path) + ".jsonl").read_text().splitlines()]
            self.assertEqual([e["completed"] for e in events if "completed" in e], report["runs"])
            with self.assertRaises(FileExistsError):
                q.main(command)
