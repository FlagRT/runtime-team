# 性能验收样例

| 功能 | 平台和负载 | 复验 | 证据 |
|---|---|---|---|
| F01 单卡推理 Profiling | 910C，Qwen3-Embedding-0.6B（原生 + 组件） | 在[环境前提](profile-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/profile-ascend910c/run.sh` | [报告](profile-ascend910c/REPORT.md) · [摘要](profile-ascend910c/evidence/summary.json) |
| F02 Oracle 精度差分 | 910C，Qwen3-Embedding-0.6B（跨精度 FP32/BF16 + 同精度组件） | 在[环境前提](oracle-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/oracle-ascend910c/run.sh` | [报告](oracle-ascend910c/REPORT.md) · [摘要](oracle-ascend910c/evidence/summary.json) |
| F03 运行时监控与停滞诊断 | 910C，确定性 NPU 投影（正常 + 暂停 9s） | 在[环境前提](runtime-diagnosis-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/runtime-diagnosis-ascend910c/run.sh` | [报告](runtime-diagnosis-ascend910c/REPORT.md) · [摘要](runtime-diagnosis-ascend910c/evidence/summary.json) |

双环境样例（`profile-ascend910c`、`oracle-ascend910c`）默认在同一节点串行执行两组；单独传入 `native` 或 `components` 只核验对应环境。普通复验默认只将本次摘要和完整产物写入节点 `/tmp`，不改写仓内已归档的 `evidence/summary.json`；需要刷新仓内摘要时显式传入 `--update-evidence`（或设置 `FLAGPERF_UPDATE_EVIDENCE=1`）。原始验收结果以归档包为准。
