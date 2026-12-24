"""Check the live deployment and send one full RAG request to each store."""
import argparse
import json
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from check_single_card import validate


def wait_for_admission(call, platform, card, timeout=90):
    """Poll health only. Never retry a submitted query, even on HTTP 503."""
    deadline = time.monotonic() + timeout
    stages = ("embedding_rerank", "generation")
    waiting = None
    while True:
        h = call("/health")
        if h["memory_estimation"].get("fault"):
            raise SystemExit("Memory estimator fault")
        if platform != "ascend" and not validate(h, "kunlun" if platform == "p800" else "ppu", card):
            raise SystemExit("Device telemetry is not ready")
        blocked = []
        for stage in stages:
            reading = h["device_memory_by_stage"][stage]
            if platform == "ascend":
                die = 2 * card + int(stage == "embedding_rerank")
                if reading.get("physical_die") != die or reading.get("backend") != "ascend":
                    raise SystemExit(f"Unexpected {stage} device")
            if reading.get("status") != "ok" or reading.get("stale", True):
                raise SystemExit(f"Invalid {stage} telemetry")
            state = h["memory_admission_by_stage"][stage]
            policy = state["config"]
            if not state["enabled"] or (policy["high_watermark"], policy["low_watermark"],
                                        policy["safety_margin_mib"]) != (.85, .75, 5120):
                raise SystemExit(f"Unexpected {stage} admission policy")
            if state["status"] != "ready":
                if state.get("reason") != "memory_pressure":
                    raise SystemExit(f"Check {stage} admission: {state.get('reason')}")
                blocked.append(stage)
            elif state.get("pending_release_mib"):
                blocked.append(stage + " pending release")
        if not blocked:
            return
        if time.monotonic() >= deadline:
            raise SystemExit(f"Admission did not recover within {timeout}s: {blocked}")
        if blocked != waiting:
            print("Waiting for admission:", ", ".join(blocked), flush=True)
            waiting = blocked
        time.sleep(.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("ascend", "p800", "ppu"))
    parser.add_argument("card", type=int)
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    opener = build_opener(ProxyHandler({}))

    def call(path, body=None):
        req = Request(base + path, data=json.dumps(body).encode() if body else None,
                      headers={"Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=180 if body else 5) as resp:
                return json.load(resp)
        except HTTPError as exc:
            raise SystemExit(f"{path} HTTP {exc.code}: {exc.read(500).decode(errors='replace')}") from exc

    for store in ("milvus", "elasticsearch"):
        wait_for_admission(call, args.platform, args.card)
        result = call("/query", {"query": "What foods are good sources of dietary fiber?",
                                 "retrieval_backend": store, "generate": True, "max_new_tokens": 32})
        if (result.get("retrieval_backend") != store or result.get("generation_backend") != "vllm"
                or not result.get("hits") or not result.get("sources") or not result.get("answer", "").strip()
                or not 0 < result["usage"]["output_tokens"] <= 32):
            raise SystemExit(f"{store}: invalid RAG response")
        print(json.dumps(dict(backend=store, hits=len(result["hits"]), usage=result["usage"],
                              answer=result["answer"]), ensure_ascii=False), flush=True)
    wait_for_admission(call, args.platform, args.card)


if __name__ == "__main__":
    main()
