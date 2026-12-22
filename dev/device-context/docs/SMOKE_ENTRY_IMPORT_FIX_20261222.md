# 冒烟入口 `sys.path` 前插修复（安装版被旧 `dataclasses 0.6` 遮蔽 · 2026-12-22）

> 来源：平头哥（PPU）推理验收反馈。起草 / 修复 / 复现：Kistich（hliu553）。目标版本：**v0.5.0（未发版）**；已发布的 **v0.4.0 wheel 仍含旧逻辑**。
> 影响面：装到同一目录且目录内带旧版第三方 `dataclasses`（如 0.6）时，安装版冒烟在进入用例前即崩。

## 0 结论（一行）

- **修复**：`runtime/smoke_runtime.py` 删掉 `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`；安装态改为**包内相对导入**（完全不碰 `sys.path`）；源码树「当脚本直接跑」的兼容路径只做 `sys.path.append(父目录)` + `__package__="runtime"`。
- **同批检查 6 个入口**（`conformance/runner.py`、`demos/demo_unified.py`、`proto/proto_infer_{serve,leg}.py`、`proto/proto_train_leg.py`、`proto/proto_error_recovery_loop.py`）：把 `insert(0, …)` 全部改为 **`append`（仅缺失时）**；demo 的 `from runtime.api.errors import …` 改为 `from ..api.errors import …`。
- **残留 8 处**（5 个 backend + `base.py:890` 对 `runtime/conformance` 目录的 `insert(0)`）**未动**，理由见 §3（非入口；目录内无标准库同名模块；扁平导入是共享同一状态机实例的既定契约）。

## 1 现场与根因

- 现场（转述）：设备上下文**安装版**的冒烟入口把**整个安装目录**放到 Python 搜索路径最前，同一安装目录里的旧版第三方 **`dataclasses 0.6`** 抢先被加载，冒烟在进入用例前报 `typing._ClassVar`。
- 代码定位：v0.4.0 wheel 内 `runtime/smoke_runtime.py` 第 22 行（随后第 24 行 `import runtime`）

```python
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime
```

  `parents[1]` = 安装根（wheel 解包目录 / site-packages）。随后 `import runtime` → `runtime/__init__.py` → `runtime/api/errors.py:14` 的 `from dataclasses import dataclass, field` 走的就是 `sys.path` 最前面的安装根。
- 机理：Python 3.7+ 的标准库自带 `dataclasses`，但 `sys.path.insert(0, 安装根)` 把安装根排在标准库之前 ⇒ 安装根下的 `dataclasses.py`（旧版 0.6 backport）先命中；其内部 `from typing import _ClassVar` 在 Python 3.13 已不存在，于是报 `ImportError: cannot import name '_ClassVar' from 'typing'`。

## 2 修复（`runtime/smoke_runtime.py`）

```python
if __package__ in (None, ""):                # 仅直接以脚本运行（__main__）时进入
    _pkg_parent = str(Path(__file__).resolve().parents[1])
    if _pkg_parent not in sys.path:
        sys.path.append(_pkg_parent)         # append，不是 insert(0)：标准库优先不被顶掉
    __package__ = "runtime"

import runtime  # noqa: E402
from .api.errors import ErrorCategory, FlagosError  # noqa: E402
from .backends.base import RuntimeBackend  # noqa: E402
from .backends.registry import BackendNotFound, available, clear, use  # noqa: E402
```

（文件内第 257 行 `from runtime.backends.registry import _KNOWN_BACKENDS` 也改为 `from .backends.registry import _KNOWN_BACKENDS`。）

**源码调用兼容性**（三种方式都实测 28 通过 / 0 失败）：

| 调用方式 | 路径 | 结果 |
|---|---|---|
| 源码树脚本（老用法） | `python3 prototype/runtime/smoke_runtime.py`（协作仓） / `python3 runtime/smoke_runtime.py`（发包仓） | 28/0，rc=0 |
| 源码树 `-m` | `PYTHONPATH=prototype python3 -m runtime.smoke_runtime` | 28/0，rc=0 |
| 发包仓 `-m` | `python3 -m runtime.smoke_runtime` | 28/0，rc=0 |

