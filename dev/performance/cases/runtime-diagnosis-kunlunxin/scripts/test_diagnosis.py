"""Offline tests for UUID joins and F03 stall evidence."""
import unittest

from diagnosis import check_pause
from monitor_checks import Watch, entity_for


class DiagnosisChecks(unittest.TestCase):
    def setUp(self):
        self.check = {
            "ok": True, "source": "kunlunxin-nvml-compat",
            "entities": [{"entity": "chip:GPU-abc"}, {"entity": "chip:GPU-def"}],
            "metrics": [{"name": m} for m in ("memory.total", "memory.used")],
        }
        self.events = {
            "pause_start": dict(raw_ns=4_000_000_000, requests=20),
            "resume": dict(raw_ns=13_000_000_000, requests=20),
            "finished": dict(raw_ns=19_000_000_000, requests=50),
        }
        self.findings = [
            dict(id="one", rule="hang.no_progress", state=s, revision=i, observed_at=t * 1_000_000_000)
            for i, (s, t) in enumerate([("open", 8), ("resolved", 16)], 1)
        ]

    def test_exact_identity_and_unique_match(self):
        self.assertEqual(entity_for(self.check, "P800-DEF"), "chip:GPU-def")
        with self.assertRaises(ValueError):
            entity_for(self.check, "GPU-xyz")
        self.check["entities"].append({"entity": "chip:P800-def"})
        with self.assertRaises(ValueError):
            entity_for(self.check, "GPU-def")

    def test_host_only_is_insufficient(self):
        self.check["source"] = "host-procfs"
        with self.assertRaises(ValueError):
            entity_for(self.check, "GPU-def")

    def test_reject_wrong_session_or_chip(self):
        watch = Watch(".", "GPU-def")
        watch.session, watch.entity = {"id": "watch"}, "chip:GPU-def"
        device = dict(entity=watch.entity, status="available", logical_device="cuda:0")
        ref = dict(session_id="watch", devices=[device])
        self.assertEqual(watch.check_mapping(dict(reference=ref)), device)
        for change in ({"session_id": "other"}, {"devices": [dict(device, entity="chip:GPU-abc")]}):
            with self.assertRaises(ValueError):
                watch.check_mapping(dict(reference={**ref, **change}))

    def test_closed_stall(self):
        result = check_pause(self.events, self.findings)
        self.assertEqual(result["observed_pause_s"], 9)
        self.assertEqual(result["detection_after_pause_s"], 4)
        self.assertEqual(result["clearance_after_resume_s"], 3)

    def test_open_after_resume_or_missing_resolution(self):
        with self.assertRaises(ValueError):
            check_pause(self.events, self.findings[:1])
        self.findings[0]["observed_at"] = 14_000_000_000
        with self.assertRaises(ValueError):
            check_pause(self.events, self.findings)

    def test_request_during_pause(self):
        self.events["resume"]["requests"] += 1
        with self.assertRaises(ValueError):
            check_pause(self.events, self.findings)


if __name__ == "__main__":
    unittest.main()
