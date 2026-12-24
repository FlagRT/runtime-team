#!/usr/bin/env python3
"""Convert JUnit, import assertions and generated v4 baselines into case evidence."""

from datetime import datetime
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import yaml


def main(case, expect_total, env_dir, log_dir, out_path, tests_commit, pytest_rc):
    env_dir, log_dir, out_path = map(Path, (env_dir, log_dir, out_path))
    env = yaml.safe_load((env_dir / "env.baseline.yaml").read_text())
    image = yaml.safe_load((env_dir / env["image"]["baseline"]).read_text())
    imports = log_dir / "imports.json"
    provenance = json.loads(imports.read_text()) if imports.exists() else {}
    location_pass = all(
        provenance.get(stage, {}).get("pass", False) for stage in ("before_collection", "before_tests")
    )

    tests = {}
    counts = dict(total=0, passed=0, failed=0, errors=0, skipped=0)
    junit = log_dir / "junit.xml"
    if junit.exists():
        for test in ET.parse(junit).getroot().iter("testcase"):
            name = f"{test.get('classname')}::{test.get('name')}"
            status = "pass"
            if test.find("failure") is not None:
                status = "fail"
                counts["failed"] += 1
            elif test.find("error") is not None:
                status = "error"
                counts["errors"] += 1
            elif test.find("skipped") is not None:
                status = "skip"
                counts["skipped"] += 1
            else:
                counts["passed"] += 1
            counts["total"] += 1
            tests[name] = status

    passed = pytest_rc == "0" and location_pass and counts["total"] == counts["passed"] == int(expect_total)
    summary = {
        "schema": "flagrt.case-summary/v1",
        "case": case,
        "executed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "result": "PASS" if passed else "FAIL",
        "criteria": {"expect_total": int(expect_total)},
        "counts": counts,
        "tests": tests,
        "pytest_exit_code": int(pytest_rc),
        "image": env["image"],
        "image_packages": {pkg["name"]: pkg["version"] for pkg in image["baked_packages"]},
        "env": {
            "dir": str(env_dir),
            "mounted_repos": {name: repo["commit"] for name, repo in env["mounted_repos"].items()},
            "env_packages": env.get("env_packages") or [],
        },
        "test_files": {"repository": "FlagRT/FlagMemory", "commit": tests_commit},
        "import_location_pass": location_pass,
        "import_provenance": provenance,
    }
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"summary -> {out_path} result={summary['result']} "
          f"counts={counts['passed']}/{counts['total']} passed "
          f"failed={counts['failed']} errors={counts['errors']} skipped={counts['skipped']}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
