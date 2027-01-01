# O1 · P800-A Operation

**部分达标**　52 个算子均有通过组合。728 项中 420 项不适用，308 项适用，281 项通过。27 项失败均在 FlagGems 路径，全部已分类（零未分类），本地三次诊断原生全 `passed`，团队 v3 声明原生内置零补丁。

[全量摘要](evidence/full_matrix_summary.json)按任务统计原生结果。52 个算子分别展开 7 种数据类型和两个实现库。按目录排除 420 个不适用组合后，每个库各有 154 项。全量原判为 `failed`，其中 127 对可以做同输入、同精度的双路径比较。复验脚本逐项核对通过任务的正确性、路由、设备 UUID、显存和中位时延，281 项全部一致。

| 路径 | 适用 | 通过 | 失败 |
|---|---:|---:|---:|
| 原生 PyTorch | 154 | 154 | 0 |
| FlagGems | 154 | 127 | 27 |

### 失败分布

下表“三种精度”均指 FP32、FP16、BF16。错误文本来自 XPyTorch 的 CUDA 兼容接口，按原始阶段记录；`FlagPerf 2bd521ff` 新增昆仑芯设备错误分类钩子（不改变 `failed` 判定），将 18 项设备错误全部精确归类为 `vendor-device-error`，`unclassified` 降为 0。

| 阶段 | 算子及精度 | 项数 | 原生诊断分类 |
|---|---|---:|---|
| 正确性 | `ge`、`gt`、`le`、`lt` 的 FP16（4 项布尔不等）；`addmm` 三种精度与 `mm`、`mv` 的 FP32（5 项浮点超差） | 9 | `numerical-mismatch: original tolerance exceeded` |
| 探测 | `argmax`、`cross_entropy_loss` 三种精度 | 6 | `vendor-device-error: XPU kernel launch failure (cudaErrorLaunchFailure); inspect phase logs` |
| 探测 | `softmax` 三种精度 | 3 | `vendor-device-error: XPU kernel invalid device function (cudaErrorInvalidDeviceFunction); inspect phase logs` |
| 计时 | `log_softmax`、`native_dropout`、`native_group_norm` 三种精度 | 9 | `vendor-device-error: XPU kernel invalid device function (cudaErrorInvalidDeviceFunction); inspect phase logs` |

完整错误在 `runs/full-matrix/operation-14c4f8a05cd9/summary.json` 中，按 `case`、`dtype` 和 `oplib` 定位。在同一团队算子 v3 镜像中绕开 FlagPerf、直接调用 PyTorch 与 `flag_gems.enable()` 对同一批输入复测时，原生路径 27/27 全部通过，FlagGems 路径 27/27 全部复现相同失败（其中 12 项设备错误已收敛至挂载 FlagGems 昆仑芯后端 `copy.py:107` 对非连续源张量的 `CompositeExplicitAutograd` 重分派）。上述 27 项失败属于团队算子栈（FlagGems / XPyTorch）自身问题，并非 FlagPerf 缺陷；相关底层归因复现材料不随本交付包分发。

### 代表样本、时间线与重放

8 个代表算子覆盖 5 种精度。双路径共 16 项，通过 14 项，6 对可比。仅 FP32 的 FlagGems `argmax` 和 `cross_entropy_loss` 探测失败，导致 `rep-fp32.tasks` 检查未通过。另采集 FP32 `abs`、FP16 `bmm` 的双路径时间线，4 份均为 `measured`，每份 5 个设备内核和 5 次正时长调用。单次报告重绘通过，缺少 Docker 镜像身份的本地跨次合并及执行模式冲突的重放均被拒绝。

对 FP32 FlagGems `abs` 执行离线诊断（`diag-offline`，10 项检查）和同模式重放（`diag-replay`，14 项检查），参考复现、设备正确性及路由均通过；负例（`diag-negative`，12 项检查）取自全量 `addmm` FP32，保留正确性失败。`FlagPerf 2bd521ff` 修复了 `--execution local` 下的 `runtime` 诊断记录与重放上下文传递，三次诊断均以 `execution_status=completed`、`status=passed` 原生通过。宿主设备、镜像核验单独见 `identity.json`、`device.json`、`strict.log` 和 `environment.json`。

团队镜像中的 Git 2.34.1 在临时容器内仅为本次副本设置 Git 信任路径并逐次核对提交。`FlagPerf 2bd521ff` 已原生内置团队 v3 的三份 Base 声明和一份 Operation 声明（`p800-xpytorch29-v3`），验收过程只读校验声明哈希（`patched=false`，无 `environment.patch`），挂载与固化组件检查见 `origins/`。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/operation-kunlunxin/run.sh --full-matrix
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| runtime | kunlun-operator-runtime/v3/env/v0 | 5 → /dev/xpu7 → 0000:9c:00.0 | 2026-12-30T21:36:19+08:00 至 2026-12-30T22:25:33+08:00 |

