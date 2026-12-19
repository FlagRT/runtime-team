#!/usr/bin/env python3
"""宿主属主与权限快照及前后对照。

用法（任意目录执行）：
  python3 ownership_snapshot.py snapshot <输出文件>
  python3 ownership_snapshot.py compare <快照-前> <快照-后> <对照报告.md>

【快照对象】两个昇腾推理样例（本样例与 connector-ascend）真卡复跑时可能受影响的宿主路径：
  tree   协作仓工作树（本脚本所在仓根）
  git    本工作树的 git 元数据目录、主检出的 git 公共目录
  comp   显存组件仓目录（主检出下的 FlagMemory）
  mount  运行环境挂载的宿主路径：宿主模型目录（~/models 软链指向的实体目录）、宿主驱动目录
  log    两个样例的宿主日志落点（/tmp/connector-ascend-*、/tmp/e2e-vllm-kv-offload-ascend-*）
每个条目记录类型、属主 uid、属组 gid、权限位（八进制）、普通登录账号能否读、相对路径，按路径排序。
不跟随路径内部的软链；根路径自身取软链指向的实体目录。

【对照判据】以下三条全部成立为 PASS。
  1. 任何路径上不新增 root 属主（uid 0）的文件或目录；
  2. git 元数据（标签以 git: 开头）任何条目的属主、属组、权限位不被改写，也没有条目被删除；
  3. 普通登录账号的可读性不倒退（能读变成不能读）。
判据之外的删除与新增、变更条目不计入判定，但在报告里照实列出。
"""
import glob
import os
import socket
import stat
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
CASE = os.path.dirname(os.path.dirname(HERE))
ROOT = os.path.abspath(os.path.join(CASE, "../../../.."))
MAGIC = "# ownership-snapshot v1"
READABLE = {True: "1", False: "0", None: "-"}


def git_out(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args], text=True).strip()


def snapshot_roots():
    """[(标签, 宿主绝对路径)]。标签前缀决定对照口径，见模块说明。"""
    roots = [("tree:协作仓工作树", ROOT)]
    gitdir = os.path.realpath(git_out("rev-parse", "--absolute-git-dir"))
    common = git_out("rev-parse", "--git-common-dir")
    common = os.path.realpath(common if os.path.isabs(common) else os.path.join(ROOT, common))
    roots.append(("git:本工作树元数据", gitdir))
    roots.append(("git:主检出公共目录", common))
    roots.append(("comp:显存组件仓", os.path.join(os.path.dirname(common), "FlagMemory")))
    roots.append(("mount:宿主模型目录", os.path.realpath(os.path.expanduser("~/models"))))
    roots.append(("mount:宿主驱动目录", "/usr/local/Ascend/driver"))
    for pattern in ("/tmp/connector-ascend-*", "/tmp/e2e-vllm-kv-offload-ascend-*"):
        for path in sorted(glob.glob(pattern)):
            roots.append(("log:" + os.path.basename(path), os.path.realpath(path)))
    return roots


def walk(root):
    rows, errors = [], []

    def visit(rel, full):
        try:
            st = os.lstat(full)
        except OSError as exc:
            errors.append(f"{rel}: lstat 失败 {exc}")
            return
        mode = st.st_mode
        if stat.S_ISDIR(mode):
            kind, readable = "d", os.access(full, os.R_OK | os.X_OK)
        elif stat.S_ISLNK(mode):
            kind, readable = "l", None
        else:
            kind, readable = ("f" if stat.S_ISREG(mode) else "o"), os.access(full, os.R_OK)
        rows.append((rel, kind, st.st_uid, st.st_gid, f"{stat.S_IMODE(mode):04o}", readable))
        if kind != "d" or not readable:
            return
        try:
            names = sorted(os.listdir(full))
        except OSError as exc:
            errors.append(f"{rel}: 列目录失败 {exc}")
            return
        for name in names:
            visit(name if rel == "." else rel + "/" + name, os.path.join(full, name))

    visit(".", root)
    return sorted(rows), errors


def cmd_snapshot(out_path):
    lines = [MAGIC,
             f"# time: {time.strftime('%Y-%m-%dT%H:%M:%S%z')}",
             f"# host: {socket.gethostname()}",
             f"# user: uid={os.getuid()} gid={os.getgid()}"]
    for label, path in snapshot_roots():
        if not os.path.exists(path):
            lines.append(f"## root\t{label}\t{path}\tMISSING")
            print(f"[INFO] {label}: {path} 不存在")
            continue
        rows, errors = walk(path)
        lines.append(f"## root\t{label}\t{path}")
        lines += [f"{k}\t{u}\t{g}\t{m}\t{READABLE[r]}\t{rel}" for rel, k, u, g, m, r in rows]
        lines += [f"## error\t{e}" for e in errors]
        print(f"[INFO] {label}: {path} 条目 {len(rows)}，root 属主 {sum(u == 0 for _, _, u, _, _, _ in rows)}，"
              f"登录账号不可读 {sum(r is False for *_, r in rows)}，读取错误 {len(errors)}")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"snapshot -> {out_path}")
    return 0


def load(path):
    meta, entries, errors, header, cur = {}, {}, [], [], None
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if line.startswith("## root\t"):
                _, label, rest = line.split("\t", 2)
                meta[label] = rest
                cur = entries.setdefault(label, {})
            elif line.startswith("## error\t"):
                errors.append(line.split("\t", 1)[1])
            elif not line:
                continue
            elif line.startswith("#"):
                header.append(line)
            else:
                kind, uid, gid, mode, readable, rel = line.split("\t", 5)
                cur[rel] = (kind, int(uid), int(gid), mode, readable)
    return meta, entries, errors, header


