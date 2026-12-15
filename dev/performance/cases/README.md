# 性能验收样例

| 功能 | 平台和负载 | 复验 | 证据 |
|---|---|---|---|
| 单卡推理 Profiling | 910C，Qwen3-Embedding-0.6B | 在[环境前提](profile-ascend910c/env/README.md)就绪的宿主机运行 `bash dev/performance/cases/profile-ascend910c/run.sh` | [报告](profile-ascend910c/REPORT.md) · [摘要](profile-ascend910c/evidence/summary.json) |

默认在同一节点串行执行两组。单独传入 `native` 或 `components` 只核验对应环境，顶层摘要随本次选择更新。复验请使用独立副本，原始验收结果以归档包为准。
