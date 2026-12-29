#!/usr/bin/env python3
# Copyright 2026 FlagOS Contributors
# Licensed under the Apache License, Version 2.0.
"""Deterministic HTTP embedding benchmark for vLLM serve_standard.sh with FlagPerf phase spans.

Uses Python standard library only (zero torch import in the HTTP client process) and
emits standard `cat='phase'` spans into any active `flagprof` attachment so host-side
DCMI `flagprof watch` telemetry aligns with `warmup`, `measure` (c=1), and `measure_c4` (c=4).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time
from typing import Any, Iterator, Sequence
import urllib.error
import urllib.request


DEFAULT_TEXTS = (
    "FlagPerf Ascend 910C vLLM standard serving observation sample one.",
    "FlagPerf Ascend 910C vLLM standard serving observation sample two.",
    "FlagPerf Ascend 910C vLLM standard serving observation sample three.",
    "FlagPerf Ascend 910C vLLM standard serving observation sample four.",
)


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


@contextmanager
def flagprof_phase(name: str, **attrs: Any) -> Iterator[None]:
    """Emit a standard flagprof phase span when running under `flagprof record`, else no-op."""
    handle = None
    try:
        import flagprof
        handle = flagprof.current_attachment()
    except Exception:
        handle = None
    if handle is None or getattr(handle, "context", None) is None or getattr(handle, "writer", None) is None:
        yield
        return
    from flagprof.probes.base import clock
    parent = handle.context.current_scope()
    start = clock()
    with handle.context.scope(name) as token:
        try:
            yield
        finally:
            event = {
                "t": "span",
                "ph": "x",
                "cat": "phase",
                "name": name,
                "corr": token.corr,
                "ts": start,
                "dur": clock() - start,
                "attrs": attrs,
            }
            if parent:
                event["parent"] = parent.corr
            handle.writer.emit(event)


def l2_norm(vec: Sequence[float]) -> float:
    return math.sqrt(sum(float(x) * float(x) for x in vec))


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    na = l2_norm(a)
    nb = l2_norm(b)
    if na == 0.0 or nb == 0.0:
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    return dot / (na * nb)


def percentile(sorted_values: Sequence[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    rank = (len(sorted_values) - 1) * (p / 100.0)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return float(sorted_values[lo])
    frac = rank - lo
    return float(sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac)


def post_embeddings(
    base_url: str,
    model: str,
    texts: Sequence[str],
    *,
    expected_dim: int | None = None,
    timeout_s: float = 120.0,
) -> tuple[float, list[list[float]]]:
    url = base_url.rstrip("/") + "/embeddings"
    payload = json.dumps({"model": model, "input": list(texts)}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        status = getattr(resp, "status", resp.getcode())
        if status != 200:
            raise RuntimeError(f"Unexpected HTTP status {status} from {url}")
        body = json.loads(resp.read().decode("utf-8"))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    rows = body.get("data")
    if not isinstance(rows, list) or len(rows) != len(texts):
        raise RuntimeError(
            f"Expected {len(texts)} embedding rows, got {len(rows) if isinstance(rows, list) else type(rows).__name__}"
        )
    rows = sorted(rows, key=lambda item: int(item.get("index", 0)))
    vectors: list[list[float]] = []
    for idx, row in enumerate(rows):
        vec = row.get("embedding")
        if not isinstance(vec, list) or not vec:
            raise RuntimeError(f"Row {idx} missing embedding vector")
        if expected_dim is not None and len(vec) != expected_dim:
            raise RuntimeError(f"Row {idx} embedding dim mismatch: expected {expected_dim}, got {len(vec)}")
        if not all(isinstance(v, (int, float)) and math.isfinite(float(v)) for v in vec):
            raise RuntimeError(f"Row {idx} contains non-finite embedding value")
        norm = l2_norm(vec)
        if not math.isfinite(norm) or norm <= 1e-6:
            raise RuntimeError(f"Row {idx} has degenerate L2 norm: {norm}")
        vectors.append([float(v) for v in vec])
    return elapsed_ms, vectors


def run_phase(
    phase_name: str,
    base_url: str,
    model: str,
    texts: Sequence[str],
    *,
    num_requests: int,
    concurrency: int,
    expected_dim: int | None,
    timeout_s: float,
) -> tuple[dict[str, Any], list[list[float]]]:
    latencies: list[float] = []
    norms: list[float] = []
    first_batch: list[list[float]] | None = None
    last_batch: list[list[float]] | None = None
    dims: set[int] = set()

    started_at = utc_now()
    t_wall0 = time.perf_counter()
    with flagprof_phase(phase_name, requests=num_requests, concurrency=concurrency, batch_size=len(texts)):
        if concurrency <= 1:
            for _ in range(num_requests):
                ms, vecs = post_embeddings(
                    base_url, model, texts, expected_dim=expected_dim, timeout_s=timeout_s
                )
                latencies.append(ms)
                for v in vecs:
                    dims.add(len(v))
                    norms.append(l2_norm(v))
                if first_batch is None:
                    first_batch = vecs
                last_batch = vecs
        else:
            def _one(_idx: int) -> tuple[float, list[list[float]]]:
                return post_embeddings(
                    base_url, model, texts, expected_dim=expected_dim, timeout_s=timeout_s
                )

            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                for ms, vecs in pool.map(_one, range(num_requests)):
                    latencies.append(ms)
                    for v in vecs:
                        dims.add(len(v))
                        norms.append(l2_norm(v))
                    if first_batch is None:
                        first_batch = vecs
                    last_batch = vecs

    wall_s = time.perf_counter() - t_wall0
    finished_at = utc_now()
    assert first_batch is not None and last_batch is not None
    if len(dims) != 1:
        raise RuntimeError(f"Inconsistent embedding dimensions across {phase_name}: {sorted(dims)}")
    cosines = [cosine_similarity(a, b) for a, b in zip(first_batch, last_batch)]
    min_cos = min(cosines)
    if min_cos < 0.9999:
        raise RuntimeError(
            f"Determinism check failed in {phase_name}: min cosine {min_cos:.6f} < 0.9999"
        )

    sorted_lat = sorted(latencies)
    total_texts = num_requests * len(texts)
    record = {
        "phase": phase_name,
        "started_at": started_at,
        "finished_at": finished_at,
        "requests": num_requests,
        "concurrency": concurrency,
        "batch_size": len(texts),
        "total_texts": total_texts,
        "wall_s": round(wall_s, 4),
        "throughput_req_s": round(num_requests / wall_s, 3) if wall_s > 0 else 0.0,
        "throughput_text_s": round(total_texts / wall_s, 3) if wall_s > 0 else 0.0,
        "embedding_dim": next(iter(dims)),
        "norm_min": round(min(norms), 6),
        "norm_max": round(max(norms), 6),
        "determinism_min_cosine": round(min_cos, 6),
        "latency_ms": {
            "min": round(sorted_lat[0], 3),
            "mean": round(statistics.fmean(sorted_lat), 3),
            "p50": round(percentile(sorted_lat, 50), 3),
            "p95": round(percentile(sorted_lat, 95), 3),
            "p99": round(percentile(sorted_lat, 99), 3),
            "max": round(sorted_lat[-1], 3),
        },
    }
    return record, first_batch


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Deterministic HTTP embedding benchmark against vLLM serve_standard.sh"
    )
    parser.add_argument("--base-url", required=True, help="OpenAI-compatible base URL, e.g. http://127.0.0.1:8100/v1")
    parser.add_argument("--model", required=True, help="served model name")
    parser.add_argument("--expected-dim", type=int, default=1024, help="expected embedding dimension (default: 1024)")
    parser.add_argument("--warmup", type=int, default=4, help="sequential warmup requests (default: 4)")
    parser.add_argument("--requests-c1", type=int, default=40, help="measured sequential requests (default: 40)")
    parser.add_argument("--requests-c4", type=int, default=120, help="measured concurrent (c=4) requests (default: 120)")
    parser.add_argument("--concurrency", type=int, default=4, help="concurrency for second measured phase (default: 4)")
    parser.add_argument("--timeout", type=float, default=120.0, help="per-request HTTP timeout in seconds")
    parser.add_argument("--out", type=Path, required=True, help="output JSON path")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    texts = list(DEFAULT_TEXTS)
    texts_sha = hashlib.sha256(
        json.dumps(texts, ensure_ascii=False).encode("utf-8")
    ).hexdigest()

    phases: dict[str, Any] = {}
    ref_vecs: list[list[float]] | None = None

    if args.warmup > 0:
        warmup_rec, ref_vecs = run_phase(
            "warmup", args.base_url, args.model, texts,
            num_requests=args.warmup, concurrency=1,
            expected_dim=args.expected_dim, timeout_s=args.timeout,
        )
        phases["warmup"] = warmup_rec

    c1_rec, c1_vecs = run_phase(
        "measure", args.base_url, args.model, texts,
        num_requests=args.requests_c1, concurrency=1,
        expected_dim=args.expected_dim, timeout_s=args.timeout,
    )
    phases["measure"] = c1_rec
    if ref_vecs is None:
        ref_vecs = c1_vecs

    c4_rec, c4_vecs = run_phase(
        f"measure_c{args.concurrency}", args.base_url, args.model, texts,
        num_requests=args.requests_c4, concurrency=args.concurrency,
        expected_dim=args.expected_dim, timeout_s=args.timeout,
    )
    phases[f"measure_c{args.concurrency}"] = c4_rec

    cross_cos = min(cosine_similarity(a, b) for a, b in zip(c1_vecs, c4_vecs))
    if cross_cos < 0.9999:
        raise RuntimeError(
            f"Cross-concurrency determinism check failed: min cosine {cross_cos:.6f} < 0.9999"
        )

    summary = {
        "schema": "flagperf.vllm-embed-bench/v1",
        "base_url": args.base_url,
        "model": args.model,
        "batch_size": len(texts),
        "texts_sha256": texts_sha,
        "expected_dim": args.expected_dim,
        "cross_phase_min_cosine": round(cross_cos, 6),
        "torch_imported_in_client": "torch" in sys.modules,
        "phases": phases,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
