# Copyright 2026 FlagOS Contributors
# Licensed under the Apache License, Version 2.0.
"""Offline unit tests for dev/performance/cases/vllm-serve-ascend910c."""

from __future__ import annotations

from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import threading
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import bench_vllm_embed as bench
import host as case_host
import verify as case_verify


class _MockEmbedHandler(BaseHTTPRequestHandler):
    dim = 16
    corrupt_dim = False

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        if self.path != "/v1/embeddings":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        inputs = body["input"]
        d = self.dim - 1 if self.corrupt_dim else self.dim
        data = []
        for idx, text in enumerate(inputs):
            base = float((sum(ord(ch) for ch in text) % 17) + 1)
            raw = [base + float(i) * 0.1 for i in range(d)]
            norm = math.sqrt(sum(x * x for x in raw))
            vec = [x / norm for x in raw]
            data.append({"object": "embedding", "index": idx, "embedding": vec})
        payload = json.dumps({"object": "list", "model": body["model"], "data": data}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class VllmServeCaseTests(unittest.TestCase):
    def test_bench_vllm_embed_against_local_mock_server(self) -> None:
        _MockEmbedHandler.dim = 16
        _MockEmbedHandler.corrupt_dim = False
        server = ThreadingHTTPServer(("127.0.0.1", 0), _MockEmbedHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = Path(tmp) / "bench.json"
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    rc = bench.main([
                        "--base-url", f"http://127.0.0.1:{port}/v1",
                        "--model", "qwen3-embedding-0.6b",
                        "--expected-dim", "16",
                        "--warmup", "2",
                        "--requests-c1", "4",
                        "--requests-c4", "4",
                        "--concurrency", "2",
                        "--out", str(out_path),
                    ])
                self.assertEqual(rc, 0)
                data = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(data["schema"], "flagperf.vllm-embed-bench/v1")
                self.assertFalse(data["torch_imported_in_client"])
                self.assertGreaterEqual(data["cross_phase_min_cosine"], 0.9999)
                self.assertEqual(data["phases"]["measure"]["embedding_dim"], 16)
                self.assertEqual(data["phases"]["measure_c2"]["requests"], 4)
                self.assertGreater(data["phases"]["measure"]["throughput_req_s"], 0.0)

                # Corrupt dimension must fail closed
                _MockEmbedHandler.corrupt_dim = True
                with self.assertRaisesRegex(RuntimeError, "dim mismatch"):
                    bench.post_embeddings(
                        f"http://127.0.0.1:{port}/v1",
                        "qwen3-embedding-0.6b",
                        ["hello"],
                        expected_dim=16,
                    )
        finally:
            server.shutdown()
            server.server_close()

    def test_verify_zero_drift_pip_diff(self) -> None:
        before = [
            {"name": "torch", "version": "2.10.0+cpu"},
            {"name": "vllm", "version": "0.20.2"},
            {"name": "flagos-device-context", "version": "0.4.0"},
        ]
        after = [*before, {"name": "flagperf-inference", "version": "0.3.1"}]
        diff = case_verify.check_zero_drift_pip_diff(before, after)
        self.assertEqual(diff["added"], {"flagperf-inference": "0.3.1"})
        self.assertEqual(diff["changed"], {})

        # Unexpected drift in parent package fails closed
        drifted = [
            {"name": "torch", "version": "2.10.1"},
            {"name": "vllm", "version": "0.20.2"},
            {"name": "flagos-device-context", "version": "0.4.0"},
            {"name": "flagperf-inference", "version": "0.3.1"},
        ]
        with self.assertRaisesRegex(ValueError, "drift"):
            case_verify.check_zero_drift_pip_diff(before, drifted)

        # Already baked in parent fails closed
        with self.assertRaisesRegex(ValueError, "preinstalled"):
            case_verify.check_zero_drift_pip_diff(after, after)

    def test_host_dry_run_plan_without_docker_or_npu(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            rc = case_host.main(["--dry-run"])
        self.assertEqual(rc, 0)
        plan = json.loads(stdout.getvalue())
        self.assertEqual(plan["case"], "vllm-serve-ascend910c")
        self.assertEqual(plan["delivery_mode"], "container-startup-install")
        self.assertEqual(plan["flagperf_package"], "flagperf-inference==0.3.1")
        self.assertEqual(plan["serve_config"]["SERVE_FORM"], "embed")
        self.assertEqual(len(plan["serve_script_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
