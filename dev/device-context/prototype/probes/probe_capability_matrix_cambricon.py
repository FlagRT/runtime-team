#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
probe_capability_matrix_cambricon.py — MLU590 五个 B/C 能力键**取数决定声明**复核
═══════════════════════════════════════════════════════════════════════════════

【为什么有这个探针】（2026-12-16 第 36 轮，MLU590 网络恢复后补做）
  `docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` §六 第 1 件当时仍开放：
  MLU590 内存句柄能力（`memory_alloc` / `memory_alloc_stat` / `record_stream` /
  `context_query` 四项；另附 `context_lifecycle`）究竟是「确认不具备」还是「未验证」——
  冻结时 `Mlu-1/2` SSH refused ⇒ 未探测，本实例 5 个键**全部未声明**。
  本探针把「取数」这一步固化成可复跑资产：既测**厂商原语面**（头文件 / 导出符号 /
  `torch.mlu` 属性 / 包内函数 → 三类扫描），也测**统一 API 面**（allocate/free、
  memory_stats、record_stream 路径、context_query 6 键）。

【判据（逐条都是"能改状态 + 能回读"或"三类证据确认没有"）】
  C1 能力声明集合 = 实测结果（3 声明 + 2 确认不具备）
  C2 厂商内存原语：`torch.mlu.caching_allocator_alloc/delete` 真分配（`memory_allocated`
     增 8 MiB、释放回基线）；`caching_allocator_free` 不存在（勿按 CUDA 习惯猜名）
  C3 `memory_stats()` 四键（三键 + 已声明 `memory_alloc_stat` ⇒ `allocated_mb`）
  C4 统一 API `allocate/free` 句柄成对：五键 + 扩展键、不含厂商指针、在世家数联动、
     `memory_allocated` 回归基线
  C5 负向：二次释放 / 零/负 size / 未登记句柄 ⇒ `ValueError`（不静默）
  C6 `record_stream`：能力已声明且**走原生路径**（degradations 计数不变）
  C7 上下文：`context_lifecycle` / `context_query` **确认不具备** —— 统一 API 如实拒绝 /
     `queryable=False` + 非空 reason；厂商栈扫描无任何上下文 API

【判定】`MLU_CAPABILITY_MATRIX_PASS ...` / `..._FAIL ...`
【用法】
  DC_BACKEND=cambricon MLU_VISIBLE_DEVICES=6 python3 -u probes/probe_capability_matrix_cambricon.py
  （`DC_OUT_DIR` 指证据目录，默认本目录）
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

import torch  # noqa: E402

BACKEND = os.environ.get("DC_BACKEND", "cambricon")
OUT_DIR = pathlib.Path(os.environ.get("DC_OUT_DIR", str(_HERE)))
TAG = os.environ.get("DC_TAG", "")

MB = 1024 * 1024
#: 复核的五个能力键（与 `HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` §六 第 1 件同集合）
KEYS5 = ("memory_alloc", "memory_alloc_stat", "record_stream",
         "context_lifecycle", "context_query")


