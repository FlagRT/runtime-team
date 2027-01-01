#!/usr/bin/env python3
"""
统一运行时 conformance 运行框架（runtime/conformance/runner.py）

与 910C 阶段的 conformance 的区别：**设备抽象全部由统一运行时 API 提供**，
不再在 runner 里直接 import 厂商扩展。

  - 用例文件（cases.py 13 例 / infer_cases.py 6 例）保持原样，
    它们只通过 ctx 访问设备（device/sync/event/stream/stream_ctx/current_stream）
  - ctx 由 runtime.use(backend) 组装 → 切换后端只改 --backend
  - 新增一家芯片 = 实现 RuntimeBackend + 跑本 runner

用法：
    python3 runner.py --backend ascend                      # 13 例
    python3 runner.py --backend ascend --cases infer_cases  # 6 例
    python3 runner.py --backend kunlun                      # stub（报告未实现能力）

从 benchmarks/ascend_regression/conformance 迁移而来；原位置保留为 910C 阶段归档。
"""

import argparse
import importlib
import json
import os
import signal
import sys
import traceback

# __file__ = <device-context>/runtime/conformance/runner.py
# ⚠️ 2026-12-22（与 `smoke_runtime.py` 同一次修复 · 平头哥推理验收暴露）：
#   原实现把 `_PKG_DIR`（安装目录 / 源码树根）**insert(0)** 到 sys.path 最前 ⇒ 安装目录里若有
#   旧版第三方包（如 `dataclasses 0.6`）会遮蔽标准库。现统一改为 **append**（只追加一次）：
#   安装态（`python3 -m runtime.conformance.runner`）包本就在 sys.path 上，这里只是补 `_HERE`
#   以便 `importlib.import_module("<cases>")` 仍可用；源码脚本态（`python3 runner.py`）靠追加
#   包根来 `import runtime`，标准库优先级不变。
_HERE = os.path.dirname(os.path.abspath(__file__))          # runtime/conformance
_RUNTIME_DIR = os.path.dirname(_HERE)                        # runtime
_PKG_DIR = os.path.dirname(_RUNTIME_DIR)                     # device-context（包根）
# 共享资产目录（errors / device_state / recovery 等），避免用例导入依赖后端加载顺序
_ASSETS_DIR = _HERE  # 资产已随 prototype 自包含（errors/recovery/device_state/npu_events）
for _p in (_HERE, _PKG_DIR, _ASSETS_DIR if os.path.isdir(_ASSETS_DIR) else None):
    if _p and _p not in sys.path:
        sys.path.append(_p)


class CaseTimeout(Exception):
    pass


def _alarm_handler(signum, frame):
    raise CaseTimeout("用例超时（120s）")


def _setup_backend(backend_name: str):
    """用统一运行时 API 组装设备抽象（替代原 runner 里直接 import 厂商扩展）。"""
    import torch

    import runtime
    from runtime.api.stream import Event as UnifiedEvent
    from runtime.api.stream import Stream as UnifiedStream

    backend = runtime.use(backend_name)          # ← 唯一与芯片相关的调用
    device = backend.device_type

    # ⚠️ 必须先**经后端**触发厂商扩展加载，再构造裸设备串。
    #    torch 只有在厂商扩展被 import 之后才认识 "npu:0" / "cuda:0" / "mlu:0"；
    #    而本方向容器明确关掉自动加载（`TORCH_DEVICE_BACKEND_AUTOLOAD=0`），
    #    `use()` 本身**不**触发加载（后端是懒加载，见各 backend 的 torch/mod 属性）。
    #    实测（2026-09-22，910C 真机）：
    #      use("ascend") 之后 hasattr(torch, "npu") is False；
    #      调一次 device_count() 之后变 True。
    #    若跳过这一步直接 torch.zeros(device="npu:0")，会抛
    #      RuntimeError: Expected one of cpu, cuda, ... : npu
    #    ⇒ conformance **整轮 ABORT**（不是某条用例失败，而是后端初始化就崩）。
    #    历史未暴露的原因：kunlun 的 device_type 是 "cuda"，属 torch 内置命名空间，无需注册。
    #    ⇒ 纪律：**凡是拿到 device_type 后要自己拼设备串的地方，都必须先经后端触碰一次设备**。
    _ = backend.device_count()

    # 预热：统一 API 走一次设备操作
    torch.zeros(1, device=f"{device}:0")

    def _sync():
        backend.synchronize(0)

    def _stream_factory():
        return UnifiedStream(backend, backend.create_stream())

    def _event_factory():
        return UnifiedEvent(backend, backend.create_event())

    def _stream_ctx(s):
        # 兼容统一 Stream 与原生流
        return s.context() if isinstance(s, UnifiedStream) else backend.stream_context(s)

    def _current_stream():
        return UnifiedStream(backend, backend.current_stream())

    env = {
        "name": f"runtime:{backend.name}",
        "ver": getattr(runtime, "__version__", "0.1.0"),
        "count": backend.device_count,
        # 后端能力查询：供用例区分「能力相关项」与「通用契约项」
        # （2026-09-14 新增：昆仑芯无厂商错误码，f1 需据此放宽断言）
        "supports": backend.supports,
    }
    return device, _sync, _event_factory, _stream_factory, _stream_ctx, _current_stream, env


