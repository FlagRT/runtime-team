# 性能验收样例

| 功能 | 平台和负载 | 复验 | 证据 |
|---|---|---|---|
| F01 单卡推理 Profiling | 910C，Qwen3-Embedding-0.6B（原生 + 组件） | 在[环境前提](profile-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/profile-ascend910c/run.sh` | [报告](profile-ascend910c/REPORT.md) · [摘要](profile-ascend910c/evidence/summary.json) |
| F02 Oracle 精度差分 | 910C，Qwen3-Embedding-0.6B（跨精度 FP32/BF16 + 同精度组件） | 在[环境前提](oracle-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/oracle-ascend910c/run.sh` | [报告](oracle-ascend910c/REPORT.md) · [摘要](oracle-ascend910c/evidence/summary.json) |
| F03 运行时监控与停滞诊断 | 910C，确定性 NPU 投影（正常 + 暂停 9s） | 在[环境前提](runtime-diagnosis-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/runtime-diagnosis-ascend910c/run.sh` | [报告](runtime-diagnosis-ascend910c/REPORT.md) · [摘要](runtime-diagnosis-ascend910c/evidence/summary.json) |
| F04 双卡 TP2 通信分析 | 910C，Qwen3-Embedding-0.6B（HCCL + FlagCX 双后端） | 在[环境前提](comm-tp2-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/comm-tp2-ascend910c/run.sh` | [报告](comm-tp2-ascend910c/REPORT.md) · [摘要](comm-tp2-ascend910c/evidence/summary.json) |
| F05 设备资源遥测 | 910C，Qwen3-Embedding-0.6B（宿主机 DCMI + 容器 DSMI 对照） | 在[环境前提](telemetry-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/telemetry-ascend910c/run.sh` | [报告](telemetry-ascend910c/REPORT.md) · [摘要](telemetry-ascend910c/evidence/summary.json) |
| F06 组件对照与算子重放 | 910C，Qwen3-Embedding-0.6B（FlagGems 精度/性能 + 双算子重放） | 在[环境前提](components-replay-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/components-replay-ascend910c/run.sh` | [报告](components-replay-ascend910c/REPORT.md) · [摘要](components-replay-ascend910c/evidence/summary.json) |
| B1 Base Benchmark | 910C，10 项支持原生基准 + 5 项不支持项静态跳测（`v4/env/v0` + Torch-FL） | 在[环境前提](base-benchmark-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/base-benchmark-ascend910c/run.sh` | [报告](base-benchmark-ascend910c/REPORT.md) · [摘要](base-benchmark-ascend910c/evidence/summary.json) |
| B2 厂商 Toolkit | 910C，13 项昇腾官方工具链（宿主机非 root ToolBox 26.1.0 + HCCL） | 在[环境前提](toolkit-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/toolkit-ascend910c/run.sh` | [报告](toolkit-ascend910c/REPORT.md) · [摘要](toolkit-ascend910c/evidence/summary.json) |
| O1 Operation | 910C，8 代表算子双路径 + `msprof` 时间线 + 离线诊断 + 可选 52 算子全矩阵 | 在[环境前提](operation-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/operation-ascend910c/run.sh`（加 `--full-matrix` 跑满 52 算子） | [报告](operation-ascend910c/REPORT.md) · [摘要](operation-ascend910c/evidence/summary.json) · [全矩阵](operation-ascend910c/evidence/full_matrix_summary.json) |

双环境样例（`profile-ascend910c`、`oracle-ascend910c`）默认在同一节点串行执行两组；单独传入 `native` 或 `components` 只核验对应环境。普通复验默认只将本次摘要和完整产物写入节点 `/tmp`，不改写仓内已归档的 `evidence/summary.json`；需要刷新仓内摘要时显式传入 `--update-evidence`（或设置 `FLAGPERF_UPDATE_EVIDENCE=1`）。原始验收结果以归档包为准。
