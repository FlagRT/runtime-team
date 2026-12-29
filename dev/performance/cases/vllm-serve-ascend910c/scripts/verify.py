"""Verify P2 vLLM serve_standard.sh + on-demand flagperf-inference 0.3.1 + host DCMI telemetry."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def read(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_bytes())


def check_zero_drift_pip_diff(
    before_packages: list[dict[str, Any]],
    after_packages: list[dict[str, Any]],
    *,
    expected_name: str = "flagperf-inference",
    expected_version: str = "0.3.1",
) -> dict[str, Any]:
    before_map = {str(p["name"]).lower(): str(p["version"]) for p in before_packages}
    after_map = {str(p["name"]).lower(): str(p["version"]) for p in after_packages}
    require(
        expected_name.lower() not in before_map,
        f"Base image unexpectedly preinstalled {expected_name}=={before_map.get(expected_name.lower())}",
    )
    added = {k: v for k, v in after_map.items() if k not in before_map}
    removed = {k: v for k, v in before_map.items() if k not in after_map}
    changed = {
        k: {"before": before_map[k], "after": after_map[k]}
        for k in before_map
        if k in after_map and before_map[k] != after_map[k]
    }
    require(
        added == {expected_name.lower(): expected_version} and not removed and not changed,
        f"Non-zero package drift detected: added={added}, removed={removed}, changed={changed}",
    )
    return {"added": added, "removed": removed, "changed": changed, "base_package_count": len(before_map)}


def offline_html(folder: Path, filename: str, *, min_sections: int = 1) -> dict[str, int]:
    folder = Path(folder)
    path = folder / filename
    require(path.is_file(), f"missing {path}")
    text = path.read_text(encoding="utf-8")
    require('id="report-config"' in text and "</html>" in text, f"incomplete HTML {path}")
    match = re.search(r'<script id="report-config" type="application/json">(.*?)</script>', text, re.S)
    require(match is not None, f"missing report-config in {path}")
    config = json.loads(match.group(1))
    require(config["meta"]["schema"] == "flagprof-result-view/1", f"bad HTML schema in {path}")
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', text):
        require(
            src.startswith("data:")
            or (not src.startswith("/") and ".." not in src and (folder / src).is_file()),
            f"external/missing asset {src} in {path}",
        )
    sections: dict[str, list[Any]] = {}
    pattern = r'<script class="report-records" data-section="([^"]+)" type="application/json">(.*?)</script>'
    for section, body in re.findall(pattern, text, re.S):
        batch = json.loads(body)

        def unpack(item: Any) -> Any:
            if not isinstance(item, list):
                return item
            vals = [unpack(v) for v in item[1:]]
            return vals if item[0] is None else dict(zip(batch["keys"][item[0]], vals))

        sections.setdefault(section, []).extend(unpack(r) for r in batch["rows"])
    require(len(sections) >= min_sections, f"HTML sections too few in {path}: {list(sections)}")
    return {k: len(v) for k, v in sections.items()}


def verify(work_dir: Path, die: int, flagperf_py_path: Path, expected_version: str = "0.3.1") -> dict[str, Any]:
    work = Path(work_dir)
    shared = work / "shared"
    stage_file = work / "stage"

    def set_stage(name: str) -> None:
        stage_file.write_text(name, encoding="utf-8")

    fp_env = dict(os.environ, PYTHONPATH=str(flagperf_py_path))

    def cli(*args: str) -> bytes:
        return subprocess.check_output(
            [sys.executable, "-B", "-S", "-m", "flagprof", *args], env=fp_env
        )

    # T03: On-demand install zero-drift verification
    set_stage("T03")
    before_pkgs = json.loads((shared / "packages-before.json").read_bytes())
    after_pkgs = json.loads((shared / "packages-after.json").read_bytes())
    pip_diff = check_zero_drift_pip_diff(
        before_pkgs, after_pkgs,
        expected_name="flagperf-inference", expected_version=expected_version,
    )
    install_res = read(work / "install-result.json")
    verified_pkg = install_res["results"][0]["verified"]
    require(
        verified_pkg["distribution_version"] == expected_version
        and verified_pkg["module_version"] == expected_version
        and verified_pkg["torch_imported"] is False,
        f"flagperf-inference post-install verification failed: {verified_pkg}",
    )

    # T04: Host DCMI telemetry readiness
    set_stage("T04")
    host_check = read(work / "host-telemetry-check.json")
    require(
        host_check["ok"] is True
        and host_check["source"] == "dcmi"
        and len(host_check["metrics"]) >= 17,
        f"host DCMI telemetry check failed: {host_check}",
    )
    card_entities = [e["entity"] for e in host_check["entities"] if e["entity"].startswith("card:")]
    require(len(card_entities) == 1, f"expected 1 card power domain, got {card_entities}")
    card_entity = card_entities[0]

    # T05: serve_standard.sh ready + built-in smoke
    set_stage("T05")
    serve_log = (shared / "serve" / "serve_standard.log").read_text(encoding="utf-8", errors="replace")
    require("服务就绪" in serve_log and "维度=1024" in serve_log, "serve_standard.sh readiness or smoke evidence missing")

    # T06: HTTP embedding benchmark metrics & correctness + watch stopped cleanly
    set_stage("T06")
    bench = read(shared / "bench.json")
    require(bench["schema"] == "flagperf.vllm-embed-bench/v1", f"unexpected bench schema: {bench}")
    require(bench["cross_phase_min_cosine"] >= 0.9999, f"cross-phase cosine too low: {bench}")
    for phase_key in ("warmup", "measure", "measure_c4"):
        p = bench["phases"][phase_key]
        require(
            p["embedding_dim"] == 1024
            and p["throughput_req_s"] > 0
            and p["determinism_min_cosine"] >= 0.9999,
            f"phase {phase_key} invalid: {p}",
        )

    session = read(shared / "node" / "session.json")
    require(
        session["status"] == "stopped"
        and session["inventory"]["source"] == "dcmi"
        and not session.get("gaps"),
        f"watch session failed: status={session.get('status')} gaps={session.get('gaps')}",
    )

    # T07: Node & task reports + DCMI series + phase correlation
    set_stage("T07")
    store_root = shared / "store"
    store_runs = sorted(
        p.parent for p in store_root.rglob("manifest.json")
        if not any(part.startswith(".") for part in p.relative_to(store_root).parts)
    )
    require(len(store_runs) == 1, f"expected 1 store run, found {store_runs}")
    store_run = store_runs[0]
    require((store_run / "monitor-ref.json").is_file(), f"missing monitor-ref.json in {store_run}")

    node_report_dir = shared / "node-report"
    task_report_dir = shared / "task-report"
    cli("report", str(shared / "node"), "--out", str(node_report_dir))
    cli("report", str(store_run), "--out", str(task_report_dir))

    node = read(node_report_dir / "result.json")
    require(
        node["status"] == "stopped" and node["raw_counter_events"] > 0 and not node["gaps"],
        f"node report incomplete: {node}",
    )
    chip_entity = f"chip:{die}"
    series_by_key = {
        (s["entity"], s["metric"]): dict(
            valid=s["valid"], missing=s["missing"], minimum=s["minimum"], maximum=s["maximum"], unit=s["unit"]
        )
        for s in node["series"]
    }
    chip_metrics = {m: v for (e, m), v in series_by_key.items() if e == chip_entity}
    card_metrics = {m: v for (e, m), v in series_by_key.items() if e == card_entity}

    for req_m in ("memory.used", "memory.total", "temperature.chip", "ascend.aicore.activity",
                  "ascend.npu.activity", "clock.compute", "ascend.health", "ascend.error.count"):
        require(req_m in chip_metrics and chip_metrics[req_m]["valid"] > 0, f"missing chip metric {req_m}")

    mem_used = chip_metrics["memory.used"]
    require(
        mem_used["maximum"] - mem_used["minimum"] >= 2 * 1024 * 1024 * 1024,
        f"HBM did not reflect real vLLM gmu=0.4 load: {mem_used}",
    )
    require(
        chip_metrics["ascend.aicore.activity"]["maximum"] > 0
        and chip_metrics["ascend.health"]["maximum"] == 0
        and chip_metrics["ascend.error.count"]["maximum"] == 0,
        f"chip activity/health check failed: {chip_metrics}",
    )
    require(
        "power.draw" in card_metrics
        and card_metrics["power.draw"]["valid"] > 0
        and card_metrics["power.draw"]["maximum"] > 0,
        f"board power.draw missing: {card_metrics}",
    )

    task_result = read(task_report_dir / "result.json")
    results = task_result.get("results") or {}
    res_panel = results.get("resource") or {}
    layer_panel = results.get("perf.layer") or {}
    timeline_panel = results.get("perf.timeline") or {}
    require(res_panel.get("status") == "ok", f"task resource panel not ok: {res_panel.get('status')}")
    require(layer_panel.get("status") == "ok", f"task perf.layer panel not ok: {layer_panel.get('status')}")
    require(
        timeline_panel.get("status") == "ok"
        and (timeline_panel.get("coverage") or {}).get("monitor_status") == "complete",
        f"task perf.timeline panel not ok: {timeline_panel.get('status')}",
    )
    emitted_phases = {row.get("name") for row in (layer_panel.get("data") or []) if isinstance(row, dict)}
    require(
        {"warmup", "measure", "measure_c4"}.issubset(emitted_phases),
        f"missing expected benchmark phase spans in perf.layer: {sorted(emitted_phases)}",
    )
    res_cov = res_panel.get("coverage") or {}
    mapped_devs = (res_cov.get("reference") or {}).get("devices") or []
    require(
        any(
            d.get("status") == "available"
            and d.get("phyid") == int(die)
            and d.get("logical_device") == "npu:0"
            for d in mapped_devs
        ),
        f"task device mapping mismatch: {mapped_devs}",
    )
    res_rows = res_panel.get("data") or []
    require(len(res_rows) > 0, "empty task resource panel rows")

    # T08: Delivery archive & offline HTML verification
    set_stage("T08")
    archive_dir = shared / "archive-vllm"
    cli("delivery", "publish", str(store_run), "--out", str(archive_dir))
    arch_ver = json.loads(cli("delivery", "verify", str(archive_dir)))
    require(
        arch_ver.get("status") == "verified" and arch_ver.get("files", 0) > 0,
        f"delivery verify failed: {arch_ver}",
    )
    node_html_sections = offline_html(node_report_dir, "index.html", min_sections=1)
    task_html_sections = offline_html(task_report_dir, "report.html", min_sections=1)

    return {
        "pip_diff": pip_diff,
        "flagprof_version": verified_pkg["distribution_version"],
        "host_dcmi_metrics": len(host_check["metrics"]),
        "card_entity": card_entity,
        "chip_entity": chip_entity,
        "node_raw_counter_events": node["raw_counter_events"],
        "hbm_min_mib": round(mem_used["minimum"] / (1024 * 1024), 1),
        "hbm_max_mib": round(mem_used["maximum"] / (1024 * 1024), 1),
        "aicore_max_pct": chip_metrics["ascend.aicore.activity"]["maximum"],
        "npu_activity_max_pct": chip_metrics["ascend.npu.activity"]["maximum"],
        "temperature_chip_min_c": chip_metrics["temperature.chip"]["minimum"],
        "temperature_chip_max_c": chip_metrics["temperature.chip"]["maximum"],
        "clock_compute_min_mhz": round(chip_metrics["clock.compute"]["minimum"] / 1e6, 1),
        "clock_compute_max_mhz": round(chip_metrics["clock.compute"]["maximum"] / 1e6, 1),
        "card_power_min_w": round(float(card_metrics["power.draw"]["minimum"]), 2),
        "card_power_max_w": round(float(card_metrics["power.draw"]["maximum"]), 2),
        "bench": {
            "batch_size": bench["batch_size"],
            "cross_phase_min_cosine": bench["cross_phase_min_cosine"],
            "warmup": bench["phases"]["warmup"],
            "measure_c1": bench["phases"]["measure"],
            "measure_c4": bench["phases"]["measure_c4"],
        },
        "task": {
            "run_id": store_run.name,
            "panels": {k: v.get("status") for k, v in results.items()},
            "emitted_phases": sorted(p for p in emitted_phases if p),
            "resource_row_count": len(res_rows),
            "energy_phases": [
                {
                    "name": e.get("name"),
                    "entity": e.get("entity"),
                    "joules": round(float(e["joules"]), 3),
                    "coverage": e.get("coverage"),
                }
                for e in (res_cov.get("energy") or [])
                if isinstance(e, dict) and e.get("joules") is not None
            ],
            "device_mapping": [
                {
                    "logical_device": d.get("logical_device"),
                    "entity": d.get("entity"),
                    "phyid": d.get("phyid"),
                    "status": d.get("status"),
                }
                for d in mapped_devs
            ],
        },
        "archive": arch_ver,
        "node_html_sections": node_html_sections,
        "task_html_sections": task_html_sections,
    }
