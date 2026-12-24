#!/usr/bin/env python3
"""回放历史验收 `summary.tsv`：用「加固后的判定」重判，并与「旧式只看 rc」对照。

背景（2026-12-18，回应总组 12-17 问询 §二.4）：
  PPU 单入口 `run_acceptance_ppu.sh` 曾有两个判据漏洞（12-16 发现并修）：
    ① s09 verdict grep 漏 `SERVE_STANDARD_FAIL` ⇒ 真失败被记 `(no-verdict)`；
    ② `overall` 只看 rc（委派脚本 `run_t3` 恒 exit 0）⇒ 真失败误报 PASS。
  为确认「之前的全绿读数是否也掩盖过真失败」，本脚本对仓内**全部**归档
  `summary.tsv` 按加固后的判定重判，并额外扫描每行对应的步骤日志里
  是否有与 summary 不一致的 FAIL 词。

加固后的判定（与 `PPU/probes/run_acceptance_ppu.sh` 的 `sel_fail` 同规则）：
  一行算失败 ⇔ rc 非 0，**或**
                 verdict 含 `FAIL` / `PARTIAL` / `no-verdict` / `not-ready`，**或**
                 verdict 既不含 `PASS` 也不含 `通过`（缺判定），**或**
                 该步日志里出现明确的 `*_FAIL` 结论词。

用法：
  python3 prototype/scripts/replay_acceptance_history.py            # 人读输出
  python3 prototype/scripts/replay_acceptance_history.py --json OUT # 另存 JSON
"""
import argparse
import glob
import json
import os
import re
import sys

# 明确失败结论词（只扫这些，避免把 negative case 的 "expected FAIL" 误判）
FAIL_TOKEN_RE = re.compile(
    r"\b("
    r"SERVE_STANDARD_FAIL|SERVE_LEG_FAIL|TRAIN_LEG_FAIL|INFER_LEG_FAIL|"
    r"CONFORMANCE_FAIL|CONTRACT_INVARIANTS_FAIL|GRAPH_CAPTURE_FAIL|"
    r"STREAM_QUOTA_FAIL|STREAM_SEMANTICS_FAIL|STREAM_SEMANTICS_PARTIAL|"
    r"DUTY_RESPONSE_FAIL|ERROR_RECOVERY_LOOP_FAIL|"
    r"MLU_CAPABILITY_MATRIX_FAIL|LEGPARITY_FAIL"
    r")\b"
)
VERDICT_BAD_RE = re.compile(r"FAIL|PARTIAL|no-verdict|not-ready")


def parse_summary(path):
    rows = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            cols = line.split("\t")
            if cols[0] == "step":
                continue
            if len(cols) < 3:
                cols = cols + [""] * (3 - len(cols))
            rows.append({"step": cols[0], "rc": cols[1], "verdict": cols[2]})
    return rows


def find_step_logs(run_dir, step):
    out = []
    pat = re.compile(r"^" + re.escape(step) + r"([/_.-]|$)")
    for root, _dirs, files in os.walk(run_dir):
        for name in files:
            if not name.endswith(".log"):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, run_dir)
            if pat.match(rel):
                out.append(full)
    return sorted(out)


def int_rc(rc_text):
    m = re.match(r"(\d+)", rc_text or "")
    return int(m.group(1)) if m else 0


def evaluate(root):
    summaries = []
    for sp in sorted(glob.glob(os.path.join(root, "**", "summary.tsv"), recursive=True)):
        rel = os.path.relpath(sp, root)
        run_dir = os.path.dirname(sp) or "."
        rows = parse_summary(sp)
        flags = []
        for row in rows:
            step, rc_text, verdict = row["step"], row["rc"], row["verdict"]
            issues = []
            code = int_rc(rc_text)
            if code != 0:
                issues.append("rc=%d" % code)
            if VERDICT_BAD_RE.search(verdict):
                issues.append("verdict_bad")
            if ("PASS" not in verdict) and ("通过" not in verdict):
                issues.append("verdict_no_pass")
            log_hits = []
            for lg in find_step_logs(run_dir, step):
                try:
                    text = open(lg, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                for m in FAIL_TOKEN_RE.finditer(text):
                    log_hits.append(
                        {"log": os.path.relpath(lg, run_dir), "token": m.group(1)}
                    )
            if log_hits:
                # 同名 token 去重（保留首次出现）
                seen = set()
                dedup = []
                for h in log_hits:
                    key = (h["log"], h["token"])
                    if key not in seen:
                        seen.add(key)
                        dedup.append(h)
                log_hits = dedup
                issues.append("log_has_fail_token")
            if issues:
                flags.append(
                    {
                        "step": step,
                        "rc": rc_text,
                        "verdict": verdict,
                        "issues": issues,
                        "log_hits": log_hits,
                    }
                )
        n = len(rows)
        old_pass = all(int_rc(r["rc"]) == 0 for r in rows) if rows else True
        strict_pass = (len(flags) == 0) if rows else True
        summaries.append(
            {
                "summary": rel,
                "rows": n,
                "old_rc_only_overall": old_pass,
                "strict_overall": strict_pass,
                "flags": flags,
            }
        )
    return summaries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--root",
        default=None,
        help="device-context 目录（默认：本脚本所在 prototype 的上一级）",
    )
    ap.add_argument("--json", default=None, help="可选：另存 JSON")
    args = ap.parse_args()
    if args.root:
        root = os.path.abspath(args.root)
    else:
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if not os.path.isdir(root):
        print("not a dir: %s" % root, file=sys.stderr)
        return 2
    res = evaluate(root)
    print("root: %s" % root)
    print("summaries: %d" % len(res))
    print("")
    for s in res:
        print(
            "=== %s  rows=%d  old(rc-only)=%s  strict=%s"
            % (
                s["summary"],
                s["rows"],
                "PASS" if s["old_rc_only_overall"] else "FAIL",
                "PASS" if s["strict_overall"] else "FAIL",
            )
        )
        if not s["flags"]:
            print("    all clean")
        for f in s["flags"]:
            print(
                "    FLAG step=%s rc=%s verdict=%r issues=%s log_hits=%s"
                % (f["step"], f["rc"], f["verdict"], ",".join(f["issues"]), f["log_hits"])
            )
    total = len(res)
    old_pass = sum(1 for s in res if s["old_rc_only_overall"])
    strict_pass = sum(1 for s in res if s["strict_overall"])
    print("")
    print("TOTAL: %d summaries | old(rc-only) PASS %d / %d | strict PASS %d / %d"
          % (total, old_pass, total, strict_pass, total))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(
                {"root": os.path.relpath(root), "summaries": res},
                fh,
                ensure_ascii=False,
                indent=2,
            )
        print("json -> %s" % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
