"""Write the CASE-TEMPLATE summary for both a gated run and a live run."""
import json
from pathlib import Path
import sys


def read_snapshot(out, phase):
    path = out / (phase + ".inventory.json")
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return {
        "utc": data["utc"],
        "running_containers": len(data["docker"]),
        "zero_memory_cards": [int(i) for i, card in data["cards"].items() if card["memory_mib"] == 0],
        "no_process_zero_util_cards": [
            int(i) for i, card in data["cards"].items()
            if not card["pids"] and card["util_percent"] == 0
        ],
        "unmapped_cards": [int(i) for i, card in data["cards"].items() if not card["containers"]],
        "explicit_all_cards": [item["name"] for item in data["docker"]
                               if item["mapping_basis"] == "explicit host paths"
                               and len(item["mapped_cards"]) == 16],
        "card_state": data["cards"].get(CARD),
    }


(out, result, stage, detail, requested, CARD, ref, image, digest, fm, model, probe,
 service) = sys.argv[1:]
out = Path(out)
checks = dict.fromkeys(["card_selection", "environment", "device_probe", "service_start",
                        "inference", "connector", "cleanup"], "NOT_RUN")
for line in (out / "checks.tsv").read_text().splitlines():
    key, value = line.split("\t")
    checks[key] = value
if result != "PASS" and stage in checks and checks[stage] == "NOT_RUN":
    checks[stage] = result
metadata = {
    "schema": "flagrt.case-summary/v1",
    "case": "e2e-vllm-kv-offload-ppu",
    "result": result,
    "overall": result,
    "stage": stage,
    "detail": detail,
    "checks": checks,
    "counts": {value: list(checks.values()).count(value)
               for value in ("PASS", "FAIL", "ERROR", "NOT_RUN")},
    "host": "PTG_0",
    "runtime_team_commit": (out / "runtime-team-head.txt").read_text().strip(),
    "flagmemory_commit": fm,
    "image": {"ref": ref, "id": image, "digest": digest, "verified_in_run": (out / "image.txt").exists()
              and checks["environment"] == "PASS"},
    "model": model,
    "requested_card": requested,
    "selected_card": int(CARD) if CARD else None,
    "containers": {"probe": probe or None, "service": service or None,
                   "remaining": (out / "remaining-containers.txt").read_text().splitlines()
                   if (out / "remaining-containers.txt").exists() else None},
    "before": read_snapshot(out, "before"),
    "after": read_snapshot(out, "after"),
    "log_dir": str(out),
}
(out / "summary.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
