#!/usr/bin/env python3
"""Run one real generation and verify connector activation and a completed store."""

import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

OUT = Path("/tmp/fm-case")
MODEL_NAME = "qwen2.5-1.5b-kv-e2e"
HOST = "127.0.0.1"
PORT = "8100"
BASE = f"http://{HOST}:{PORT}"
MARKERS = ("swap", "register", "diag", "transfers")


def http(path, filename, payload=None, timeout=3):
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(BASE + path, data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        content = response.read()
        (OUT / filename).write_bytes(content)
        return response.status, json.loads(content)


def generation_ok(status, data):
    if status != 200 or data.get("error") or data.get("model") != MODEL_NAME or not data.get("id"):
        return False
    choices = data.get("choices") or []
    tokens = (data.get("usage") or {}).get("completion_tokens")
    if not choices or type(tokens) is not int or tokens <= 0:
        return False
    choice = choices[0]
    text = choice.get("text")
    return (isinstance(text, str) and bool(text.strip())
            and choice.get("finish_reason") in ("stop", "length"))


def wait_for_model(server):
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"vLLM exited before ready, exit={server.returncode}")
        try:
            status, data = http("/v1/models", "models.json")
            if status == 200 and MODEL_NAME in [item["id"] for item in data["data"]]:
                return
        except (URLError, TimeoutError):
            pass
        time.sleep(2)
    raise RuntimeError("vLLM readiness timed out")


def collect_checkpoints(request_id):
    snippets = {}
    for name in MARKERS:
        marker = Path(f"/tmp/w2x_marker_{name}.txt")
        if marker.is_file():
            raw = marker.read_text()
            (OUT / marker.name).write_text(raw)
            snippets[name] = raw
        else:
            snippets[name] = ""
    server_log = (OUT / "vllm.log").read_text(errors="replace")
    startup = [line for line in server_log.splitlines() if any(text in line for text in
               ("XpuSimpleCPUOffloadWorker: host memory mode:", "XpuCopyBackend: started"))]
    requests = [line for line in snippets["diag"].splitlines()
                if line.startswith("cpu_lookup ") and f"req={request_id}" in line]
    submitted = re.findall(r"\bstore n_blocks=[1-9]\d* event=(\d+)\b", snippets["transfers"])
    finished = set()
    for counters in re.findall(r"worker_meta received completed_store=(\{[^}]*\})",
                               snippets["diag"]):
        finished.update(str(idx) for idx, count in ast.literal_eval(counters).items() if count > 0)
    checks = {
        "xpu_worker_swapped": "handler=XpuSimpleCPUOffloadWorker" in snippets["swap"],
        "cache_registered": "register COMPLETED" in snippets["register"],
        "copy_backend_started": (
            any(line.startswith("backend init done pin_modes=")
                for line in snippets["register"].splitlines())
            or any("XpuCopyBackend: started" in line for line in startup)
        ),
        "request_reached_connector": bool(requests),
        "completed_d2h_store": bool(set(submitted) & finished),
    }
    evidence_lines = [*startup, *requests[:8]]
    for name in MARKERS:
        evidence_lines.extend([f"--- w2x_marker_{name}.txt (last 20 lines) ---",
                               *snippets[name].splitlines()[-20:]])
    (OUT / "checkpoints.txt").write_text("\n".join(evidence_lines) + "\n")
    return checks


def main():
    OUT.mkdir()
    steps = dict.fromkeys(("vllm_ready", "inference", "connector_offload"), "NOT_RUN")
    result = {"steps": steps, "host": HOST, "port": int(PORT), "model": MODEL_NAME}
    stage = "vllm_ready"
    server = None
    try:
        env = dict(os.environ)
        env.pop("XPU_EVENT_KL3_ENABLE", None)
        env.update(
            # Gloo tried eth0 in this stack; the isolated container has loopback only.
            GLOO_SOCKET_IFNAME="lo",
            CUDA_VISIBLE_DEVICES="0", DC_BACKEND="kunlun", SERVE_HOST=HOST, SERVE_PORT=PORT,
            VLLM_FL_PLATFORM="kunlunxin", VLLM_FL_PREFER="vendor", GEMS_VENDOR="kunlunxin",
            USE_FLAGGEMS="0", KLX_USE_AUTOTUNE="0", HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1", PATH=str(Path(sys.executable).parent) + ":" + env["PATH"],
        )
        config = {
            "kv_connector": "XpuSimpleCPUOffloadConnector",
            "kv_connector_module_path": "flagmemory.tiering.offload.xpu",
            "kv_role": "kv_both",
            "kv_connector_extra_config": {"cpu_bytes_to_use": 8589934592},
        }
        with (OUT / "vllm.log").open("w") as log:
            server = subprocess.Popen([
                "vllm", "serve", "/case-model", "--served-model-name", MODEL_NAME,
                "--host", HOST, "--port", PORT, "--tensor-parallel-size", "1",
                "--enforce-eager", "--enable-prefix-caching", "--gpu-memory-utilization", "0.25",
                "--kv-cache-memory-bytes", "134217728", "--max-model-len", "1024",
                "--max-num-seqs", "4", "--kv-transfer-config", json.dumps(config),
            ], env=env, stdout=log, stderr=subprocess.STDOUT)
        wait_for_model(server)
        steps[stage] = "PASS"

        stage = "inference"
        prompt = ("Water freezes at zero degrees Celsius. The freezing point describes the "
                  "transition from liquid water to solid ice at standard pressure. " * 25
                  + "\nQuestion: What is the freezing point of water in degrees Celsius?\nAnswer:")
        payload = {"model": MODEL_NAME, "prompt": prompt, "temperature": 0,
                   "max_tokens": 16, "ignore_eos": True}
        (OUT / "request.json").write_text(json.dumps(payload) + "\n")
        status, data = http("/v1/completions", "response.json", payload=payload, timeout=120)
        result["completion_http_status"] = status
        if not generation_ok(status, data):
            raise RuntimeError("response failed the HTTP, generation, or finish reason checks")
        request_id = data["id"]
        result["request_id"] = request_id
        result["usage"] = data["usage"]
        result["finish_reason"] = data["choices"][0]["finish_reason"]
        steps[stage] = "PASS"

        stage = "connector_offload"
        deadline = time.monotonic() + 20
        while True:
            result["checkpoints"] = collect_checkpoints(request_id)
            if all(result["checkpoints"].values()):
                break
            if time.monotonic() >= deadline:
                missing = [name for name, passed in result["checkpoints"].items() if not passed]
                raise RuntimeError("missing connector checkpoints: " + ", ".join(missing))
            time.sleep(1)
        steps[stage] = "PASS"
        return 0
    except Exception as exc:
        steps[stage] = "ERROR" if stage == "vllm_ready" else "FAIL"
        result["reason"] = f"{type(exc).__name__}: {exc}"
        return 2 if stage == "vllm_ready" else 1
    finally:
        (OUT / "probe.json").write_text(json.dumps(result, indent=2) + "\n")
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    sys.exit(main())
