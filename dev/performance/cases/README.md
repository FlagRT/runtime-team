# 性能验收与观测样例索引

## 昆仑芯 P800 现行镜像

[统一准备](_kunlunxin/README.md) · [阶段交付](../delivery/kunlunxin-p800-stage-20261230/README.md) · [验收矩阵](../delivery/MATRIX.md)

| 验收格 | 结论 | 从协调仓根目录运行 |
|---|---|---|
| [F01 单卡推理 Profiling](profile-kunlunxin/REPORT.md) | 达标 | `bash dev/performance/cases/profile-kunlunxin/run.sh` |
| [F02 逐层精度](oracle-kunlunxin/REPORT.md) | 达标 | `bash dev/performance/cases/oracle-kunlunxin/run.sh` |
| [F03 停滞诊断与重放](runtime-diagnosis-kunlunxin/REPORT.md) | 达标 | `bash dev/performance/cases/runtime-diagnosis-kunlunxin/run.sh` |
| [F04 双卡通信](comm-tp2-kunlunxin/REPORT.md) | 达标 | `BKCL_INFERENCE=1 bash dev/performance/cases/comm-tp2-kunlunxin/run.sh` |
| [F05 设备遥测](telemetry-kunlunxin/REPORT.md) | 达标 | `bash dev/performance/cases/telemetry-kunlunxin/run.sh` |
| [F06 组件对照与算子重放](components-replay-kunlunxin/REPORT.md) | 达标 | `bash dev/performance/cases/components-replay-kunlunxin/run.sh` |
| [B1 Base Benchmark](base-benchmark-kunlunxin/REPORT.md) | 达标 | `bash dev/performance/cases/base-benchmark-kunlunxin/run.sh` |
| [B2 厂商 Toolkit](toolkit-kunlunxin/REPORT.md) | 达标 | `bash dev/performance/cases/toolkit-kunlunxin/run.sh --cards 4,7` |
| [O1 Operation](operation-kunlunxin/REPORT.md) | 部分达标 | `bash dev/performance/cases/operation-kunlunxin/run.sh --full-matrix` |

> **日常使用 vs 端到端复验**：日常在已启动的团队容器内使用 FlagPerf，请直接看 [`dev/performance/README.md`](../README.md) 的 3 分钟速查，配合 [`install_in_container.py`](../tools/install_in_container.py)（按锁离线安装 `flagperf-inference`）与 [`run_with_host_watch.py`](../tools/run_with_host_watch.py)（宿主机 DCMI 遥测）即可；本目录各 `run.sh` 是自包含的**端到端锁定复验入口**。

---

## 一、现行锁定镜像样例（推荐复验与参考模板）

以下样例均基于团队现行锁定基座环境（`ascend-infer-vllm/v2/env/v0`、`ascend-train-comm/v4/env/v0` 或宿主机非 root 诊断环境），符合 **FlagPerf 不固化进基座镜像、按需挂载/启动期安装** 口径。