def show(entry):
    kind, uid, gid, mode, readable = entry
    return f"{kind} uid={uid} gid={gid} mode={mode} 可读={readable}"


def listing(title, items, entries):
    if not items:
        return []
    return [f"### {title}（{len(items)} 条）"] + [f"- `{p}`：{show(entries[p])}" for p in items]


def cmd_compare(before_path, after_path, report_path):
    b_meta, before, b_err, b_head = load(before_path)
    a_meta, after, a_err, a_head = load(after_path)
    labels = list(dict.fromkeys(list(before) + list(after)))
    table, detail, overall = [], [], True
    for label in labels:
        b, a = before.get(label, {}), after.get(label, {})
        added = sorted(p for p in a if p not in b)
        removed = sorted(p for p in b if p not in a)
        changed = sorted(p for p in a if p in b and a[p] != b[p])
        rewritten = [p for p in changed if a[p][:4] != b[p][:4]]
        root_added = [p for p in added if a[p][1] == 0]
        root_removed = [p for p in removed if b[p][1] == 0]
        regress = [p for p in changed if b[p][4] == "1" and a[p][4] == "0"] + [
            p for p in added if a[p][4] == "0"]
        problems = []
        if root_added:
            problems.append("新增 root 属主条目")
        if label.startswith("git:") and (rewritten or removed):
            problems.append("git 元数据被改写或删除")
        if label.startswith("mount:") and (rewritten or root_removed):
            problems.append("挂载路径属主或权限被改写")
        if regress:
            problems.append("登录账号可读性倒退")
        if b_meta.get(label, "").endswith("MISSING") or a_meta.get(label, "").endswith("MISSING"):
            problems.append("快照缺失")
        ok = not problems
        overall &= ok
        path = a_meta.get(label) or b_meta.get(label)
        path = path[:-len("\tMISSING")] if path.endswith("\tMISSING") else path
        state = "仅后" if label not in before else ("仅前" if label not in after else "")
        count = lambda d, pred: sum(pred(e) for e in d.values())
        table.append(
            f"| {label} | `{path}`{('（' + state + '）') if state else ''} | "
            f"{len(b)} → {len(a)} | {count(b, lambda e: e[1] == 0)} → {count(a, lambda e: e[1] == 0)} | "
            f"{count(b, lambda e: e[4] == '0')} → {count(a, lambda e: e[4] == '0')} | "
            f"{len(added)} | {len(removed)} | {len(changed)} | "
            f"{'PASS' if ok else 'FAIL：' + '；'.join(problems)} |")
        if label not in before:
            detail += [f"## {label}（仅后快照有：`{path}`）",
                       "整个路径在前快照时不存在，全部条目按「新增」核对属主。"]
            detail += listing("新增条目中的 root 属主（判据 1）", root_added, a)
            detail += listing("新增条目（非 root）", [p for p in added if a[p][1] != 0], a)
            continue
        detail.append(f"## {label}（`{path}`）")
        if not (added or removed or changed):
            detail.append("前后逐项一致。")
        detail += listing("新增 root 属主条目（判据 1，必须为空）", root_added, a)
        detail += listing("属主、属组或权限位被改写的条目（git 与挂载路径必须为空）", rewritten, a)
        detail += listing("被删除的条目" + ("（git 元数据必须为空）" if label.startswith("git:") else ""),
                          removed, b)
        detail += listing("登录账号可读性倒退的条目（判据 3，必须为空）", regress, a)
        detail += listing("新增条目（非 root）", [p for p in added if a[p][1] != 0], a)
        detail += listing("其余变更（可读性标记变化，不计入判据）",
                          [p for p in changed if p not in rewritten and p not in regress], a)
        if root_removed:
            detail += ["**前快照里的 root 属主条目在后快照中消失（可能是在清理证据，请核对）：**"]
            detail += [f"- `{p}`：{show(b[p])}" for p in root_removed]
    for errs, name in ((b_err, "前"), (a_err, "后")):
        if errs:
            overall = False
            detail += [f"## {name}快照的读取错误（判 FAIL）"] + [f"- {e}" for e in errs]
    result = "PASS" if overall else "FAIL"
    report = ["# 宿主属主与权限对照（跑前 / 跑后）", "",
              "| 快照 | 文件 | 采集时间 |", "|---|---|---|",
              f"| 跑前 | `{os.path.abspath(before_path)}` | {b_head[1][len('# time: '):]} |",
              f"| 跑后 | `{os.path.abspath(after_path)}` | {a_head[1][len('# time: '):]} |",
              "", f"执行机 `{a_head[2][len('# host: '):]}`，账号 `{a_head[3][len('# user: '):]}`。"
              "条目格式与判据见 `ownership_snapshot.py` 模块说明。", "",
              "## 结论", "", f"RESULT: {result}", "",
              "| 路径 | 宿主路径 | 条目 前→后 | root 属主 前→后 | 登录账号不可读 前→后 | 新增 | 删除 | 变更 | 判定 |",
              "|---|---|---:|---:|---:|---:|---:|---:|---|"] + table + [""] + detail
    with open(report_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(report).rstrip("\n") + "\n")
    print(f"report -> {report_path}")
    print(f"RESULT\t{result}")
    return 0 if overall else 1


def main(argv):
    if len(argv) == 3 and argv[1] == "snapshot":
        return cmd_snapshot(argv[2])
    if len(argv) == 5 and argv[1] == "compare":
        return cmd_compare(argv[2], argv[3], argv[4])
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
