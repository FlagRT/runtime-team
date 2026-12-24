#!/usr/bin/env python3
"""句柄扩展字段探针（离线 · 无设备）：HANDLE_EXT_KEYS 的透传、缺省与值域校验。

背景：联合冻结文件（`docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md`）新增两个
申请参数（用途标签 / 所属流）；枚举登记 `docs/HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml`
v2 → Accepted 2026-12-16。落地形态见登记文件 device_answers.handle_struct_landing：
  - 不并入 `MEMORY_HANDLE_KEYS`（五公共字段一字不改）；新增独立常量
    `HANDLE_EXT_KEYS = ("usage_label", "owning_stream")`；
  - `allocate(size_bytes, ordinal=0, *, usage_label=0, owning_stream=0)` 纯透传；
  - 本层只校验 int 类型 + 值域（usage_label ∈ [0,127]；owning_stream ∈ {-1} ∪ [0,+∞)），
    **不校验枚举语义**（未知 id 由池报错）。

本探针用一个最小假后端（复用 smoke_runtime.MockBackend）走公开 API，
无需任何设备即可运行；判据：

  P1 常量导出：`HANDLE_EXT_KEYS == ("usage_label","owning_stream")` 且在 `__all__`；
              与 `MEMORY_HANDLE_KEYS` 不相交（不并入五公共字段）
  P2 缺省值：`allocate(4096)` 的句柄携带两扩展键，均为 0；
              五公共字段仍是 `MEMORY_HANDLE_KEYS` 超集；无厂商指针类字段
  P3 透传：显式 `usage_label=2, owning_stream=7` 原样回读（不解释、不改写）
  P4 值域负向：usage_label ∈ {-1, 128, "1", True, 1.0}、owning_stream ∈ {-2, "0", False, 1.5}
              ⇒ ValueError（参数类错误不落到厂商层）
  P5 干净失败：负向调用不改变在世句柄数；成对分配/释放在世数回到基线

用法（原型根 `prototype/` 下）：
    python3 probes/probe_handle_ext_keys.py
出口：`HANDLE_EXT_PROBE_PASS n/n`（rc=0）或 `HANDLE_EXT_PROBE_FAIL n/m`（rc=1）。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import runtime  # noqa: E402
from runtime.smoke_runtime import MockBackend  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")


class _MemStubBackend(MockBackend):
    """最小假后端：只多了 memory_alloc 能力与一对假 raw 分配/释放（字节串，不碰设备）。"""

    name = "memstub"
    _capabilities = set(MockBackend._capabilities) | {"memory_alloc"}

    def _alloc_raw(self, size_bytes, ordinal):
        return bytearray(size_bytes)

    def _free_raw(self, ptr, handle):
        return None


def main():
    print("== 句柄扩展字段探针（离线 · 假后端）==")
    rt = runtime

    # P1 常量导出
    ext = tuple(getattr(rt, "HANDLE_EXT_KEYS", ()) or ())
    mem = set(getattr(rt, "MEMORY_HANDLE_KEYS", ()) or ())
    p1 = (ext == ("usage_label", "owning_stream")
          and ext != () and "HANDLE_EXT_KEYS" in set(getattr(rt, "__all__", ()) or ())
          and not (set(ext) & mem))
    check("P1 常量导出 + 与 MEMORY_HANDLE_KEYS 不相交", p1,
          f"HANDLE_EXT_KEYS={ext} ｜ MEMORY_HANDLE_KEYS={sorted(mem)}")

    bk = _MemStubBackend()
    rt.register(bk, make_current=True)

    # P2 缺省值
    h0 = rt.allocate(4096)
    p2 = (isinstance(h0, dict) and mem <= set(h0)
          and all(k in h0 for k in ext)
          and h0.get("usage_label") == 0 and h0.get("owning_stream") == 0
          and not [k for k in h0 if ("ptr" in k.lower() or "native" in k.lower())])
    check("P2 缺省句柄携两扩展键（均为 0）+ 五键 + 无厂商指针", p2,
          f"keys={sorted(h0) if isinstance(h0, dict) else h0!r}")
    rt.free(h0)

    # P3 透传
    base = rt.memory_handle_count()
    h1 = rt.allocate(4096, usage_label=2, owning_stream=7)
    p3 = (h1.get("usage_label") == 2 and h1.get("owning_stream") == 7
          and rt.memory_handle_count() == base + 1)
    check("P3 显式 usage_label=2 / owning_stream=7 原样透传", p3,
          f"usage_label={h1.get('usage_label')} owning_stream={h1.get('owning_stream')}")
    rt.free(h1)
    p5a = rt.memory_handle_count() == base

    # P4 值域负向（不得静默通过、不得落到厂商层）
    bad = []
    cases = ([("usage_label", v) for v in (-1, 128, "1", True, 1.0)]
             + [("owning_stream", v) for v in (-2, "0", False, 1.5)])
    for kw, v in cases:
        try:
            h = rt.allocate(4096, **{kw: v})
            rt.free(h)                       # 竟然通过 ⇒ 释放掉再记 FAIL
            bad.append(f"{kw}={v!r} 未报错")
        except ValueError:
            pass
        except BaseException as e:           # noqa: BLE001
            bad.append(f"{kw}={v!r} → {type(e).__name__}（非契约级 ValueError）")
    check("P4 值域越界/类型错 ⇒ ValueError（9 例）", not bad,
          "; ".join(bad) if bad else "9 例全部 ValueError")

    # P5 干净失败
    after = rt.memory_handle_count()
    check("P5 负向调用不泄漏句柄（在世数回到基线）", after == base and p5a,
          f"基线 {base} → 负向后 {after}")

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    verdict = "PASS" if passed == total else "FAIL"
    print(f"HANDLE_EXT_PROBE_{verdict} {passed}/{total}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