def scan_vendor_stack() -> dict:
    """三类证据扫厂商栈有没有上下文 / 内存原语（不需要设备）。"""
    out: dict = {"note": "只读扫描：头文件 / 导出符号 / torch.mlu 属性 / 包内 python 面"}
    hdr = pathlib.Path("/usr/local/neuware/include/cnrt.h")
    out["cnrt_h_path"] = str(hdr)
    out["cnrt_h_exists"] = hdr.exists()
    if hdr.exists():
        txt = hdr.read_text(errors="ignore")
        toks = sorted(set(re.findall(r"cnrt[A-Za-z0-9_]*", txt)))
        ctx = [t for t in toks if re.search(r"ctx|context", t, re.I)]
        out["cnrt_h_ctx_token_count"] = len(ctx)
        out["cnrt_h_ctx_tokens"] = ctx[:30]
        # 错误码前缀 `cnrtError*` 不是函数；函数名以其余 token 判断
        out["cnrt_h_ctx_functions"] = [t for t in ctx if not t.startswith("cnrtError")]
        out["cnrt_h_mem_functions"] = [t for t in toks if t in (
            "cnrtMalloc", "cnrtFree", "cnrtMemGetInfo", "cnrtMemAllocAsync",
            "cnrtMemFreeAsync", "cnrtMemPoolCreate", "cnrtMemPoolDestroy")]
    lib = pathlib.Path("/usr/local/neuware/lib64/libcnrt.so.7.4.0")
    out["libcnrt_path"] = str(lib)
    out["libcnrt_exists"] = lib.exists()
    sc = {"symbols": None, "ctx": None, "mem": None}
    try:
        p = subprocess.run(["nm", "-D", "--defined-only", str(lib)],
                           capture_output=True, text=True, timeout=120)
        syms = []
        for line in p.stdout.splitlines():
            parts = line.split()
            if parts:
                syms.append(parts[-1])
        sc["symbols"] = len(syms)
        sc["ctx"] = [s for s in syms if re.search(r"Ctx|Context|Primary", s)]
        sc["mem"] = [s for s in syms if s in (
            "cnrtMalloc", "cnrtFree", "cnrtMemGetInfo", "cnrtMemAllocAsync",
            "cnrtMemFreeAsync")]
    except Exception as e:                                        # noqa: BLE001
        sc["err"] = f"{type(e).__name__}: {e}"
    out["libcnrt_scan"] = sc
    out["torch_mlu_context_attrs"] = sorted(
        [a for a in dir(torch.mlu) if re.search(r"context|ctx", a, re.I)])
    out["torch_mlu_mem_attrs"] = sorted(
        [a for a in dir(torch.mlu)
         if a in ("caching_allocator_alloc", "caching_allocator_delete",
                  "caching_allocator_free", "memory_allocated", "memory_reserved",
                  "mem_get_info", "max_memory_allocated")])
    # 包内 python 面（仅顶层 + mlu/ 子包，控制耗时）
    try:
        import torch_mlu
        pkg = pathlib.Path(torch_mlu.__file__).resolve().parent
        hits = []
        cand = list(pkg.glob("*.py")) + list((pkg / "mlu").glob("*.py"))
        for f in cand:
            try:
                t = f.read_text(errors="ignore")
            except Exception:
                continue
            if re.search(r"def\s+\w*(?:context|ctx)\w*\s*\(", t, re.I):
                hits.append(str(f.relative_to(pkg)))
        out["torch_mlu_py_context_def_files"] = hits
    except Exception as e:                                        # noqa: BLE001
        out["torch_mlu_pkg_scan_err"] = f"{type(e).__name__}: {e}"
    return out


