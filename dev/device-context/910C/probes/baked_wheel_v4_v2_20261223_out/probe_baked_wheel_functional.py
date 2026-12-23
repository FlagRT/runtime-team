#!/usr/bin/env python3
"""910C v4/v2 镜像固化 flagos-device-context 0.4.0 的真卡最小功能用例（T2 / T3）。

约束：容器内**不挂源码、不设 PYTHONPATH**，只用镜像 site-packages 中的安装包。
覆盖（T2/T3 判据）：
  P0 包来源：runtime.__file__ 在 site-packages、dist 版本 0.4.0（组件轴）、接口轴 0.1.0
  P1 后端：runtime.use("ascend")；device_count() ≥ 1（单 die 环境应为 1）
  P2 设备：set_device(0) 后读回当前设备一致；memory_stats(0) 可读
  P3 流/事件：create_stream + create_event；event.record(stream) → synchronize → query=True
  P4 内存句柄：allocate(4MB) 返回统一句柄（含 MEMORY_HANDLE_KEYS 五键）
  P5 跨流保护：Stream.record_stream(tensor) 不抛错（ascend 声明 record_stream → 原生路径）
  P6 释放：free(handle) 后 memory_handle_count() 回到基线；synchronize 正常
  P7 负向反证：allocate(-1) 必须报错；重复 free 必须报错；负向不改变在世句柄数
  P8（边界记录，不计入通过数）：0.4.0 的 allocate() 不接受 v0.5.0 扩展参数
     usage_label / owning_stream（应 TypeError）——说明清单 ③ 中该两项属 0.5.0 接口
"""
import importlib.metadata as md
import os
import sys
import traceback

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print("  [%s] %s %s" % ("PASS" if ok else "FAIL", name, detail), flush=True)


def info(name, detail=""):
    print("  [INFO] %s %s" % (name, detail), flush=True)


