# 证据清单 · 冒烟入口 sys.path 前插修复（2026-12-22）

对应报告：`../../docs/SMOKE_ENTRY_IMPORT_FIX_20261222.md`

| 文件 | 内容 |
|---|---|
| `ab_a_v040_shadow_dataclasses.log` | **A 臂**：已发布 v0.4.0 wheel 原样解包目录 + 同目录 3 行旧 `dataclasses.py`（`from typing import _ClassVar`），`python3 /tmp/t_inst/runtime/smoke_runtime.py` → `ImportError: cannot import name '_ClassVar' from 'typing'`，rc=1 |
| `ab_b_fixed_shadow_dataclasses.log` | **B 臂**：修复后 `runtime/`（发包仓 main = 协作仓 prototype/runtime）+ 同条件旧 `dataclasses.py`，同一命令 → `=== 结果: 28 通过 / 0 失败 ===`，rc=0 |
| `verify_checks_20261222.log` | C1–C4（源码脚本 / 源码 -m / 发包仓脚本 / 发包仓 -m，各 28/0 rc=0）；D1–D2（修复后安装布局与源码树各入口 `--help`）；E1 `selfcheck_root_resolution` → `ROOT_RESOLUTION_PASS`；E2 `model_path_parity_check` → 23/0/0；F1 残留 `insert(0, …)` 8 处（backend/base 对 `_CONFORMANCE_DIR`，报告 §3 说明未动） |

## 环境与可比性

- 主机：macOS（`Python 3.13.12`，本机无 GPU / torch）；**模拟复现**，非 PPU 真机复跑。
- 模拟条件：把 `dataclasses.py` 换成 `from typing import _ClassVar`（与 PPU 报告的 `dataclasses 0.6` 同族错误：标准库 `dataclasses` 被旧包遮蔽后在 `typing._ClassVar` 处报错）。
- A 臂所用旧代码 = 2026-12-22 从 GitHub Release `runtime-v0.4.0` 下载的 `flagos_device_context-0.4.0-py3-none-any.whl`（34 个条目，`runtime/smoke_runtime.py` 第 22 行为 `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`）。
- B 臂所用新代码 = 本仓 `prototype/runtime/`（与发包仓 `main` 逐字同源，仅 `__init__.py` 注释行与历史证据 JSON 差异）。
