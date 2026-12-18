# 功能 × 芯片 · 2026-12-15 第一批与第二批

截至第二批累计纳入 3 格，达标 3 格（均为昇腾 910C，推理包 `0.3.0`：第一批 F01 固定 `FlagPerf dev-1.0@2a4d0197`，第二批 F02/F03 锁定 `FlagPerf dev-1.0@7ea7b031` / Tag [`v0.3.0`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.0)，沿用 `2a4d0197` 的 910C 全量实测并合入 PR #20 `compare --check` 单行修复）。F01 与 F02 的主证据来自华为昇腾官方推理环境，训练环境下对同一负载采集作为组件补充验证；F03 在华为昇腾官方推理环境执行并保留容器内 DSMI 设备遥测支撑证据。F05 设备遥测、F06 算子重放及其他芯片留待后续批次验收。

| 功能 | 910C | 昆仑芯 P800 | 平头哥 PPU | 壁仞 BR166 | 寒武纪 MLU590 |
|---|---|---|---|---|---|
| F01 单卡推理 Profiling | [达标](../cases/profile-ascend910c/REPORT.md) | — | — | — | — |
| F02 逐层精度 | [达标](../cases/oracle-ascend910c/REPORT.md) | — | — | — | — |
| F03 停滞诊断与重放 | [达标](../cases/runtime-diagnosis-ascend910c/REPORT.md) | — | — | — | — |
| F04 双卡通信 | — | — | — | — | — |
| F05 设备遥测 | — | — | — | — | — |
| F06 组件对照或算子重放 | — | — | — | — | — |
| B1 Base Benchmark | — | — | — | — | — |
| B2 厂商 Toolkit | — | — | — | — | — |
| O1 Operation | — | — | — | — | — |

“—”表示截至本批未纳入。其余芯片、其他功能保留索引，后续按芯片独立选版，壁仞另定版本。功能编号用于本方向盘点。

- **F01 验证方法（第一批）**：[脚本](../cases/profile-ascend910c/run.sh)在[两组团队环境](../cases/profile-ascend910c/env/README.md)对固定 Qwen3-Embedding-0.6B 输入做单卡完整采集。核验设备事件和正时长、Store 恢复、离线报告及清理，逐层归因按实列示。原生 6,028 条，组件 6,946 条。组件组启用 FlagTree 和 FlagGems，Torch-FL 限制见[首批说明](ascend910c-profile-r1/LIMITATIONS.md)。
- **F02 验证方法（第二批）**：[脚本](../cases/oracle-ascend910c/run.sh)在[两组团队环境](../cases/oracle-ascend910c/env/README.md)对固定 Qwen3-Embedding-0.6B 输入执行单卡双侧 `accuracy` 采集与 Oracle 四面板对照（19/19 通过）。A 组华为昇腾官方推理基座做 FP32 vs BF16 跨精度对照，129/129 张量与 31/31 边界配对，首个差异位于 `<root>.layers.0`、最终输出余弦 `0.999874`；B 组训练基座做同精度 BF16 FlagGems(`mul, rsqrt`) 开关对照，129/129 张量逐字节一致、FlagTree 498 次 JIT 入口与第 0 层路由归因全核验。两组均通过未声明差异阻断负例、归档恢复复算与离线 HTML 重绘。限制见[第二批说明](ascend910c-oracle-diag-r2/LIMITATIONS.md)。
- **F03 验证方法（第二批）**：[脚本](../cases/runtime-diagnosis-ascend910c/run.sh)在[华为昇腾官方推理环境](../cases/runtime-diagnosis-ascend910c/env/README.md)启动独立 `flagprof watch`（容器内 DSMI 采得 166 条 counter 事件、零中断），同会话串行运行正常组与暂停 9 秒组（9/9 通过）。正常组 95 次请求零业务告警；暂停组 50 次请求在 3 秒阈值下 `4.398 s` 检出唯一 `hang.no_progress`（`open`）、恢复后 `2.632 s` 解除（`resolved`），4 条原始证据可读，离线 `watch replay` 与线上 2 条修订逐对象一致，监控闭包归档恢复、离线 HTML 与清理全通过。限制见[第二批说明](ascend910c-oracle-diag-r2/LIMITATIONS.md)。

**批次索引**：[第一批清单（F01）](ascend910c-profile-r1/README.md) · [第二批清单（F02/F03）](ascend910c-oracle-diag-r2/README.md) · [离线归档清单](ARCHIVE.md)
