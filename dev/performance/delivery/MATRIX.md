# 功能 × 芯片 · 2026-12-15 第一批

本批纳入 1 格，达标 1 格。F01 的主证据来自官方推理环境。训练环境下对同一负载采集作为 F01 补充，F06 的受控对照或重放另行验收。

| 功能 | 910C | 昆仑芯 P800 | 平头哥 PPU | 壁仞 BR166 | 寒武纪 MLU590 |
|---|---|---|---|---|---|
| F01 单卡推理 Profiling | [达标](../cases/profile-ascend910c/REPORT.md) | — | — | — | — |
| F02 逐层精度 | — | — | — | — | — |
| F03 停滞诊断与重放 | — | — | — | — | — |
| F04 双卡通信 | — | — | — | — | — |
| F05 设备遥测 | — | — | — | — | — |
| F06 组件对照或算子重放 | — | — | — | — | — |
| B1 Base Benchmark | — | — | — | — | — |
| B2 厂商 Toolkit | — | — | — | — | — |
| O1 Operation | — | — | — | — | — |

“—”表示本批未纳入。其余芯片、其他功能保留索引，后续按芯片独立选版，壁仞另定版本。功能编号用于本方向盘点。

**F01 验证方法**　[脚本](../cases/profile-ascend910c/run.sh)在[两组团队环境](../cases/profile-ascend910c/env/README.md)对固定 Qwen3-Embedding-0.6B 输入做单卡完整采集。核验设备事件和正时长、Store 恢复、离线报告及清理，逐层归因按实列示。原生 6,028 条，组件 6,946 条。组件组启用 FlagTree 和 FlagGems，Torch-FL 限制见[说明](ascend910c-profile-r1/LIMITATIONS.md)。

[批次清单](ascend910c-profile-r1/README.md) · [量化记录](../cases/profile-ascend910c/REPORT.md) · [机器摘要](../cases/profile-ascend910c/evidence/summary.json)