⚠️ 边界说明：若**把安装目录当 CWD** 再 `python3 -m runtime.smoke_runtime`，Python 自己会把 `''`（=CWD）放在 `sys.path[0]`，仍会命中同目录的旧包——**与入口代码无关**（命令本身就不该在安装目录内跑）；应使用普通目录 `-m`，或直接 `python3 <安装目录>/runtime/smoke_runtime.py`。

## 3 其他入口检查（全表）

扫描范围：wheel 内全部可执行 .py（除 `__init__.py` / 后端子模块）里的 `sys.path.insert/append`。**除下面 §3 表最后一行外，已无指向「包根 / 安装目录」的 `insert(0)`**。

| 入口（wheel 内路径） | 原逻辑 | 处置 |
|---|---|---|
| `runtime/smoke_runtime.py` | `sys.path.insert(0, parents[1])` | **改包内相对导入**；脚本态仅 `append` 父目录（见 §2） |
| `runtime/conformance/runner.py` | `insert(0, _HERE)` + `insert(0, _PKG_DIR)` + `insert(0, _ASSETS_DIR)` | 3 者改 `append`（仅未存在时）；保留 `_HERE` 以便 `importlib.import_module("<cases>")` 仍解析到 `cases.py`/`infer_cases.py` |
| `runtime/demos/demo_unified.py` | `sys.path.insert(0, DC_ROOT or parents[2])` | 改 `if __package__ in (None, "")` 守卫 + `append`（`DC_ROOT` 行为保留）；`from ..api.errors import ErrorCategory` |
| `runtime/proto/proto_infer_serve.py` | `insert(0, _HERE)` + `insert(0, _RUNTIME_DIR)` + `insert(0, _PKG_DIR)` | 3 者改 `append` |
| `runtime/proto/proto_infer_leg.py` | `insert(0, ROOT)`（`DC_ROOT`/包根）+ `insert(0, _HERE)` | 改 `append`；`from model_path import …` 保留（静态守卫要求，见下） |
| `runtime/proto/proto_train_leg.py` | `insert(0, _HERE)` + `insert(0, ROOT)` | 改 `append` |
| `runtime/proto/proto_error_recovery_loop.py` | `insert(0, _HERE)` + `insert(0, _RUNTIME_DIR)` + `insert(0, _PKG_DIR)` | 3 者改 `append` |
| `runtime/backends/{ascend,kunlun,cambricon,ppu,biren}/backend.py`（7 处）+ `runtime/backends/base.py:890` | `sys.path.insert(0, _CONFORMANCE_DIR)`（8 处，**保留**） | **未动**：① 非入口，是库内按需加载；② `runtime/conformance` 目录内只有 `cases / contract_invariants / device_state / errors / infer_cases / npu_events / recovery / runner`，**无标准库同名模块**，不会复现 dataclasses 遮蔽；③ 这些是**扁平名导入**（`import errors` / `import device_state` / `import recovery`），项目已登记契约要求**共享同一 `sys.modules` 实例**（两份状态机会各说各话，审计台账第 23 条），改 `append` 反而可能被调用方 CWD 的同名模块抢先；要彻底移除需整组改包路径 + 5 家回归，另立条目 |

补充：`runtime/conformance/device_state.py` / `errors.py` 顶部 docstring 里出现 `import sys; sys.path.insert(0, "<prototype>/runtime/conformance")` 只是**给读者的用法示例**，不是可执行代码。

## 4 A/B 实证（本地模拟「安装目录 + 旧 `dataclasses.py`」）

