# 昇腾 910C Operation（8 代表算子双路径 + msprof/MSTX 时间线 + 离线诊断 + 52 算子全矩阵）验收记录

**达标，8/8 项通过。** 在团队锁定训练/通信基座环境（`ascend-train-comm/v4/env/v0`，镜像 ID `9d3b597d60b6`，内置 `Torch-FL 0.1.0@162582d6`、`FlagGems@f7ae8e6b`、`FlagTree 3.5.1@15ec1a6c`、`msprof`、`mstx` 及 4 项团队固化组件）的 910C 单 die（物理 die 0）上，以最新锁定提交 `FlagPerf dev-1.0@840971be`（[PR #22](https://github.com/FlagRT/FlagPerf/pull/22)，合入 `018e644b`：为 `operation/runtime/` 补建 `__init__.py` 常规包声明及防 PEP-420 遮蔽回归测试；锁定 `v4` 镜像零 NPU、零 shim、零 `PYTHONPATH` 离线 `operation/tests` 223/223 全绿）**原生零垫片、零 `PYTHONPATH` 覆写**完成双层验收：

1. **默认一键代表算子闭环（T01–T08）**：52 项目录清单核验、8 项代表算子跨 5 种数据类型（`FP32`/`BF16`/`FP16`/`INT32`/`INT64`）× 双路径（`nativetorch` + `flaggems`，共 16 任务 16/16 通过、8/8 同次可比配对、全部完成独立分配器显存窗口实测与零测量回退）、`abs`/`bmm` 双路径独立设备时间线 Profiling（`--profiling timeline`，`msprof` + `MSTX` 4/4 `measured`，真实捕获 5/5 硬件核函数调用）、单次封存 `report` 重绘、跨 run 本地合并身份门禁负例拦截、离线公共诊断 `diagnose`（9 项检查 `execution_status=completed`）、封存输入确定性参考重算（`reference-check` `passed`）及已知依赖阻塞负例（`isnan FP32 nativetorch` → `dependency-blocked` + 离线诊断 8 项检查）。
2. **全量 52 算子覆盖矩阵（`--full-matrix`）**：同一锁定容器内单次跑完 **52 算子 × 7 数据类型 × 双路径 × `smoke` 共 728 项任务（308 适用组合 + 420 不适用组合，耗时 3,009.74 s）**。**52/52 个算子均至少有一个通过组合**；308 适用组合实测 **`280 passed`（90.9%）、`21 blocked`、`5 failed`、`2 partial`**，较 FlagPerf 历史 `0.2.0` 镜像（`277 passed / 24 blocked / 5 failed / 2 partial`）**净增 3 项通过**（`mm` FP32/FP16/BF16 `flaggems` 全部由 `SPLIT_K` 阻塞转为通过），且 `flaggems` 全路径 **139 通过、0 数值失败**。

**PR #22 原生修复验证**：`v4/env/v0` 镜像内固化的 `flagos-device-context 0.4.0` 仍完好保留于 `/usr/local/python3.11.15/lib/python3.11/site-packages/runtime/__init__.py`（T03 `check_env.py` 实测确认）。得益于 `FlagPerf@840971be` 新增 `operation/runtime/__init__.py` 常规包声明，容器内直接执行 `python3 /workspace/FlagPerf/operation/run.py` 与 `worker.py` 在**无外部 shim、无 `PYTHONPATH` 覆写**条件下原生正确解析 `FlagPerf/operation/runtime`，完全遵守团队基座发版说明“保持固化包来源”的约束。

[机器摘要](evidence/summary.json) · [52 算子全矩阵摘要](evidence/full_matrix_summary.json) · [版本锁](../../delivery/ascend910c-base-toolkit-op-r4/versions.json) · [环境准备](env/README.md) · [跨模块对照](../../delivery/ascend910c-base-toolkit-op-r4/COMPARISON.md) · [已知限制](../../delivery/ascend910c-base-toolkit-op-r4/LIMITATIONS.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 节点、Docker Compose v2、Git、tar、npu-smi、Python 3.9+（含 PyYAML，本批实测宿主机为 3.12.16）、团队锁定训练/通信镜像 `ascend-train-comm/v4/env/v0`、基线仓、FlagPerf 仓、`FlagCX@62fe6153` 与 2 枚空闲 die（遵循 `v4/env/v0` compose 模板双 die 参数，算子执行仅可见单 die 0）。按[环境说明](env/README.md)准备后执行：

```bash
# 默认代表算子 + 时间线 + 离线诊断/参考重算闭环（约 10–11 分钟）
bash dev/performance/cases/operation-ascend910c/run.sh

# 附加 52 算子 × 7 数据类型 × 双路径全矩阵（约 60 分钟，308 适用组合）
bash dev/performance/cases/operation-ascend910c/run.sh --full-matrix
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。默认复验仅将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批全矩阵归档结果。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定源码 `840971be` 导出、团队基线文件校验值、`FlagCX@62fe6153` 与镜像 ID 匹配；官方 `operation/run.py list`（52 项）与 `--dry-run` 静态计划在零 `PYTHONPATH` 下通过 | 通过 |
| T02 | `baseline.py check` 启动前后双核对通过、团队容器 `v4/env/v0` 达到 `running healthy` 且运行镜像一致 | 通过 |
| T03 | 容器内 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 激活 Torch-FL（`PrivateUse1 = flagos`），确认 `flagos-device-context 0.4.0` 原包完好且 `operation/run.py` 零 shim / 零 `PYTHONPATH` 原生解析 `operation/runtime/__init__.py`，核验 `msprof`、`mstx` 与 4 项固化组件版本 | 通过 |
| T04 | 8 项代表算子（`abs`/`argmax`/`cross_entropy_loss` FP32、`add`/`layer_norm` BF16、`bmm` FP16、`bitwise_and` INT32、`all` INT64）× `both` 共 16 任务全部 `passed`、正确性/路由通过、显存 `measured`、零测量回退且 8/8 配对 `comparable` | 通过 |
| T05 | `abs`（FP32）与 `bmm`（FP16）双路径 `--profiling timeline`（`msprof` + `MSTX`）4/4 `measured`，真实捕获 CANN HostToDevice 关联的 5/5 NPU 核函数调用与并集耗时 | 通过 |
| T06 | 单次封存 `report` 重绘通过；跨 run 本地合并负例被身份门禁拦截（`aggregation requires recorded Docker image identity`）；`abs/FP32/flaggems` 离线 `diagnose`（`execution_status=completed`，9 项检查）与 `worker.py --phase reference-check`（`reference_reproduced=true`）通过 | 通过 |
| T07 | 已知依赖阻塞负例（`isnan FP32 nativetorch`）准确判定 `blocked`（`dependency-blocked: selected Torch-FL dispatch has no registered backend`）并完成离线 `diagnose`（8 项检查 + `report.md`） | 通过 |
| T08 | 容器移除，die 0/1 无残留进程，AI Core 归零且 HBM 回落至启动前基线 | 通过 |

环境为 `ascend-train-comm/v4/env/v0`（镜像 ID `9d3b597d60b6`），Python 3.11.15、torch 2.10.0+cpu、torch_fl 0.1.0、flag_gems `0.0.0+f7ae8e6b934a`、flagtree `0.6.0+ascend.git15ec1a6c`、triton 3.5.1、`msprof`（`/usr/local/Ascend/cann-9.0.0/bin/msprof`）、`mstx`；产品代码锁定为 `FlagPerf dev-1.0@840971be`（PR #22）。

## 实测数据与核心机制发现

### 1. 8 项代表算子双路径实测明细（`smoke` 负载，16/16 通过，8/8 同次 `comparable`）

| 算子 | 数据类型 | `nativetorch` 主机中位 | `flaggems` 主机中位 | 主机倍率（native/gems） | 显存峰值（native / gems） | 正确性 / 路由 / 回退 |
|---|---|---:|---:|---:|---:|---|
| `abs` | FP32 | 29.02 us | 171.06 us | 0.17× | 131,072 / 131,072 B | `passed / passed / 0` |
| `argmax` | FP32 | 43.63 us | 119.16 us | 0.37× | 104,960 / 103,936 B | `passed / passed / 0` |
| `cross_entropy_loss` | FP32 | 589.01 us | 1,208.80 us | 0.49× | 6,656 / 6,144 B | `passed / passed / 0` |
| `add` | BF16 | 23.08 us | 184.35 us | 0.13× | 98,304 / 98,304 B | `passed / passed / 0` |
| `layer_norm` | BF16 | 124.49 us | 206.24 us | 0.60× | 6,656 / 5,120 B | `passed / passed / 0` |
| `bmm` | FP16 | 25.44 us | 107.59 us | 0.24× | 196,608 / 196,608 B | `passed / passed / 0` |
| `bitwise_and` | INT32 | 22.23 us | 176.23 us | 0.13× | 196,608 / 196,608 B | `passed / passed / 0` |
| `all` | INT64 | 49.89 us | 168.83 us | 0.30× | 149,504 / 132,096 B | `passed / passed / 0` |

### 2. `msprof + MSTX` 独立设备时间线：主机耗时与 NPU 核函数耗时拆分

独立 `--profiling timeline` 复放（不污染日常计时）经 CANN `HostToDevice` 关联将 MSTX 目标区间精确映射到 NPU 硬件任务：

| 算子 / 精度 | 路径 | 主机中位耗时 | 关联核函数数 | 实测 NPU 核函数名 | 设备并集耗时（中位） | 结论 |
|---|---|---:|---:|---|---:|---|
| `abs` / FP32 | `nativetorch` | 21.16 us | 5 | `aclnnAbs_AbsAiCore_Abs` | **1.52 us** | 核函数极短，主机侧占主导 |
| `abs` / FP32 | `flaggems` | 166.29 us | 5 | `abs_func_kernel_rank_1` | **2.06 us** | 设备核函数仅差 0.54 us，主要差距来自主机派发 |
| `bmm` / FP16 | `nativetorch` | 25.77 us | 5 | `aclnnBatchMatMul_BatchMatMulNd_BatchMatMulV2` | **3.98 us** | 原生 aclnn BatchMatMul |
| `bmm` / FP16 | `flaggems` | 112.76 us | 5 | `bmm_kernel` | **2.00 us** | **设备核函数比原生快 49.7%**；主机 4.4× 差距纯属 Python/Triton 启动开销 |

> **不能据此错误推断的内容**：上述 `smoke` 负载为小张量快速验证形状（如 `abs` `[1, 128, 128]`），主机提交开销占总时长的 85%–99%，因此主机倍率 `0.13×–0.60×` **不代表 FlagGems/FlagTree 生成的 NPU 核函数算力低于原生 aclnn**；恰恰相反，`bmm` FP16 的 `msprof` 设备证据显示 FlagTree 3.5.1 编译的 `bmm_kernel` 在芯片上的执行时间（`2.00 us`）仅为原生 `aclnnBatchMatMul`（`3.98 us`）的一半。这一现象与第三批 F06 推理层级对照中“设备计算并集下降 5.3%、总时延增量落入 `blank_ns`”高度一致。

### 3. 完整 52 算子 × 7 数据类型 × 双路径覆盖矩阵（`run_id: e5195c7927e6`，3,009.74 s）

本次全矩阵覆盖全部 52 个算子（总计 728 项任务 = **308 适用组合** + 420 不适用组合），**52/52 个算子均至少有一项通过**。完整逐行数据归档于 [full_matrix_summary.json](evidence/full_matrix_summary.json)。

| 统计维度 | 适用总数 | `passed` | `blocked` | `failed` | `partial` | 相对 `0.2.0` 历史基线变化 |
|---|---:|---:|---:|---:|---:|---|
| 全部路径汇总 | 308 | **280（90.9%）** | 21 | 5 | 2 | `passed` +3（277 → 280），`blocked` -3（24 → 21） |
| `nativetorch` | 154 | **141（91.6%）** | 6 | 5 | 2 | 与历史一致 |
| `flaggems` | 154 | **139（90.3%）** | 15 | **0** | **0** | **`mm` FP32/FP16/BF16 全部转通（原 `SPLIT_K` 阻塞消除）** |
| 双路径均通过配对 | 154 对 | **126 对** | — | — | — | 全部 126 对在 `smoke` 小形状下主机倍率范围 `0.07×–1.06×` |

**全部 28 项非 `passed` 适用组合分类明细（保留原始错误，零掩盖、零放宽阈值）**：

| 类别与诊断标签 | 数量 | 涉及算子 / 数据类型 / 路径 | 原因归属 |
|---|---:|---|---|
| `blocked` · `Torch-FL` 未注册后端（`backend not registered`） | 12 | `isnan`（FP32/16/BF16 `nativetorch`）、`rsub`（FP32/16/BF16 `nativetorch`）、`amax`（FP32/16/BF16 `flaggems`）、`outer`（FP32/16/BF16 `flaggems`） | `Torch-FL 0.1.0` 后端表未注册对应分发 |
| `blocked` · `FlagGems` Philox RNG 状态布局不兼容 | 6 | `dropout`（FP32/16/BF16 `flaggems`）、`native_dropout`（FP32/16/BF16 `flaggems`） | `flag_gems/utils/random_utils.py` 解包运行时 RNG 状态失败 |
| `blocked` · `FlagGems` 标量 `mul` 重载选择异常 | 3 | `mul`（FP32/16/BF16 `flaggems`） | `flag_gems/ops/mul.py` 标量重派发命中 Tensor 重载 |
| `failed` · FP32 数值误差超原容差（`numerical-mismatch`） | 5 | `addmm`、`bmm`、`linear`、`mm`、`mv`（均为 FP32 `nativetorch`） | 原生 FP32 GEMM/MV 路径超出原 CPU FP64 容差（默认未强制关闭 HF32） |
| `partial` · 路由证据不完整（正确性已通过） | 2 | `linear`（FP16/BF16 `nativetorch`） | `F.linear` 组合派发导致路由判为 `partial`，数值正确性 `passed` |

### 4. 封存报告、诊断闭环与清理核验

- **封存校验与身份门禁**：单次 `operation/run.py report --run-dir` 通过 `artifacts.json` 哈希校验并重建 `report.md`；对两份 `--execution local` 运行尝试跨 run `report --output-dir` 合并时，FlagPerf 按契约阻断并输出 `ValueError: aggregation requires recorded Docker image identity`，防止绕过镜像身份溯源。
- **离线公共诊断与参考重算**：`abs/FP32/flaggems` 离线 `diagnose` 完成 9 项封存证据检查（`execution_status = completed`、`status = partial`，因离线模式未执行 `--replay`）；使用官方 `worker.py --phase reference-check` 对封存的 `inputs.pt` 与 `reference.pt` 重算 CPU FP64 参考值，`reference_reproduced = true`、`status = passed`。已知阻塞项 `isnan/FP32/nativetorch` 准确判定 `blocked` 并产出 8 项检查的诊断报告。
- **退场清理**：容器彻底移除，die 0 HBM `3,150 -> 3,150 MiB`、die 1 HBM `2,890 -> 2,890 MiB`，进程数归零、AI Core 0%、健康状态 `OK`。

## 如何核验

1. 获取并校验第四批离线交付包 `ascend910c-base-toolkit-op-r4.tar.gz`（大小、SHA-256 与获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后查看 `reports/operation/` 下的代表算子报告、`prof-abs`/`prof-bmm` 时间线报告、离线诊断报告及 52 算子全矩阵官方 `report.md`。
2. 对照 `artifacts/operation/metrics.json`、`artifacts/operation/full_matrix_summary.json`、`artifacts/operation/catalog-list.json` 与 `artifacts/operation/device.json`，核验零 shim 校验记录、全部 16 项代表算子、4 项 `msprof` 时间线、诊断/负例记录及 308 适用组合矩阵。
3. 在 `npu1-25` 上按[环境说明](env/README.md)直接复跑 `bash dev/performance/cases/operation-ascend910c/run.sh`（或加 `--full-matrix` 复跑完整 52 算子矩阵）。节点完整原始日志位于 `npu1-25:/tmp/operation-ascend910c-20261220-211814-qsk2xlc2`，仓内仅存轻量摘要。