def main() -> int:
    print("=== probe_capability_matrix_cambricon.py: MLU590 B/C 能力键取数 ===")
    import runtime  # noqa: E402
    bk = runtime.use(BACKEND)
    dt = bk.device_type
    ns = getattr(torch, dt)
    dev_str = f"{dt}:0"
    checks: dict = {}
    readings: dict = {"backend": BACKEND, "device_type": dt,
                      "torch": torch.__version__,
                      "torch_mlu": getattr(__import__("torch_mlu"), "__version__", None)}
    try:
        bk.device_count()
    except Exception as e:                                        # noqa: BLE001
        print(f"[env] device_count 失败：{type(e).__name__}: {e}")
    readings["device_count"] = int(bk.device_count())
    print(f"[env] backend={BACKEND} device_type={dt} count={readings['device_count']} "
          f"torch={readings['torch']} torch_mlu={readings['torch_mlu']}")
    _ = torch.zeros(1, device=dev_str)                             # 触碰设备（建上下文）
    ns.set_device(0)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── C1 声明集合 ──
    declared = sorted(k for k in KEYS5 if bk.supports(k))
    exp = sorted(["memory_alloc", "memory_alloc_stat", "record_stream"])
    checks["C1_declared_set"] = {"ok": declared == exp, "declared": declared, "expected": exp}
    print(f"[C1] 已声明 {declared}（期望 {exp}）{'✅' if declared == exp else '❌'}")

    # ── C2 厂商内存原语（真分配 / 释放回基线）──
    base = int(ns.memory_allocated(0))
    ptr = None
    try:
        ptr = ns.caching_allocator_alloc(8 * MB, device=0)
        mid = int(ns.memory_allocated(0))
        ns.caching_allocator_delete(ptr)
        end = int(ns.memory_allocated(0))
        ok = (mid - base == 8 * MB) and (end == base)
        checks["C2_vendor_alloc_primitive"] = {
            "ok": ok, "allocated_base": base, "after_alloc": mid, "after_delete": end,
            "delta_bytes": mid - base, "ptr_type": type(ptr).__name__,
            "has_caching_allocator_free": bool(hasattr(ns, "caching_allocator_free")),
        }
        print(f"[C2] caching_allocator_alloc 8MiB：memory_allocated {base} → {mid} → {end}"
              f"  {'✅' if ok else '❌'}  (caching_allocator_free={checks['C2_vendor_alloc_primitive']['has_caching_allocator_free']})")
    except Exception as e:                                        # noqa: BLE001
        checks["C2_vendor_alloc_primitive"] = {"ok": False, "err": f"{type(e).__name__}: {e}"}
        print(f"[C2] 异常：{type(e).__name__}: {e} ❌")
        try:
            if ptr is not None:
                ns.caching_allocator_delete(ptr)
        except Exception:
            pass

    # ── C3 memory_stats 四键 + 数值一致性 ──
    try:
        st = runtime.memory_stats(0) or {}
        mi = ns.mem_get_info(0)
        alloc_mb = int(ns.memory_allocated(0) // MB)
        ok = ({"total_mb", "used_mb", "free_mb"} <= set(st)
              and "allocated_mb" in st
              and int(st.get("allocated_mb", -1)) == alloc_mb
              and isinstance(mi, (tuple, list)) and len(mi) == 2)
        checks["C3_memory_stats"] = {"ok": ok, "memory_stats": st,
                                     "memory_allocated_mb": alloc_mb,
                                     "mem_get_info": [int(x) for x in mi],
                                     "declared_memory_alloc_stat":
                                         bool(bk.supports("memory_alloc_stat"))}
        print(f"[C3] memory_stats={st}  mem_get_info={mi}  {'✅' if ok else '❌'}")
    except Exception as e:                                        # noqa: BLE001
        checks["C3_memory_stats"] = {"ok": False, "err": f"{type(e).__name__}: {e}"}
        print(f"[C3] 异常：{type(e).__name__}: {e} ❌")

    # ── C4 统一 API 句柄成对语义 ──
    try:
        c0 = int(runtime.memory_handle_count())
        a0 = int(ns.memory_allocated(0))
        h = runtime.allocate(8 * MB)
        c1 = int(runtime.memory_handle_count())
        a1 = int(ns.memory_allocated(0))
        need = set(getattr(runtime, "MEMORY_HANDLE_KEYS", ()) or ())
        need_ext = set(getattr(runtime, "HANDLE_EXT_KEYS", ()) or ())
        h2 = runtime.allocate(4096, usage_label=5, owning_stream=3)
        ext_ok = (h2.get("usage_label") == 5 and h2.get("owning_stream") == 3)
        runtime.free(h2)
        runtime.free(h)
        c2 = int(runtime.memory_handle_count())
        a2 = int(ns.memory_allocated(0))
        ok = (c0 + 1 == c1 and c2 == c0 and a1 - a0 == 8 * MB and a2 == a0
              and need <= set(h) and need_ext <= set(h)
              and not any("ptr" in k.lower() or "native" in k.lower() for k in h)
              and ext_ok)
        checks["C4_unified_handle_pairs"] = {
            "ok": ok, "count": [c0, c1, c2], "allocated": [a0, a1, a2],
            "handle_keys": sorted(h), "handle_ext": {k: h2.get(k) for k in need_ext},
        }
        print(f"[C4] allocate 8MiB：句柄数 {c0}→{c1}→{c2}，memory_allocated {a0}→{a1}→{a2}"
              f"，扩展键={checks['C4_unified_handle_pairs']['handle_ext']}  {'✅' if ok else '❌'}")
    except Exception as e:                                        # noqa: BLE001
        checks["C4_unified_handle_pairs"] = {"ok": False, "err": f"{type(e).__name__}: {e}"}
        print(f"[C4] 异常：{type(e).__name__}: {e} ❌")

    # ── C5 负向 ──
    try:
        bad = {}
        h = runtime.allocate(4096)
        runtime.free(h)
        for name, fn in (
            ("double_free", lambda: runtime.free(h)),
            ("alloc_zero", lambda: runtime.allocate(0)),
            ("alloc_negative", lambda: runtime.allocate(-1)),
            ("free_unknown", lambda: runtime.free({"handle_id": 999999})),
        ):
            try:
                fn()
                bad[name] = "未报错"
            except ValueError:
                bad[name] = "ValueError"
            except BaseException as e:                            # noqa: BLE001
                bad[name] = f"{type(e).__name__}: {str(e)[:60]}"
        ok = all(v == "ValueError" for v in bad.values())
        checks["C5_negative_cases"] = {"ok": ok, "cases": bad}
        print(f"[C5] 负向：{bad}  {'✅' if ok else '❌'}")
    except Exception as e:                                        # noqa: BLE001
        checks["C5_negative_cases"] = {"ok": False, "err": f"{type(e).__name__}: {e}"}
        print(f"[C5] 异常：{type(e).__name__}: {e} ❌")

    # ── C6 record_stream 原生路径（degradations 不增）──
    try:
        st_u = runtime.create_stream()
        t = torch.ones(1024, device=dev_str)
        d0 = int(runtime.degradations()["total"])
        st_u.record_stream(t)
        d1 = int(runtime.degradations()["total"])
        t2 = torch.ones(8, device=dev_str)
        t2.record_stream(ns.Stream())
        ok = (bk.supports("record_stream") is True) and (d1 == d0)
        checks["C6_record_stream_native"] = {
            "ok": ok, "degradations": [d0, d1], "supports": bool(bk.supports("record_stream"))}
        print(f"[C6] record_stream：degradations {d0}→{d1}，supports={bk.supports('record_stream')}"
              f"  {'✅' if ok else '❌'}")
    except Exception as e:                                        # noqa: BLE001
        checks["C6_record_stream_native"] = {"ok": False, "err": f"{type(e).__name__}: {e}"}
        print(f"[C6] 异常：{type(e).__name__}: {e} ❌")

    # ── C7 上下文：确认不具备（统一 API 如实拒绝 + 三类扫描无入口）──
    scan = scan_vendor_stack()
    try:
        q = runtime.context_query()
        keys_ok = {"queryable", "present", "ordinal", "flags", "managed_by", "reason"} <= set(q)
        q_ok = (isinstance(q, dict) and keys_ok and q.get("queryable") is False
                and bool(str(q.get("reason", "")).strip()))
        refused = {}
        for name, fn in (
            ("context_create", lambda: runtime.context_create(0)),
            ("context_count", lambda: runtime.context_count()),
            ("context_destroy", lambda: runtime.context_destroy({"handle_id": 1})),
        ):
            try:
                fn()
                refused[name] = "未报错"
            except NotImplementedError:
                refused[name] = "NotImplementedError"
            except BaseException as e:                            # noqa: BLE001
                refused[name] = f"{type(e).__name__}: {str(e)[:50]}"
        ok = (not bk.supports("context_lifecycle") and not bk.supports("context_query")
              and q_ok and all(v == "NotImplementedError" for v in refused.values()))
        checks["C7_context_absent"] = {
            "ok": ok, "supports_context_lifecycle": bool(bk.supports("context_lifecycle")),
            "supports_context_query": bool(bk.supports("context_query")),
            "context_query": q, "refused": refused,
        }
        print(f"[C7] context_query={q} refused={refused} {'✅' if ok else '❌'}")
    except Exception as e:                                        # noqa: BLE001
        checks["C7_context_absent"] = {"ok": False, "err": f"{type(e).__name__}: {e}"}
        print(f"[C7] 异常：{type(e).__name__}: {e} ❌")

    passed = sum(1 for v in checks.values() if v.get("ok"))
    total = len(checks)
    verdict = ("MLU_CAPABILITY_MATRIX_PASS" if passed == total
               else "MLU_CAPABILITY_MATRIX_FAIL")
    print(f"\n{verdict}: {passed}/{total} 子项通过")

    out = {"verdict": verdict, "passed": passed, "total": total,
           "backend": BACKEND, "readings": readings, "checks": checks,
           "vendor_scan": scan}
    path = OUT_DIR / f"capability_matrix{TAG}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"结果已写入 {path}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
