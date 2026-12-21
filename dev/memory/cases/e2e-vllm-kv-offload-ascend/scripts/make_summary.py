#!/usr/bin/env python3
"""e2e-vllm-kv-offload-ascend：执行日志目录 → evidence/summary.json + checkpoint-excerpt.txt。

用法：make_summary.py <LOG_DIR> <summary.json> <excerpt.txt>
stdout 末行 `RESULT<TAB>PASS|FAIL|ERROR`，run.sh 据此定退出码与判定行。

职责边界：run.sh 把各阶段的原始事实记在 LOG_DIR/facts.tsv（KEY<TAB>VALUE）。本脚本不执行任何
测试，只做三件事：①从日志里摘出 RUNBOOK §4 检查点 1/2 的原文、工厂加载旁证、请求结果；
②读入同一次运行的固化形态取证（container/imports.json，容器内 connector import 探针进程写出）；
③合成判定。没执行到的阶段对应判据为 null（不是 false）。

判定：
  ERROR —— run.sh 在环境阶段就中止（facts 里有 result=ERROR），或判据里没有 false 但也没凑齐全 true；
  FAIL  —— 任一判据为 false，或固化形态取证不通过（import_location_pass 为 false）；
  PASS  —— 判据全部为 true，且固化形态取证通过。
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime

# 检查点 1（RUNBOOK §4）：文档只写到「…allocating M CPU blocks」，后半段取自
# flagmemory/tiering/offload/npu/npu_worker.py 里 logger.info 的格式串。
CP1_RE = re.compile(
    r"NpuSimpleCPUOffloadWorker: (\d+) unique GPU KV tensors, "
    r"allocating (\d+) CPU blocks \(([\d.]+) GB\), per-layer page ([\d.]+) MiB")
# 检查点 2：host memory mode: pinned|pageable
CP2_RE = re.compile(r"NpuSimpleCPUOffloadWorker: host memory mode: ([a-z]+(?:, ?[a-z]+)*)")
POOL_RE = re.compile(r"Available KV cache memory|GPU KV cache size|Maximum concurrency")
ROLE_RE = re.compile(r"SimpleCPUOffloadConnector: role=\w+, per_rank=[\d.]+ GB, world_size=\d+, mode=\w+")
FACTORY_LINE = "Creating v1 connector with name: NpuSimpleCPUOffloadConnector"
PREFIX_DISABLED = "prefix caching disabled, disabling CPU offload"
# 检查点 4 里 finish_reason 的合法取值：请求正常走完的两种（到停止条件 / 到长度上限）。与 PTG_1 已通过的
# e2e-vllm-kv-offload-ppu-ptg1（scripts/request.py）同一集合。
LEGAL_FINISH_REASONS = ("stop", "length")
# 固化形态取证的两个阶段（与训练腿样例的加载证据 imports.json 同名）
PROVENANCE_STAGES = ("before_collection", "before_tests")


def server_kv_args(line):
    """vLLM 启动日志 non-default args 行里 `KVTransferConfig(...)` 的三个字段（与字段书写顺序无关）。

    返回 None 表示这一行不是 server_args 行。kv_role 取 `'kv_both'` 或 `<KVRole.X: 'kv_both'>` 两种写法里的引号内容。
    """
    i = line.find("KVTransferConfig(")
    if i < 0:
        return None
    seg = line[i:]
    m = re.search(r"\bkv_role=(?:'([^']*)'|<[^>]*'([^']*)'>)", seg)
    role = (m.group(1) or m.group(2)) if m else None
    conn = re.search(r"\bkv_connector='([^']*)'", seg)
    path = re.search(r"\bkv_connector_module_path='([^']*)'", seg)
    return {
        "kv_connector": conn.group(1) if conn else None,
        "kv_role": role,
        "kv_connector_module_path": path.group(1) if path else None,
    }


def read_facts(path):
    facts = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line:
                    key, _, value = line.partition("\t")
                    facts[key] = value  # 同名后写覆盖先写
    return facts


def read_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def flag(facts, key):
    value = facts.get(key)
    return None if value is None else value == "true"


def find(lines, pred):
    """[(行号, 行原文)]，行号从 1 起。"""
    return [(i, ln) for i, ln in enumerate(lines, 1) if pred(ln)]


def first(lines, pred):
    hits = find(lines, pred)
    return hits[0] if hits else None


def window(line, needle, before=200, after=600):
    """长行只截命中点前后一段，两端加省略号标记截断。"""
    i = line.find(needle)
    if i < 0:
        return None
    lo, hi = max(0, i - before), min(len(line), i + len(needle) + after)
    return ("…" if lo else "") + line[lo:hi] + ("…" if hi < len(line) else "")


def load_requests(path):
    for ln in reversed(read_lines(path)):
        if ln.startswith("REQUESTS_JSON::"):
            try:
                return json.loads(ln[len("REQUESTS_JSON::"):])
            except json.JSONDecodeError:
                return []
    return []


def load_provenance(log_dir):
    """同一次运行的固化形态取证（container/imports.json）。没有或读不出时返回空字典。"""
    path = os.path.join(log_dir, "container", "imports.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            stages = json.load(f)
    except (OSError, ValueError):
        return {}
    return stages if isinstance(stages, dict) else {}


def to_int(value):
    return int(value) if value is not None and value.isdigit() else None


def request_sane(rec):
    """检查点 4 的单条口径：HTTP 200、ok（输出非空）、无 error、finish_reason 合法、completion_tokens>0。

    不看回答内容：rec 里由 e2e_requests.sh 记下的 expect_contains / content_ok 只作观察项（见 request_content_sane）。
    """
    return (rec.get("http_code") == 200 and rec.get("ok") is True and not rec.get("error")
            and rec.get("finish_reason") in LEGAL_FINISH_REASONS
            and (rec.get("completion_tokens") or 0) > 0)


def sha256_of(path):
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def marker_stats(log_dir):
    """connector 自写的 /tmp/w2_marker_*.txt（FlagMemory 既有代码，非本样例添加）的旁证摘要。

    w2_marker_transfers.txt 由 NpuDmaCopyBackend.launch_copy 写，每个真正提交的 DMA 批次一行
    （`<时间> store|load n_blocks=N event=I`）——「D2H store 真的发生过」以此为准；diag 里的
    `meta store_ev=… n_store=…` 每 200 条才采 1 条，只作辅助。
    """
    reg = read_lines(os.path.join(log_dir, "w2_marker_register.txt"))
    swap = read_lines(os.path.join(log_dir, "w2_marker_swap.txt"))
    diag = read_lines(os.path.join(log_dir, "w2_marker_diag.txt"))
    transfers = read_lines(os.path.join(log_dir, "w2_marker_transfers.txt"))
    if not (reg or swap or diag or transfers):
        return None

    def text(lines, pred):
        hit = first(lines, pred)
        return hit[1] if hit else None

    def dma(kind):
        rows = [ln for ln in transfers if len(ln.split()) > 1 and ln.split()[1] == kind]
        blocks = [int(m) for ln in rows for m in re.findall(r"n_blocks=(\d+)", ln)]
        return {
            "batches": len(rows),
            "blocks_total": sum(blocks),
            "blocks_per_batch_max": max(blocks) if blocks else None,
            "first_line": rows[0] if rows else None,
        }

    store_hwm = [int(m) for ln in diag for m in re.findall(r"store_hwm=(-?\d+)", ln)]
    load_hwm = [int(m) for ln in diag for m in re.findall(r"load_hwm=(-?\d+)", ln)]
    gpu_hits = [int(m) for ln in diag for m in re.findall(r"gpu_hit=(\d+)", ln)]
    # worker_meta received completed_store={0: 1}：累计已完成的 store 块数（各 value 求和）
    completed_store_blocks = sum(
        int(v) for ln in diag if ln.startswith("worker_meta received completed_store=")
        for v in re.findall(r"\d+:\s*(\d+)", ln))
    return {
        "swap_marker": text(swap, lambda ln: ln.startswith("swap done")),
        "register_entered": text(reg, lambda ln: ln.startswith("register entered")),
        "register_dedup": text(reg, lambda ln: ln.startswith("dedup done")),
        "register_backend_init": text(reg, lambda ln: ln.startswith("backend init done")),
        "register_completed": any(ln.startswith("register COMPLETED") for ln in reg),
        "register_raised": first(reg, lambda ln: ln.startswith("register RAISED")) is not None,
        "diag_lines": len(diag),
        "diag_cpu_lookup_lines": sum(ln.startswith("cpu_lookup") for ln in diag),
        "diag_cpu_lookup_gpu_hit_max": max(gpu_hits) if gpu_hits else None,
        "diag_store_meta_lines": sum("meta store_ev=" in ln for ln in diag),
        "diag_load_meta_lines": sum("meta load_ev=" in ln for ln in diag),
        "diag_worker_meta_lines": sum(ln.startswith("worker_meta received") for ln in diag),
        "worker_meta_completed_store_blocks_total": completed_store_blocks,
        "store_hwm_max": max(store_hwm) if store_hwm else None,
        "load_hwm_max": max(load_hwm) if load_hwm else None,
        # 观察项，不计入判定（PTG_1 的 PPU 样例把同类的 D2H store 计数记为 dma_store_log）
        "dma_store": dma("store"),
        "dma_load": dma("load"),
    }


def main():
    log_dir, summary_path, excerpt_path = sys.argv[1:4]
    facts = read_facts(os.path.join(log_dir, "facts.tsv"))
    run_log = read_lines(os.path.join(log_dir, "run.log"))
    serve_log = read_lines(os.path.join(log_dir, "container", "vllm_serve.log"))
    std_log = read_lines(os.path.join(log_dir, "container", "serve_standard.log"))
    requests = load_requests(os.path.join(log_dir, "requests.log"))
    markers = marker_stats(log_dir)
    # 同一次运行的固化形态取证（容器内 connector import 探针进程写出）；两个阶段都通过才算通过
    provenance = load_provenance(log_dir)
    location_pass = all(
        isinstance(provenance.get(stage), dict) and provenance[stage].get("pass", False)
        for stage in PROVENANCE_STAGES)
    fm_check = (((provenance.get("before_tests") or {}).get("packages") or {}).get("flagmemory") or {})

    attempted = facts.get("service_launch") == "true"   # 起服务的命令已发出
    ready = flag(facts, "service_ready")
    env_up = flag(facts, "env_up_strict")
    cp1 = find(serve_log, lambda ln: CP1_RE.search(ln) is not None)
    cp2 = find(serve_log, lambda ln: CP2_RE.search(ln) is not None)
    removed = flag(facts, "container_removed")
    leftovers = to_int(facts.get("leftover_pids"))

    if requests:
        request_completed = all(r.get("ok") for r in requests)
        # 逐条按 request_sane 判，不看回答内容。requests[].expect_contains / content_ok（回答是否命中期望）
        # 照实记在 requests 里，是观察项：content_ok=false 不让本判据为 false，也不让 result 变 FAIL。
        request_content_sane = all(request_sane(r) for r in requests)
    else:
        request_completed = False if ready else None
        request_content_sane = False if ready else None
    criteria = {
        "env_up_strict": env_up,
        "acl_init_probe": flag(facts, "acl_init_probe"),
        "connector_import_probe": flag(facts, "connector_import_probe"),
        "service_ready": ready,
        # 检查点 1：服务启动日志出现 worker 侧注册行 ⇒ connector 被真实服务路径加载并初始化
        "cp1_worker_registered": bool(cp1) if attempted else None,
        # 检查点 2：host memory mode 行
        "cp2_host_memory_mode_logged": bool(cp2) if attempted else None,
        # 检查点 4：请求完成（HTTP 200 且输出非空）；request_content_sane 的逐条口径见 request_sane
        "request_completed": request_completed,
        "request_content_sane": request_content_sane,
        # 收尾：容器已删、停机前容器内进程无残留（本次从未起过容器时为 null）
        "teardown_clean": (removed is True and leftovers == 0) if env_up is not None else None,
    }
    values = list(criteria.values())
    if facts.get("result") == "ERROR":
        result = "ERROR"
    elif any(v is False for v in values) or not location_pass:
        result = "FAIL"
    elif all(v is True for v in values):
        result = "PASS"
    else:
        result = "ERROR"

    m1 = CP1_RE.search(cp1[0][1]) if cp1 else None
    m2 = CP2_RE.search(cp2[0][1]) if cp2 else None
    factory_lines = find(serve_log, lambda ln: FACTORY_LINE in ln)
    role_msgs = [m.group(0) for m in (ROLE_RE.search(ln) for ln in serve_log) if m]
    trace = first(serve_log, lambda ln: ln.startswith("Traceback"))
    args_window = next((w for w in (window(ln, "kv_transfer_config") for ln in serve_log) if w), None)
    # 服务实际生效的 kv-transfer-config：首个带 KVTransferConfig( 的行（vLLM 的 non-default args 行）
    server_kv = next((k for k in (server_kv_args(ln) for ln in serve_log) if k), None)
    checkpoints = {
        "cp1_line": cp1[0][1] if cp1 else None,
        "cp1_source": f"container/vllm_serve.log:{cp1[0][0]}" if cp1 else None,
        "cp1_line_count": len(cp1),
        "cp1_unique_gpu_kv_tensors": int(m1.group(1)) if m1 else None,
        "cp1_cpu_blocks": int(m1.group(2)) if m1 else None,
        "cp1_cpu_pool_gb": float(m1.group(3)) if m1 else None,
        "cp1_page_mib": float(m1.group(4)) if m1 else None,
        "cp2_line": cp2[0][1] if cp2 else None,
        "cp2_source": f"container/vllm_serve.log:{cp2[0][0]}" if cp2 else None,
        "cp2_host_memory_mode": m2.group(1) if m2 else None,
        # 检查点 3：只记录、不下判定（需要「关 connector」对照腿）
        "cp3_pool_lines": [ln for _, ln in find(serve_log, POOL_RE.search)],
        "factory_create_line": factory_lines[0][1] if factory_lines else None,
        "factory_create_line_count": len(factory_lines),
        "connector_role_messages": role_msgs,
        "per_layer_register_line_count": len(
            find(serve_log, lambda ln: "NpuSimpleCPUOffloadWorker: layer " in ln)),
        "prefix_caching_disabled_warning": first(
            serve_log, lambda ln: PREFIX_DISABLED in ln) is not None,
        "server_args_kv_transfer_window": args_window,
        "server_args_kv_transfer": server_kv,
        "traceback_count_in_serve_log": sum(ln.startswith("Traceback") for ln in serve_log),
        "serve_standard_ready_line": (first(std_log, lambda ln: "服务就绪" in ln) or (None, None))[1],
    }
    for req in requests:
        # 响应落盘名 = 请求体文件名 + .response.json（e2e_requests.sh 自 2026-12-10 起记 request_file；
        # 旧记录没有该字段时退回按 endpoint 末段拼）
        req["response_file"] = (
            f"container/responses/{req['request_file']}.response.json" if req.get("request_file")
            else f"container/responses/{req['endpoint'].rsplit('/', 1)[1]}-{req['name']}.response.json")

    summary = {
        "schema": "flagrt.case-summary/v1",
        "case": "e2e-vllm-kv-offload-ascend",
        "executed_at": facts.get("started_at"),
        "finished_at": facts.get("ended_at"),
        "result": result,
        "aborted_at_stage": facts.get("error_stage"),
        "criteria": criteria,
        "gate": {
            # 门禁最后一次核对的设备占用快照（起过环境后这几项只作背景记录）
            "attempts": sum(ln.startswith("== [0] 前置核对 第") for ln in run_log),
            "dies_total": to_int(facts.get("dies_total")),
            "dies_busy": to_int(facts.get("dies_busy")),
            "card_containers": to_int(facts.get("card_containers")),
            "card_container_names": [n for n in facts.get("card_container_names", "").split(",") if n],
            # 门禁第 1 条：所选 die 被哪些在跑容器映射（通过时为空）；特权容器单列
            "die_mapped_by": [n for n in facts.get("die_mapped_by", "").split(",") if n],
            "privileged_card_container_names": [
                n for n in facts.get("privileged_card_container_names", "").split(",") if n],
            # 门禁第 2 条：所选 die 的开卡实测（单 die 探针容器）
            "die_open_probe": flag(facts, "die_open_probe"),
            "die_open_probe_rc": to_int(facts.get("die_open_probe_rc")),
        },
        "checkpoints": checkpoints if attempted else None,
        "requests": requests,
        "observational_connector_markers": markers,
        "scope_note": (
            "判据＝RUNBOOK §4 检查点 1/2/4（connector 经真实 vLLM 服务路径加载并初始化 + 请求正常应答）。"
            "请求腿逐条核对，不看回答内容：request_completed＝HTTP 200 且输出非空；request_content_sane＝"
            f"HTTP 200、ok、无 error、finish_reason ∈ {{{', '.join(LEGAL_FINISH_REASONS)}}}、completion_tokens>0；"
            "requests[].expect_contains / content_ok 只是观察项（命中 true、未命中 false、未设期望 null），不计入判定。"
            "检查点 3 的「与关 connector 基线一致」需要开关对照腿，本样例只记录池数字、不下判定；"
            "observational_connector_markers 只记录 scheduler↔worker 是否真走过 store/load，不计入判定。"),
        "image": {"ref": facts.get("image_ref"), "id": facts.get("image_id")},
        "image_packages": json.loads(facts["image_packages"]) if facts.get("image_packages") else None,
        "import_location_pass": location_pass,
        "import_provenance": provenance,
        "env": {"dir": facts.get("env_dir"), "container": facts.get("container")},
        "die": to_int(facts.get("die")),
        "model": {
            "name": facts.get("model_name"),
            "path_in_container": f"/workspace/models/{facts.get('model_name')}" if facts.get("model_name") else None,
            "num_hidden_layers": to_int(facts.get("model_num_hidden_layers")),
        },
        "flagmemory": {
            "connector_module": "flagmemory.tiering.offload.npu",
            # 实际加载到的发行包版本与模块文件，取自用例执行前那次固化形态取证
            "distribution_version": fm_check.get("version"),
            "module_file": fm_check.get("__file__"),
        },
        "kv_transfer_config": facts.get("kv_transfer_config"),
        # connector 自身 logger 的 INFO 在 vllm serve 下默认不可见；取证钩子 on 时检查点 1/2 的行才进服务日志
        "connector_log_sink": (
            "harness-sitecustomize-hook" if facts.get("connector_log_hook") == "true"
            else ("native(…日志行默认不可见)" if facts.get("connector_log_hook") == "false" else None)),
        "serve_standard_env": facts.get("serve_env"),
        "serve_standard_sha256": facts.get("serve_standard_sha256"),
        "runtime_team": {
            "head": facts.get("runtime_team_head"),
            "branch": facts.get("runtime_team_branch"),
            "case_dir_uncommitted_entries": to_int(facts.get("case_dir_uncommitted_files")),
        },
        "teardown": {
            "container_removed": removed,
            "leftover_pids": leftovers,
            "leftover_probe_containers": to_int(facts.get("leftover_probe_containers")),
            "die_procs_after": to_int(facts.get("die_procs_after")),
        },
        "logs": {
            "host": facts.get("host"),
            "dir": facts.get("log_dir"),
            "vllm_serve_log_sha256": sha256_of(os.path.join(log_dir, "container", "vllm_serve.log")),
        },
    }
    with open(summary_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
        f.write("\n")
    # 加载证据原样放到 summary.json 旁边（与训练腿样例的 evidence/imports.json 同名）
    imports_src = os.path.join(log_dir, "container", "imports.json")
    if provenance and os.path.exists(imports_src):
        with open(imports_src, "rb") as src, \
                open(os.path.join(os.path.dirname(os.path.abspath(summary_path)), "imports.json"), "wb") as dst:
            dst.write(src.read())

    # ---------------- 证据截选 ----------------
    ex = [
        "# e2e-vllm-kv-offload-ascend 证据截选",
        f"# 生成：scripts/make_summary.py {datetime.now().astimezone().isoformat(timespec='seconds')}"
        f"｜执行机 {facts.get('host', '?')}｜完整日志目录 {log_dir}",
        "# 每段开头标注来源文件与行号（行号从 1 起）；标「窗口」的长行只截命中点前后一段。",
        "",
        "## 判定",
        f"result: {result}",
    ]
    if facts.get("error_stage"):
        ex.append(f"中止于阶段: {facts['error_stage']}")
    for key, val in criteria.items():
        ex.append(f"- {key}: {'未执行' if val is None else ('true' if val else 'false')}")
    ex.append(f"- import_location_pass: {'true' if location_pass else 'false'}（固化形态取证：收集前与用例执行前两阶段）")
    if facts.get("connector_log_hook") is not None:
        ex.append(f"- connector_log_sink: {summary['connector_log_sink']}"
                  "（connector 自身 logger 的 INFO 在 vllm serve 下默认不可见；钩子 on 时检查点 1/2 的行才进服务日志）")
    ex.append("（请求腿口径：request_completed＝HTTP 200 且输出非空；request_content_sane＝逐条 HTTP 200、ok、无 error、"
              f"finish_reason ∈ {{{', '.join(LEGAL_FINISH_REASONS)}}}、completion_tokens>0，不看回答内容；"
              "requests 的 expect_contains / content_ok 只是观察项，不计入判定）")

    def section(title, source, lines):
        if lines:
            ex.extend(["", f"## {title}", f"来源：{source}", "```"] + lines + ["```"])

    prov_lines = []
    for stage in PROVENANCE_STAGES:
        record = provenance.get(stage)
        if not isinstance(record, dict):
            prov_lines.append(f"{stage}: 未执行")
            continue
        prov_lines.append(f"{stage}: pass={record.get('pass')} interpreter={record.get('interpreter')} "
                          f"safe_path={record.get('safe_path')} shadow_paths={record.get('shadow_paths')}")
        for name, check in (record.get("packages") or {}).items():
            prov_lines.append(f"  {name}: {'PASS' if check.get('pass') else 'FAIL'} "
                              f"{check.get('__file__') or check.get('error')} version={check.get('version')}")
    section("固化形态取证（收集前与用例执行前各一次；三个固化包须来自镜像内 site-packages）",
            "container/imports.json（容器内 connector import 探针进程写出）", prov_lines)
    if facts.get("kv_transfer_config"):
        section("下发的 kv-transfer-config", "run.log 第 0 步 0d（facts：kv_transfer_config）",
                [f"实际下发: {facts.get('kv_transfer_config')}",
                 "来源    : RUNBOOK §3 原文（样例编写时照抄的常量）+ kv_role=kv_both；运行时不读组件仓核对"])

    if attempted and ready:
        section("检查点 1 原文（RUNBOOK §4）",
                f"container/vllm_serve.log 行 {[i for i, _ in cp1]}" if cp1 else "（无命中）",
                [ln for _, ln in cp1])
        if not cp1:
            ex.extend(["", "## 检查点 1 原文（RUNBOOK §4）",
                       "服务日志里没有 `NpuSimpleCPUOffloadWorker: N unique GPU KV tensors, allocating M CPU blocks` 这一行。"])
        section("检查点 2 原文", f"container/vllm_serve.log 行 {[i for i, _ in cp2]}", [ln for _, ln in cp2])
        section("vLLM connector 工厂加载旁证（scheduler 侧与 worker 侧各一行）",
                "container/vllm_serve.log（全部命中行）", [ln for _, ln in factory_lines])
        section("connector 两侧角色行", "container/vllm_serve.log（正则截取的消息段）", role_msgs)
        section("池数字（检查点 3 只记录、不下判定）", "container/vllm_serve.log", checkpoints["cp3_pool_lines"])
        section("服务实际生效的 kv_transfer_config（server_args 行，窗口）", "container/vllm_serve.log",
                [args_window] if args_window else [])
        section("服务日志 KVTransferConfig(...) 解析出的三个字段（服务实际生效的 connector / role / 模块路径）",
                "container/vllm_serve.log（首个含 KVTransferConfig( 的行）",
                [json.dumps(server_kv, ensure_ascii=False)] if server_kv else [])
        if checkpoints["prefix_caching_disabled_warning"]:
            section("⚠ prefix caching 被判定为关闭（connector 会整体停用）", "container/vllm_serve.log",
                    [hit[1] for hit in find(serve_log, lambda ln: PREFIX_DISABLED in ln)])
        if requests:
            lines = []
            for r in requests:
                shown = " ".join((r.get("text") or "").split())[:200]
                prompt = " ".join((r.get("prompt") or "").split())[:160]
                lines.append(f"- {r['name']} {r['endpoint']} http={r['http_code']} "
                             f"prompt_tokens={r['prompt_tokens']} completion_tokens={r['completion_tokens']} "
                             f"finish={r['finish_reason']} content_ok={r['content_ok']}")
                lines.append(f"    prompt: {prompt}")
                lines.append(f"    reply : {shown}")
                if r.get("error"):
                    lines.append(f"    error : {r['error']}")
            section("请求与回复摘要（原始响应整份在 container/responses/）", "requests.log 的 REQUESTS_JSON 行", lines)
        if markers:
            lines = [markers[k] for k in ("swap_marker", "register_entered", "register_dedup",
                                          "register_backend_init") if markers[k]]
            lines.append(
                f"register_completed={markers['register_completed']} diag_lines={markers['diag_lines']} "
                f"cpu_lookup={markers['diag_cpu_lookup_lines']} store_meta={markers['diag_store_meta_lines']} "
                f"load_meta={markers['diag_load_meta_lines']} worker_meta={markers['diag_worker_meta_lines']} "
                f"store_hwm_max={markers['store_hwm_max']} load_hwm_max={markers['load_hwm_max']}")
            section("connector 自写 marker 摘录（FlagMemory 既有代码写的 /tmp/w2_marker_*.txt，旁证，不计入判定）",
                    "w2_marker_swap.txt / w2_marker_register.txt / w2_marker_diag.txt", lines)
            # D2H / H2D 实际提交的 DMA 批次（PTG_1 的 PPU 样例把同类的 store 计数记为 dma_store_log）
            lines = [f"D2H store: 批次={markers['dma_store']['batches']} 块数合计={markers['dma_store']['blocks_total']} "
                     f"单批最大={markers['dma_store']['blocks_per_batch_max']}",
                     f"H2D load : 批次={markers['dma_load']['batches']} 块数合计={markers['dma_load']['blocks_total']} "
                     f"单批最大={markers['dma_load']['blocks_per_batch_max']}",
                     f"worker_meta 累计已完成 store 块数={markers['worker_meta_completed_store_blocks_total']}；"
                     f"cpu_lookup gpu_hit 最大={markers['diag_cpu_lookup_gpu_hit_max']}"]
            lines += read_lines(os.path.join(log_dir, "w2_marker_transfers.txt"))[:40]
            section("D2H / H2D DMA 批次（w2_marker_transfers.txt：每个真正提交的批次一行；观察项，不计入判定）",
                    "w2_marker_transfers.txt（最多列前 40 行）+ w2_marker_diag.txt", lines)
            reg_lines = read_lines(os.path.join(log_dir, "w2_marker_register.txt"))
            raised = first(reg_lines, lambda ln: ln.startswith("register RAISED"))
            if raised:
                section("⚠ register_kv_caches 抛异常",
                        f"w2_marker_register.txt:{raised[0]}", reg_lines[raised[0] - 1: raised[0] + 40])
        if not cp1 and markers and markers["register_completed"]:
            ex.extend([
                "", "## ⚠ 检查点 1/2 的日志行缺失，但 connector marker 显示 worker 侧注册已完成",
                "RUNBOOK §4 承诺的两行是 connector 用 `vllm.logger.init_logger(__name__)` 打的，logger 名在 `flagmemory.*` 下；",
                "vLLM 只给 `vllm.*` 日志树配 handler（根 logger 无 handler、级别 WARNING），所以这两行在真实 vllm serve 下",
                "默认发不出来。marker 里的 `dedup done n_unique=… cpu_blocks=…` / `backend init done pin_modes=[…]` 是同一段代码",
                "相邻两行写的同一组事实。取证钩子（scripts/pyhook，E2E_CONNECTOR_LOG_HOOK，默认 on）打开时这两行才会进服务日志；",
                f"本次 connector_log_sink={summary['connector_log_sink']}。",
            ])
    elif attempted:
        section("serve_standard.log 末 40 行（服务未就绪）", "container/serve_standard.log", std_log[-40:])
        section("服务日志里的首处 Traceback（后 60 行）",
                f"container/vllm_serve.log:{trace[0]}" if trace else "（无 Traceback）",
                serve_log[trace[0] - 1: trace[0] + 60] if trace else serve_log[-60:])
    elif env_up:
        for probe in ("probe-aclinit.log", "probe-import.log"):
            section(f"容器内探针输出（末 40 行）", probe, read_lines(os.path.join(log_dir, probe))[-40:])
    else:
        starts = [i for i, ln in enumerate(run_log) if ln.startswith("== [0]")]
        if starts:
            start = starts[-1]
            end = next((i for i, ln in enumerate(run_log) if i > start and ln.startswith("== [6]")), len(run_log))
            section("前置核对输出（最后一次核对，止于这一步，未起任何容器）",
                   f"run.log:{start + 1}-{start + (end - start)}", run_log[start:end])

    ps_after = read_lines(os.path.join(log_dir, "docker-ps-after.txt"))
    lines = [f"docker ps: {ln}" for ln in ps_after] or ["docker ps: (无在跑容器)"]
    for ln in read_lines(os.path.join(log_dir, "die-table-after.txt")):
        f = ln.split("\t")
        lines.append(f"npu-smi die {f[0]}: AICore={f[1]}% HBM已用={f[2]}MB 进程数={f[3]} {f[4]}".rstrip())
    section("收尾后机器状态（只列在跑的容器）", "docker-ps-after.txt（docker ps）与 die-table-after.txt（npu-smi 按 die 汇总）", lines)
    with open(excerpt_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(ex) + "\n")

    print(f"summary -> {summary_path}")
    print(f"excerpt -> {excerpt_path}")
    print(f"RESULT\t{result}")


if __name__ == "__main__":
    main()