本格修复已通过 [PR #26](https://github.com/FlagRT/FlagPerf/pull/26) 合入 [FlagPerf dev-1.0@40c52e9b](https://github.com/FlagRT/FlagPerf/tree/40c52e9be5676d42d5cb1bb57bba4b48a88bed0b)（Tag [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)）；真机执行锚定其直接祖先 `2bd521ff`（与 `v0.3.2` 零功能代码差异），完整版本锁定见[固定版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **53/54** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| runtime | `rep-fp32.sealed` | 通过 |
| runtime | `rep-fp32.coverage` | 通过 |
| runtime | `rep-fp32.compat` | 通过 |
| runtime | `rep-fp32.identity` | 通过 |
| runtime | `rep-fp32.tasks` | 未通过 |
| runtime | `rep-bf16.sealed` | 通过 |
| runtime | `rep-bf16.coverage` | 通过 |
| runtime | `rep-bf16.compat` | 通过 |
| runtime | `rep-bf16.identity` | 通过 |
| runtime | `rep-bf16.tasks` | 通过 |
| runtime | `rep-fp16.sealed` | 通过 |
| runtime | `rep-fp16.coverage` | 通过 |
| runtime | `rep-fp16.compat` | 通过 |
| runtime | `rep-fp16.identity` | 通过 |
| runtime | `rep-fp16.tasks` | 通过 |
| runtime | `rep-int32.sealed` | 通过 |
| runtime | `rep-int32.coverage` | 通过 |
| runtime | `rep-int32.compat` | 通过 |
| runtime | `rep-int32.identity` | 通过 |
| runtime | `rep-int32.tasks` | 通过 |
| runtime | `rep-int64.sealed` | 通过 |
| runtime | `rep-int64.coverage` | 通过 |
| runtime | `rep-int64.compat` | 通过 |
| runtime | `rep-int64.identity` | 通过 |
| runtime | `rep-int64.tasks` | 通过 |
| runtime | `prof-abs.sealed` | 通过 |
| runtime | `prof-abs.coverage` | 通过 |
| runtime | `prof-abs.compat` | 通过 |
| runtime | `prof-abs.identity` | 通过 |
| runtime | `prof-abs.tasks` | 通过 |
| runtime | `prof-abs.timeline` | 通过 |
| runtime | `prof-bmm.sealed` | 通过 |
| runtime | `prof-bmm.coverage` | 通过 |
| runtime | `prof-bmm.compat` | 通过 |
| runtime | `prof-bmm.identity` | 通过 |
| runtime | `prof-bmm.tasks` | 通过 |
| runtime | `prof-bmm.timeline` | 通过 |
| runtime | `rebuild` | 通过 |
| runtime | `merge-guard` | 通过 |
| runtime | `diag-offline` | 通过 |
| runtime | `replay-guard` | 通过 |
| runtime | `diag-replay` | 通过 |
| runtime | `reference` | 通过 |
| runtime | `device-replay` | 通过 |
| runtime | `full-matrix.sealed` | 通过 |
| runtime | `full-matrix.coverage` | 通过 |
| runtime | `full-matrix.compat` | 通过 |
| runtime | `full-matrix.identity` | 通过 |
| runtime | `full-matrix.size` | 通过 |
| runtime | `full-matrix.counts` | 通过 |
| runtime | `full-matrix.verified` | 通过 |
| runtime | `diag-negative` | 通过 |
| runtime | `environment` | 通过 |
| runtime | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/operation-kunlunxin/runtime/` 下的 `environment.json`、`origins/imports-baked-only.json`、`origins/imports.json`、`check-compat.log`、`device.json`、`device.log`、`catalog.log`、`operation-matrix.json`、`operation-results.json` 及 `runs/full-matrix/operation-14c4f8a05cd9/`。

本次原始记录保存在 `P800-A:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/operation-kunlunxin-xnxy6m97/`。

## 适用范围

团队 GEMM 兼容模式沿用 K-5 数值限制。FlagGems 路径的 27 项失败（9 项数值/布尔超差、6 项 `cudaErrorLaunchFailure`、12 项 `cudaErrorInvalidDeviceFunction`）均已确认源于团队算子栈（FlagGems / XPyTorch），非 FlagPerf 问题；原生 PyTorch 路径 154/154 全通。复验时先核对固定声明、组件来源和设备 UUID，再用相同输入与容差重跑代表样本与全矩阵。