def main():
    ap = argparse.ArgumentParser(description="统一运行时 conformance 测试框架（设备无关）")
    ap.add_argument("--backend", default="ascend",
                    help="运行时后端名（ascend / kunlun ...），由 registry 发现")
    ap.add_argument("--chip", default=None,
                    help="芯片标识（默认取后端名，仅用于结果标记）")
    ap.add_argument("--cases", default="cases", help="用例模块名（cases / infer_cases）")
    ap.add_argument("--out", default="conformance_result.json", help="结果 JSON 输出路径")
    args = ap.parse_args()

    try:
        (device, sync, event_cls, stream_cls,
         stream_ctx, current_stream, env) = _setup_backend(args.backend)
    except Exception as e:
        print(f"CONFORMANCE_ABORT: 后端 '{args.backend}' 初始化失败: {e}")
        return 1

    devs = env["count"]()
    if devs < 1:
        print(f"CONFORMANCE_ABORT: 无可用 {device} 设备")
        return 1

    import torch
    ctx = {
        "chip": args.chip or args.backend,
        "backend": args.backend,
        "devs": devs,
        "device": device,
        "torch": torch,
        "sync": sync,
        "event": event_cls,
        "stream": stream_cls,
        "stream_ctx": stream_ctx,
        "current_stream": current_stream,
        # 能力查询（见 _setup_backend 中说明）
        "supports": env.get("supports"),
    }

    mod = importlib.import_module(args.cases)
    cases = [(n, getattr(mod, n)) for n in dir(mod) if n.startswith("case_")]
    cases.sort()

    chip = ctx["chip"]
    print(f"=== 统一运行时 conformance: backend={args.backend}, chip={chip}, "
          f"用例数={len(cases)} ===")
    print(f"[env] {env['name']}={env['ver']} devices={devs}")

    results = {
        "runner": "runtime/conformance",
        "backend": args.backend,
        "chip": chip,
        "env": {env["name"]: env["ver"], "devices": devs},
        "cases": {},
    }

    signal.signal(signal.SIGALRM, _alarm_handler)
    passed = 0
    for name, fn in cases:
        case_name = name[len("case_"):]
        signal.alarm(120)
        try:
            ok, detail = fn(ctx)
            status = "PASS" if ok else "FAIL"
        except CaseTimeout:
            ok, status, detail = False, "TIMEOUT", "用例超时 120s"
        except Exception as e:
            ok = False
            status = "ERROR"
            detail = f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=2)}"
        finally:
            signal.alarm(0)
        if ok:
            passed += 1
        results["cases"][case_name] = {"ok": bool(ok), "status": status, "detail": str(detail)}
        print(f"  [{status:7s}] {case_name:28s} {str(detail)[:80]}")

    total = len(cases)
    print(f"\n=== 汇总: {passed}/{total} 通过 ===")
    # 2026-09-29（B1）：**用例集可自命名判据串** —— 各"腿"的判定串应能自证是哪一项
    # （同族：TRAIN_LEG_PASS / INFER_LEG_PASS / ERROR_RECOVERY_LOOP_PASS / STREAM_SEMANTICS_PASS…）。
    # 用例模块可选定义 `VERDICT_TAG`（如 "CONTRACT_INVARIANTS"）；**不定义则保持原行为**
    # ⇒ 对既有 cases / infer_cases 零影响（向后兼容）。
    _tag = str(getattr(mod, "VERDICT_TAG", "") or "CONFORMANCE").strip()
    verdict = f"{_tag}_PASS" if passed == total else f"{_tag}_FAIL"
    results["verdict"] = verdict
    results["passed"] = passed
    results["total"] = total
    print(f"结论: {verdict}")

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"结果已写入 {args.out}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