做法：把 `dataclasses.py` 换成 `from typing import _ClassVar` 的 3 行文件（与现场同族报错），放在安装根；A 臂用 **已发布 v0.4.0 wheel 原样解包**，B 臂用**修复后的 runtime/**，同一命令 `python3 <根>/runtime/smoke_runtime.py`。

| 臂 | 代码 | 结果（rc） |
|---|---|---|
| **A** | v0.4.0 wheel 原样 | ❌ `ImportError: cannot import name '_ClassVar' from 'typing'`（经 `/tmp/t_inst/runtime/api/errors.py:14 → dataclasses.py`），**rc=1** |
| **B** | 修复后（v0.5.0 待发） | ✅ `=== 结果: 28 通过 / 0 失败 ===`，**rc=0** |

- 证据原文：`probes/smoke_entry_import_fix_20261222_out/ab_a_v040_shadow_dataclasses.log`（20 行）、`ab_b_fixed_shadow_dataclasses.log`（53 行）。
- 其他入口在「修复后安装布局 + 旧 dataclasses」下 `--help` 均正常：`runner.py` / `demo_unified.py` / `proto_infer_serve.py` / `proto_error_recovery_loop.py`（见 `verify_checks_20261222.log` D1 段）。
- **可比性边界**：本轮是 macOS + Python 3.13.12 的**模拟复现**（用 3 行旧包顶替 `dataclasses 0.6`，验证路径优先级机理），**不是 PPU 真机复跑**；真机上换新 wheel 后仍应再跑一次冒烟确认。

## 5 回归与校验

| 检查 | 结果 |
|---|---|
| 改动文件 AST 语法 | 7/7 `AST_OK`（smoke · runner · demo · proto×4） |
| `prototype/probes/selfcheck_root_resolution.py` | **`verdict = ROOT_RESOLUTION_PASS`**（0 FAIL；`demo_unified.py`/`proto_train_leg.py` 落入「仅依赖 DC_ROOT」信息项，属预期） |
| `prototype/scripts/model_path_parity_check.py --proto prototype` | **23 通过 / 0 失败 / 0 跳过**（`from model_path import …` 契约未破） |
| smoke 4 种调用（源码脚本 / 源码 `-m` / 发包仓脚本 / 发包仓 `-m`） | 全 28/0，rc=0 |
| 残留 `sys.path.insert(0, …)` 扫描 | 仅剩 8 处 backend/base 的 `_CONFORMANCE_DIR`（已在上表登记未动） |

完整日志：`probes/smoke_entry_import_fix_20261222_out/verify_checks_20261222.log`（45 行）。

## 6 变更文件（两处同源）

- 协作仓 `dev/device-context/prototype/runtime/`：`smoke_runtime.py`、`conformance/runner.py`、`demos/demo_unified.py`、`proto/proto_infer_serve.py`、`proto/proto_infer_leg.py`、`proto/proto_train_leg.py`、`proto/proto_error_recovery_loop.py`
- 发包仓 `flagos-device-context`（`main`）`runtime/`：同上 7 个文件（与协作仓逐字同源）+ `README.md` 领先说明补一条
- 新增证据：`dev/device-context/probes/smoke_entry_import_fix_20261222_out/`（3 份日志 + `MANIFEST.md`）

## 7 复现命令

```bash
# A 臂（旧 wheel + 模拟旧 dataclasses）
unzip -q flagos_device_context-0.4.0-py3-none-any.whl -d /tmp/t_inst
printf 'from typing import _ClassVar\n' > /tmp/t_inst/dataclasses.py
python3 /tmp/t_inst/runtime/smoke_runtime.py        # 预期 ImportError（rc=1）

# B 臂（修复后）
cp -R <repo>/runtime /tmp/t_inst_fixed/runtime
printf 'from typing import _ClassVar\n' > /tmp/t_inst_fixed/dataclasses.py
python3 /tmp/t_inst_fixed/runtime/smoke_runtime.py  # 预期 28 通过 / 0 失败（rc=0）

# 源码树兼容 + 静态检查
python3 prototype/runtime/smoke_runtime.py
PYTHONPATH=prototype python3 -m runtime.smoke_runtime
python3 prototype/probes/selfcheck_root_resolution.py | tail -2
```
