#!/usr/bin/env python3
"""connector-ascend：执行日志目录 → evidence/summary.json 与 evidence/imports.json。

用法：make_summary.py <LOG_DIR> <env-dir> <die> <summary.json>
stdout 末行 `RESULT<TAB>PASS|FAIL`；退出码 0 = 结果为 PASS，1 = 其余。

只做合成，不执行测试。数据来源：
  LOG_DIR/probe.log                   探针末行 SUMMARY_JSON::<判据逐项真值>
  LOG_DIR/imports.json                两阶段固化形态取证（容器内生成后拷出）
  LOG_DIR/device-probe-die-<die>.log  门禁第 2 条的单 die 开卡实测输出
  <env-dir>/env.baseline.yaml 及其指向的镜像基线   镜像 ref / id、固化包版本
结果 PASS 需同时成立：五个判据全为 true，且两个阶段的固化形态取证均通过。
没执行到的判据记为 null，不是 false。summary.json 写出时把 imports.json 原样放到同一目录。
"""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sys

import yaml

CRITERIA = ("D2H_byte_exact", "H2D_byte_exact", "old_new_block_coexist",
            "destroy_inflight_drain", "destroy_idempotent")
STAGES = ("before_collection", "before_tests")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../../.."))


def probe_summary(log_dir):
    lines = (log_dir / "probe.log").read_text(encoding="utf-8", errors="replace").splitlines()
    for line in reversed(lines):
        if line.startswith("SUMMARY_JSON::"):
            try:
                return json.loads(line[len("SUMMARY_JSON::"):])
            except json.JSONDecodeError:
                return None
    return None


def open_probe(log_dir, die):
    path = log_dir / f"device-probe-die-{die}.log"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    count = re.search(r"^device_count=(\d+)$", text, re.M)
    return {
        "log": path.name,
        "open_ok": re.search(rf"^open /dev/davinci{die}: OK \(O_RDWR\)$", text, re.M) is not None,
        "device_count": int(count.group(1)) if count else None,
    }


def main(log_dir, env_dir, die, out_path):
    log_dir, env_dir, out_path = map(Path, (log_dir, env_dir, out_path))
    env = yaml.safe_load((env_dir / "env.baseline.yaml").read_text(encoding="utf-8"))
    image = yaml.safe_load((env_dir / env["image"]["baseline"]).read_text(encoding="utf-8"))
    probe = probe_summary(log_dir)
    imports_path = log_dir / "imports.json"
    provenance = json.loads(imports_path.read_text(encoding="utf-8")) if imports_path.is_file() else {}
    location_pass = all(isinstance(provenance.get(stage), dict) and provenance[stage].get("pass", False)
                        for stage in STAGES)
    raw = (probe or {}).get("criteria") or {}
    criteria = {name: raw.get(name) for name in CRITERIA}
    passed = bool(probe) and all(v is True for v in criteria.values()) and location_pass
    summary = {
        "schema": "flagrt.case-summary/v1",
        "case": "connector-ascend",
        "executed_at": (probe or {}).get("executed_at"),
        "result": "PASS" if passed else "FAIL",
        "aborted_at_stage": (probe or {}).get("aborted_at_stage") if probe else "probe_summary_missing",
        "criteria": criteria,
        "image": env["image"],
        "image_packages": {pkg["name"]: pkg["version"] for pkg in image["baked_packages"]},
        "env": {"dir": os.path.relpath(env_dir, ROOT).replace(os.sep, "/")},
        "die": int(die),
        "die_open_probe": open_probe(log_dir, die),
        "import_location_pass": location_pass,
        "import_provenance": provenance,
        "logs": {"host": socket.gethostname(), "dir": str(log_dir)},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
        f.write("\n")
    if imports_path.is_file():
        shutil.copyfile(imports_path, out_path.parent / "imports.json")
    got = sum(v is True for v in criteria.values())
    print(f"summary -> {out_path} result={summary['result']} criteria={got}/{len(CRITERIA)} "
          f"import_location_pass={location_pass}")
    print(f"RESULT\t{summary['result']}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
