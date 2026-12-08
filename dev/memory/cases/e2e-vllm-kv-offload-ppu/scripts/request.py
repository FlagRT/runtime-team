"""Send one generation request and check the request-time connector log."""
import json
from pathlib import Path
import re
import sys
import time
from urllib.request import ProxyHandler, Request, build_opener


BASE = "http://127.0.0.1:8100/v1"
MODEL = "qwen2.5-0.5b-instruct"
OUT = Path("/case-out")
LOG = OUT / "vllm.log"
OPENER = build_opener(ProxyHandler({}))


def call(endpoint, timeout, body=None):
    payload = None if body is None else json.dumps(body).encode()
    request = Request(BASE + endpoint, data=payload, headers={"Content-Type": "application/json"})
    with OPENER.open(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"Unexpected HTTP status {response.status}")
        return json.load(response)


def wait_ready():
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        try:
            response = call("/models", 3)
            if any(model["id"] == MODEL for model in response["data"]):
                print("READY_HTTP_200")
                return
        except OSError:
            pass
        time.sleep(2)
    raise RuntimeError("vLLM readiness timed out")


def infer():
    (OUT / "request-log-offset").write_text(str(LOG.stat().st_size))
    prompt = ("The following passage describes the geography and history of a small island. "
              "It has a harbor, two hills, and a school built near the shore. ") * 12
    body = {"model": MODEL, "prompt": prompt + "Summarize the passage in one sentence.\n",
            "max_tokens": 16, "temperature": 0}
    (OUT / "request.json").write_text(json.dumps(body, indent=2) + "\n")
    response = call("/completions", 120, body)
    (OUT / "response.json").write_text(json.dumps(response, ensure_ascii=False, indent=2) + "\n")
    if not (response["model"] == MODEL and response["choices"][0]["text"].strip()
            and response["usage"]["completion_tokens"] > 0):
        raise RuntimeError("Completion was empty or did not come from the selected model")
    print("INFERENCE_HTTP_200 request_id=" + response["id"])


def check_connector():
    offset = int((OUT / "request-log-offset").read_text())
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with LOG.open("rb") as file:
            file.seek(offset)
            lines = file.read().decode(errors="replace").splitlines()
        scheduler = [line for line in lines
                     if re.search(r"\[PpuOffload-SCHED\] entry .*n_hashes=[1-9]", line)]
        stores = [line for line in lines
                  if re.search(r"\[PpuOffload-DMA\] store blocks=[1-9]", line)]
        (OUT / "connector-checkpoints.txt").write_text("\n".join(scheduler + stores) + "\n")
        if scheduler and stores:
            print("CONNECTOR_SCHED_AND_STORE")
            return
        time.sleep(1)
    raise RuntimeError("Missing request-time scheduler or positive-block store checkpoint")


if __name__ == "__main__":
    {"ready": wait_ready, "infer": infer, "connector": check_connector}[sys.argv[1]]()