def main():
    print("== 910C 固化 0.4.0 真卡最小功能用例 ==", flush=True)
    print("[env] python=%s exec=%s" % (sys.version.split()[0], sys.executable), flush=True)
    print("[env] ASCEND_RT_VISIBLE_DEVICES=%r" % os.environ.get("ASCEND_RT_VISIBLE_DEVICES"), flush=True)
    print("[env] PYTHONPATH=%r" % os.environ.get("PYTHONPATH"), flush=True)

    import runtime
    print("[pkg] runtime.__file__ = %s" % runtime.__file__, flush=True)
    print("[pkg] runtime.__version__ = %s" % getattr(runtime, "__version__", None), flush=True)
    print("[pkg] runtime.__component_version__ = %s" % getattr(runtime, "__component_version__", None), flush=True)
    dist_ver = md.version("flagos-device-context")
    print("[pkg] dist flagos-device-context = %s" % dist_ver, flush=True)
    pypath = os.environ.get("PYTHONPATH") or ""
    p0 = ("site-packages" in os.path.realpath(runtime.__file__)
          and dist_ver == "0.4.0"
          and getattr(runtime, "__component_version__", None) == "0.4.0"
          and "/workspace" not in pypath and "prototype" not in pypath)
    check("P0 包来自 site-packages 且版本 0.4.0", p0,
          "dist=%s comp=%s PYTHONPATH=镜像自带CANN路径" % (dist_ver, getattr(runtime, "__component_version__", None)))

    import torch
    import torch_npu
    print("[fw] torch=%s torch_npu=%s" % (torch.__version__, torch_npu.__version__), flush=True)

    runtime.use("ascend")
    cur = runtime.current_name()
    n = runtime.device_count()
    print("[rt] current_name=%s device_count=%s" % (cur, n), flush=True)
    check("P1 use('ascend') 且 device_count>=1", cur == "ascend" and int(n) >= 1, "count=%s" % n)

    runtime.set_device(0)
    dev_now = torch.npu.current_device()
    stats = runtime.memory_stats(0)
    print("[rt] set_device(0) -> torch.npu.current_device()=%s memory_stats keys=%s"
          % (dev_now, sorted(stats) if isinstance(stats, dict) else type(stats).__name__), flush=True)
    check("P2 set_device(0) 生效且 memory_stats 可读",
          dev_now == 0 and isinstance(stats, dict), "current=%s" % dev_now)

    s = runtime.create_stream()
    e = runtime.create_event()
    e.record(s)
    s.synchronize()
    q = e.query()
    print("[rt] stream=%r event=%r event.query()=%s" % (s, e, q), flush=True)
    check("P3 create_stream/create_event + record/synchronize/query",
          q is True, "query=%s" % q)

    base_cnt = runtime.memory_handle_count()
    h = runtime.allocate(4 * 1024 * 1024, ordinal=0)
    keys = sorted(h) if isinstance(h, dict) else []
    must = {"handle_id", "kind", "backend", "ordinal", "size_bytes"}
    print("[rt] allocate(4MB) -> keys=%s handle_id=%r ordinal=%r" % (keys, h.get("handle_id"), h.get("ordinal")), flush=True)
    check("P4 allocate 返回统一句柄（五公共字段齐全）",
          isinstance(h, dict) and must <= set(keys) and h.get("ordinal") == 0,
          "keys=%s" % keys)

    deg0 = runtime.degradations()
    t = torch.ones(1024, device="npu:0")
    s.record_stream(t)
    deg1 = runtime.degradations()
    print("[rt] record_stream OK; degradations before=%r after=%r" % (deg0, deg1), flush=True)
    check("P5 Stream.record_stream(tensor) 原生路径不抛错",
          deg1 == deg0, "degradations unchanged")

    cnt_after_alloc = runtime.memory_handle_count()
    runtime.free(h)
    cnt_after_free = runtime.memory_handle_count()
    runtime.synchronize(0)
    print("[rt] handle_count base=%s after_alloc=%s after_free=%s"
          % (base_cnt, cnt_after_alloc, cnt_after_free), flush=True)
    check("P6 free 后句柄数回到基线且 synchronize 正常",
          cnt_after_alloc == base_cnt + 1 and cnt_after_free == base_cnt,
          "base=%s alloc=%s free=%s" % (base_cnt, cnt_after_alloc, cnt_after_free))

    # P7 负向：错误输入必须报错，且不动在世句柄数
    neg_ok = True
    try:
        runtime.allocate(-1)
        neg_ok = False
        print("  [neg] allocate(-1) 未报错（异常）", flush=True)
    except Exception as exc:  # noqa: BLE001
        print("  [neg] allocate(-1) -> %s: %s" % (type(exc).__name__, str(exc)[:100]), flush=True)
        neg_ok = neg_ok and (runtime.memory_handle_count() == cnt_after_free)
    try:
        runtime.free(h)
        neg_ok = False
        print("  [neg] 重复 free 未报错（异常）", flush=True)
    except Exception as exc:  # noqa: BLE001
        print("  [neg] 重复 free -> %s: %s" % (type(exc).__name__, str(exc)[:100]), flush=True)
        neg_ok = neg_ok and (runtime.memory_handle_count() == cnt_after_free)
    check("P7 负向反证（allocate(-1) 与重复 free 均报错，句柄数不变）", neg_ok,
          "count=%s" % runtime.memory_handle_count())

    # P8 边界记录：0.4.0 无 v0.5.0 扩展参数
    ext_raised = None
    try:
        runtime.allocate(4096, usage_label=1, owning_stream=0)
    except TypeError as exc:
        ext_raised = "TypeError: %s" % str(exc)[:80]
    except Exception as exc:  # noqa: BLE001
        ext_raised = "%s: %s" % (type(exc).__name__, str(exc)[:80])
    print("  [boundary] allocate(usage_label=, owning_stream=) -> %s" % (ext_raised or "未报错"), flush=True)
    info("P8 0.4.0 无 HANDLE_EXT_KEYS 扩参（该两项属 v0.5.0 接口）",
         "hasattr=%s" % hasattr(runtime, "HANDLE_EXT_KEYS"))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print("=== 结果: %d 通过 / %d 失败 ===" % (passed, total - passed), flush=True)
    return 0 if passed == total else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        print("=== 结果: 0 通过 / 1 失败（异常中止）===", flush=True)
        sys.exit(2)
