# 昆仑芯 P800 阶段交付 · 2026-12-30

**9 格完成验收，8 格达标，O1 部分达标，累计通过 261/262 项检查。** 产品代码现行版本固定在 [FlagPerf dev-1.0@40c52e9b](https://github.com/FlagRT/FlagPerf/tree/40c52e9be5676d42d5cb1bb57bba4b48a88bed0b)（[PR #26](https://github.com/FlagRT/FlagPerf/pull/26)，Tag [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)，对上游 `main` 的变更见[提交比较](https://github.com/FlagRT/FlagPerf/compare/66eb17e4...40c52e9be5676d42d5cb1bb57bba4b48a88bed0b)），对应公开纯 Python 推理 wheel 为 `flagperf_inference-0.3.2-py3-none-any.whl`（SHA-256 `2da39d99…`，随离线包 `source/` 分发）。受本轮修复影响的 4 格（**F01、F02、B1、O1**）真机复验锚定其直接祖先提交 `2bd521ff`（与 `v0.3.2` 零功能代码差异，仅差 `0.3.2` 版本号与 CHANGELOG 文本）；未受影响的 **F03–F06** 与本轮未纳入重测的 **B2** 沿用 [FlagPerf dev-1.0@18fa059e](https://github.com/FlagRT/FlagPerf/tree/18fa059eee7f8463a934e4f718e56003c98c79c7) 真机证据与便携归档（`v0.3.2` 同步为 F04 补充了 `BKCL_INFERENCE=1` 离线诊断提示并通过单测）。各格对应提交详见[固定版本清单](versions.json)。

本期统一移交离线包 `kunlunxin-p800-stage-20261230.tar.gz` 及同名 `.sha256`。按[离线归档清单](../ARCHIVE.md)校验解压后，从 `index.html` 进入工作表、报告与原始证据。

| 验收格 | 节点 | 产品提交 | 结论 | 检查通过 | 真机结果 | 机器摘要 |
|---|---|---|---|---:|---|---|
| [F01 单卡推理 Profiling](../../cases/profile-kunlunxin/REPORT.md) | P800-C | `2bd521ff` | 达标 | 22/22 | 原生与组件组分别记录 9,527 和 9,695 条设备事件，均覆盖 28 层；上层归因率提升至 98.22% / 98.25%（按时长 98.72% / 98.85%），热点 `cast_te` 全部已关联；FlagGems 命中 1,527 次，FlagTree 进入 JIT 16 次。 | [摘要](../../cases/profile-kunlunxin/evidence/summary.json) |
| [F02 逐层精度](../../cases/oracle-kunlunxin/REPORT.md) | P800-C | `2bd521ff` | 达标 | 19/19 | 参考数值模式下，跨精度组配对 145/145、组件组配对 194/194 个张量，两组均配对全部 31/31 个完整层边界；两组总体与算子面板原生判定均为 `comparable` / `ok`，跨精度 104 行标为 `replay_cross_precision`。 | [摘要](../../cases/oracle-kunlunxin/evidence/summary.json) |
| [F03 停滞诊断与重放](../../cases/runtime-diagnosis-kunlunxin/REPORT.md) | P800-C | `18fa059e` | 达标 | 7/7 | 正常组 95 次请求零告警；暂停组在停滞 4.335 秒后告警，恢复进度后 2.594 秒解除，离线重放逐项一致。 | [摘要](../../cases/runtime-diagnosis-kunlunxin/evidence/summary.json) |
| [F04 双卡通信](../../cases/comm-tp2-kunlunxin/REPORT.md) | P800-A | `18fa059e` | 达标 | 13/13 | `BKCL_INFERENCE=1` 下，BKCL 与 FlagCX 各 168/168 次 AllReduce 取得双端设备计时，双 rank 与双后端输出一致。 | [摘要](../../cases/comm-tp2-kunlunxin/evidence/summary.json) |
| [F05 设备遥测](../../cases/telemetry-kunlunxin/REPORT.md) | P800-A | `18fa059e` | 达标 | 7/7 | 宿主与容器通过 UUID 关联同一张卡；采得 81 条原始计数器事件、零中断，设备与进程显存峰值均为 1,454 MiB。 | [摘要](../../cases/telemetry-kunlunxin/evidence/summary.json) |
| [F06 组件对照与算子重放](../../cases/components-replay-kunlunxin/REPORT.md) | P800-A | `18fa059e` | 达标 | 13/13 | 194 个张量与 31 个层边界全部配对，13 个调用可重放；第 9 层 softmax 两侧一致，pow 两侧存在同输入差异。 | [摘要](../../cases/components-replay-kunlunxin/evidence/summary.json) |
| [B1 Base Benchmark](../../cases/base-benchmark-kunlunxin/REPORT.md) | P800-A | `2bd521ff` | 达标 | 84/84 | 10 项适用用例测量、正确性与同窗监控全部原生 `passed` 并生成监控 SVG（含容量 0.1 s 采样与 MPI/P2P 正式窗口），5 项静态跳过；团队 v3 声明原生内置零补丁。 | [摘要](../../cases/base-benchmark-kunlunxin/evidence/summary.json) |
| [B2 厂商 Toolkit](../../cases/toolkit-kunlunxin/REPORT.md) | P800-A | `18fa059e` | 达标 | 43/43 | 12 项用例的测量、诊断与监控均通过，97 个测点各跑 5 轮（485 个目标）；101 组指标中 8 组波动超过 5%（本轮未纳入重测，沿用 `18fa059e` 真机证据）。 | [摘要](../../cases/toolkit-kunlunxin/evidence/summary.json) |
| [O1 Operation](../../cases/operation-kunlunxin/REPORT.md) | P800-A | `2bd521ff` | 部分达标 | 53/54 | 52 个算子均有通过组合，308 项适用任务通过 281 项（原生 PyTorch 154/154 全通）；本地三次诊断原生全 `passed`、18 项设备错误零未分类、团队 v3 声明零补丁；27 项失败均在团队 FlagGems 路径。 | [摘要](../../cases/operation-kunlunxin/evidence/summary.json) |

## 要点说明

- **F01 / F02 / B1 / O1 本轮 FlagPerf 自身修复闭环（已随 [PR #26](https://github.com/FlagRT/FlagPerf/pull/26) 合入 `dev-1.0@40c52e9b` / [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)，真机锚定 `2bd521ff`）**：
  - **F01**：修复 `capture_mode=final` 下 `each-window` 默认窗口偏移并补充模块作用域兜底归因，原生/组件组关联率从 `22.44%` / `22.63%` 提升至 `98.22%` / `98.25%`（按时长 `98.72%` / `98.85%`），模型 `<root>.forward` 内 28 层全部关联（热点 `cast_te` 为 `linked`）。
  - **F02**：在跨精度对照中识别已核验浮点 `aten::to.dtype` 目标精度转换与同源无操作转换来源，原生总体/算子面板由 `partial`/`partial` 提升为 `comparable`/`ok`，第 0 层 104 行标为 `replay_cross_precision`。
  - **B1**：为 P800 机内 MPI 与 P2P 正式用例补齐 `qualification` 规模（27.88 s / 30.17 s，每卡 28 / 31 条样本），对搜索型 `main_memory-capacity` 启用 0.1 s 连续采样与 ≥ 1 条有效样本门槛，10 项适用用例全部原生 `passed` 并产出监控 SVG；原生内置团队 v3 声明，彻底移除运行时 `environment.patch`。
  - **O1**：原生内置 `p800-xpytorch29-v3` 声明（零补丁），修复 `--execution local` 诊断 `runtime` 记录使 `diag-offline`、`diag-replay`、`diag-negative` 全部原生 `passed`，并补齐昆仑芯 `cudaErrorInvalidDeviceFunction` / `cudaErrorLaunchFailure` 设备错误分类（18 项设备错误零未分类且保持 `failed`）。
- **O1 部分达标归因**：代表算子通过 14/16、全矩阵适用任务通过 281/308；原生 PyTorch 路径 154/154 全通，全部 27 项失败（9 项数值/布尔超差、6 项 `cudaErrorLaunchFailure`、12 项 `cudaErrorInvalidDeviceFunction`）均集中在团队挂载的 FlagGems 路径。在同一算子 v3 环境中绕开 FlagPerf、直接调用 PyTorch 与 `flag_gems.enable()` 对同一批输入独立验证时 27/27 全部复现，确认为团队算子栈（FlagGems / XPyTorch）自身问题，并非 FlagPerf 缺陷；独立排障复现材料不随本交付包分发。
- **F04 推理提交模式**：阶段验收在入口显式指定 `BKCL_INFERENCE=1`，BKCL 与 FlagCX 各 168 次模型 AllReduce 均在同一线程内完成 `ac2g` 内核关联并取得双端设备计时；`2bd521ff` 同步新增默认异步线程下 `flow_has_no_registered_marker` 命中时的 `BKCL_INFERENCE=1` 诊断提示。

## 复验入口

按[共同前提](../../cases/_kunlunxin/README.md)准备团队镜像（推理 `kunlun-infer-vllm/v2/env/v0`、算子 `kunlun-operator-runtime/v3/env/v0`）、固定源码与输入后，从协调仓根目录执行对应命令（B1 需独占容量探测授权，B2 将 `--cards 4,7` 替换为已核实空闲的同机卡对）：

```bash
bash dev/performance/cases/profile-kunlunxin/run.sh
bash dev/performance/cases/oracle-kunlunxin/run.sh
bash dev/performance/cases/runtime-diagnosis-kunlunxin/run.sh
BKCL_INFERENCE=1 bash dev/performance/cases/comm-tp2-kunlunxin/run.sh
bash dev/performance/cases/telemetry-kunlunxin/run.sh
bash dev/performance/cases/components-replay-kunlunxin/run.sh
bash dev/performance/cases/base-benchmark-kunlunxin/run.sh
bash dev/performance/cases/toolkit-kunlunxin/run.sh --cards 4,7
bash dev/performance/cases/operation-kunlunxin/run.sh --full-matrix
```

[对照口径](COMPARISON.md) · [适用范围与限制](LIMITATIONS.md) · [固定版本清单](versions.json) · [验收矩阵](../MATRIX.md) · [离线归档](../ARCHIVE.md) · [样例索引](../../cases/README.md)
