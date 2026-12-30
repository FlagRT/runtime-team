"""The P800 inference setting belongs only to the F04 verification process."""
import json
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CASES = Path(__file__).resolve().parents[2]


class LaunchTest(unittest.TestCase):
    def invoke(self, case, setting, observed):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ):
            if setting is None:
                os.environ.pop("BKCL_INFERENCE", None)
            else:
                os.environ["BKCL_INFERENCE"] = setting
            work = Path(tmp)
            scripts = CASES / (case + "-kunlunxin") / "scripts"
            self.commands = []

            def execute(argv, **kwargs):
                self.commands.append(argv)
                verdict = dict(metrics=dict(bkcl_inference=observed), checks=dict(existing=True))
                (work / "verdict.json").write_text(json.dumps(verdict))

            ctx = SimpleNamespace(scripts=scripts, work=work, python="python", group="runtime",
                                  cards=[4, 6], exec=execute)
            return runpy.run_path(str(scripts / "case.py"))["run"](ctx)

    def test_explicit_settings_and_unset(self):
        for setting in ("1", "0", None):
            with self.subTest(setting=setting):
                result = self.invoke("comm-tp2", setting, setting)
                prefix = ["env", "BKCL_INFERENCE=" + setting] if setting else []
                self.assertEqual(self.commands, [[*prefix, "python", "-B", "/case/out/validator/verify.py",
                                                  "runtime", "4", "6"]])
                self.assertEqual(result["metrics"].get("requested_bkcl_inference"), setting)
                self.assertEqual(result["checks"], {"existing": True})

    def test_other_cases_do_not_forward_bkcl(self):
        for case in ("oracle", "components-replay"):
            with self.subTest(case=case):
                self.invoke(case, "1", None)
                self.assertEqual(self.commands[0][0], "python")

    def test_invalid_or_lost_value(self):
        with self.assertRaisesRegex(ValueError, "expects BKCL_INFERENCE"):
            self.invoke("comm-tp2", "yes", None)
        self.assertEqual(self.commands, [])
        with self.assertRaisesRegex(ValueError, "differs"):
            self.invoke("comm-tp2", "1", None)


if __name__ == "__main__":
    unittest.main()
