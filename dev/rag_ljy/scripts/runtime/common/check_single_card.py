"""Verify the RAG API after the isolated device-context sampler has started."""
import json
import os
import sys
import time
from urllib.request import ProxyHandler, build_opener


def validate(health, backend, card):
    memory = health["device_memory"]
    if memory["status"] != "ok" or memory.get("stale", True):
        return False
    admission = health["memory_admission"]
    policy = admission["config"]
    if (health["status"] != "ready" or health.get("memory_topology") != "shared_device"
            or health.get("physical_card") != card or memory.get("backend") != backend
            or memory.get("source") != "device-context.runtime.memory_stats"
            or memory.get("device") != "cuda:0" or not admission["enabled"]
            or health["memory_estimation"].get("fault") or not policy["estimate_requests"]
            or (policy["high_watermark"], policy["low_watermark"], policy["safety_margin_mib"]) != (.85, .75, 5120)
            or health["generation"]["execution_profile"].get("backend") != "vllm"
            or set(health.get("retrieval_backends", [])) != {"elasticsearch", "milvus"}):
        raise RuntimeError(f"Unexpected {backend} workflow configuration or estimator fault on card {card}")
    return admission["status"] in ("ready", "paused")


def main():
    backend = os.environ["DC_BACKEND"]
    card = int(os.environ["RAG_GENERATION_DIE"])
    opener = build_opener(ProxyHandler({}))
    for _ in range(60):
        with opener.open("http://127.0.0.1:8088/health", timeout=3) as response:
            h = json.load(response)
        if validate(h, backend, card):
            print(f"WORKFLOW=ready card={card} admission={h['memory_admission']['status']}")
            return
        time.sleep(.5)
    sys.exit(f"No fresh {backend} telemetry or admission unavailable")


if __name__ == "__main__":
    main()
