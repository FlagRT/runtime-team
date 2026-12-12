"""Wait for a local vLLM endpoint and issue one generation request."""

import json
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


base_url = "http://127.0.0.1:8100"
model = "ptg1-kv-offload"
if sys.argv[1] == "ready":
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        try:
            with urlopen(base_url + "/v1/models", timeout=3) as response:
                models = json.load(response)["data"]
                if response.status == 200 and any(item["id"] == model for item in models):
                    print("HTTP 200 /v1/models", model)
                    sys.exit(0)
        except URLError:
            pass
        time.sleep(2)
    sys.exit("vLLM readiness timeout")

payload = {
    "model": model,
    "prompt": "Use this background to answer the final question. "
    + "The blue notebook is on the desk by the window. " * 20
    + "\nQuestion: What color is the notebook?\nAnswer:",
    "max_tokens": 24,
    "temperature": 0,
    "min_tokens": 8,
}
request = Request(
    base_url + "/v1/completions",
    data=json.dumps(payload).encode(),
    headers={"Content-Type": "application/json", "X-Request-Id": "ptg1-kv-offload"},
)
print("request", json.dumps(payload), flush=True)
with urlopen(request, timeout=180) as response:
    reply = json.load(response)
    print("HTTP", response.status, json.dumps(reply), flush=True)
    assert response.status == 200 and reply["model"] == model
    assert reply["choices"][0]["text"].strip()
    assert reply["choices"][0]["finish_reason"] in ("length", "stop")
    assert reply["usage"]["completion_tokens"] > 0