| 功能 / 样例 | 平台、镜像与负载 | 复验入口 | 报告与证据 |
|---|---|---|---|
| **vLLM 标准服务观测**（`serve_standard.sh` + 启动装 `0.3.1` + 宿主 DCMI） | 910C，`infer-v2/env/v0` + 启动期离线安装 `flagperf-inference 0.3.1`，`serve_standard.sh`（Qwen3-Embedding-0.6B） | 先按[环境说明](vllm-serve-ascend910c/env/README.md)准备，可先 `--dry-run`：`bash dev/performance/cases/vllm-serve-ascend910c/run.sh` | [报告](vllm-serve-ascend910c/REPORT.md) · [摘要](vllm-serve-ascend910c/evidence/summary.json) |
| **F04 双卡 TP2 通信分析**（r3） | 910C，`train-v4/env/v0`，Qwen3-Embedding-0.6B（HCCL + FlagCX 双后端） | 在[环境前提](comm-tp2-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/comm-tp2-ascend910c/run.sh` | [报告](comm-tp2-ascend910c/REPORT.md) · [摘要](comm-tp2-ascend910c/evidence/summary.json) |
| **F05 设备资源遥测**（r3） | 910C，`infer-v2/env/v0`，Qwen3-Embedding-0.6B（宿主机 DCMI + 容器 DSMI 对照） | 在[环境前提](telemetry-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/telemetry-ascend910c/run.sh` | [报告](telemetry-ascend910c/REPORT.md) · [摘要](telemetry-ascend910c/evidence/summary.json) |
| **F06 组件对照与算子重放**（r3） | 910C，`train-v4/env/v0`，Qwen3-Embedding-0.6B（FlagGems 精度/性能 + 双算子重放） | 在[环境前提](components-replay-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/components-replay-ascend910c/run.sh` | [报告](components-replay-ascend910c/REPORT.md) · [摘要](components-replay-ascend910c/evidence/summary.json) |
| **B1 Base Benchmark**（r4） | 910C，`train-v4/env/v0` + Torch-FL，10 项支持原生基准 + 5 项不支持项静态跳测 | 在[环境前提](base-benchmark-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/base-benchmark-ascend910c/run.sh` | [报告](base-benchmark-ascend910c/REPORT.md) · [摘要](base-benchmark-ascend910c/evidence/summary.json) |
| **B2 厂商 Toolkit**（r4） | 910C，宿主机非 root ToolBox `26.1.0` + HCCL，13 项昇腾官方工具链 | 在[环境前提](toolkit-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/toolkit-ascend910c/run.sh` | [报告](toolkit-ascend910c/REPORT.md) · [摘要](toolkit-ascend910c/evidence/summary.json) |
| **O1 Operation**（r4） | 910C，`train-v4/env/v0`，8 代表算子双路径 + `msprof` 时间线 + 离线诊断 + 可选 52 算子全矩阵 | 在[环境前提](operation-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/operation-ascend910c/run.sh`（加 `--full-matrix` 跑满 52 算子） | [报告](operation-ascend910c/REPORT.md) · [摘要](operation-ascend910c/evidence/summary.json) · [全矩阵](operation-ascend910c/evidence/full_matrix_summary.json) |

---

## 二、历史冻结验收批次（r1 / r2，仅用于历史证据复核）

> 以下样例绑定已退场的旧版基座镜像（`ascend-infer-vllm/v1/env/v2`、`ascend-train-comm/v3`）与早期 `FlagPerf` 提交，仅保留用于复核 12 月第一、二批历史验收证据。**日常上手或新实验请勿拉取旧镜像**，改用上方现行镜像样例或 [`dev/performance/README.md`](../README.md) 速查入口。

| 历史批次 / 功能 | 绑定旧环境与负载 | 历史复验入口（需旧镜像） | 冻结证据 |
|---|---|---|---|
| **F01 单卡推理 Profiling**（r1） | 910C，Qwen3-Embedding-0.6B（原生 + 组件，`FlagPerf@2a4d0197`） | 在[环境前提](profile-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/profile-ascend910c/run.sh` | [报告](profile-ascend910c/REPORT.md) · [摘要](profile-ascend910c/evidence/summary.json) |
| **F02 Oracle 精度差分**（r2） | 910C，Qwen3-Embedding-0.6B（跨精度 FP32/BF16 + 同精度组件，`v0.3.0`） | 在[环境前提](oracle-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/oracle-ascend910c/run.sh` | [报告](oracle-ascend910c/REPORT.md) · [摘要](oracle-ascend910c/evidence/summary.json) |
| **F03 运行时监控与停滞诊断**（r2） | 910C，确定性 NPU 投影（正常 + 暂停 9s，`v0.3.0`） | 在[环境前提](runtime-diagnosis-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/runtime-diagnosis-ascend910c/run.sh` | [报告](runtime-diagnosis-ascend910c/REPORT.md) · [摘要](runtime-diagnosis-ascend910c/evidence/summary.json) |

---

### 通用运行约定

- 双环境样例（`profile-ascend910c`、`oracle-ascend910c`）默认在同一节点串行执行两组；单独传入 `native` 或 `components` 只核验对应环境。
- 普通复验默认只将本次摘要和完整产物写入节点 `/tmp`，不改写仓内已归档的 `evidence/summary.json`；需要刷新仓内摘要时显式传入 `--update-evidence`（或设置 `FLAGPERF_UPDATE_EVIDENCE=1`）。原始验收结果以归档包为准。
