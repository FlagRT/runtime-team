# 功能 × 芯片 · 2026-12-20 第一批至第三批

截至第三批累计纳入 6 格，达标 6 格（昇腾 910C 推理功能格 F01–F06 全部达标，累计 76/76 项检查通过，推理包 `0.3.0`：第一批 F01 固定 `FlagPerf dev-1.0@2a4d0197`；第二批 F02/F03 锁定 `FlagPerf dev-1.0@7ea7b031` / Tag [`v0.3.0`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.0)；第三批 F04/F05/F06 锁定 `FlagPerf dev-1.0@039ed9a6`，不另打新 Tag、推理功能路径零新增，全程采用现行团队固化镜像 `ascend-infer-vllm/v2/env/v0` 与 `ascend-train-comm/v4/env/v0`）。其余芯片与 Base/Toolkit/Operation 矩阵格留待后续批次验收。

| 功能 | 910C | 昆仑芯 P800 | 平头哥 PPU | 壁仞 BR166 | 寒武纪 MLU590 |
|---|---|---|---|---|---|
| F01 单卡推理 Profiling | [达标](../cases/profile-ascend910c/REPORT.md) | — | — | — | — |
| F02 逐层精度 | [达标](../cases/oracle-ascend910c/REPORT.md) | — | — | — | — |
| F03 停滞诊断与重放 | [达标](../cases/runtime-diagnosis-ascend910c/REPORT.md) | — | — | — | — |
| F04 双卡通信 | [达标](../cases/comm-tp2-ascend910c/REPORT.md) | — | — | — | — |
| F05 设备遥测 | [达标](../cases/telemetry-ascend910c/REPORT.md) | — | — | — | — |
| F06 组件对照或算子重放 | [达标](../cases/components-replay-ascend910c/REPORT.md) | — | — | — | — |
| B1 Base Benchmark | — | — | — | — | — |
| B2 厂商 Toolkit | — | — | — | — | — |
| O1 Operation | — | — | — | — | — |

“—”表示截至本批未纳入。其余芯片、其他功能保留索引，后续按芯片独立选版，壁仞另定版本。功能编号用于本方向盘点。

- **F01 验证方法（第一批）**：[脚本](../cases/profile-ascend910c/run.sh)在[两组团队环境](../cases/profile-ascend910c/env/README.md)对固定 Qwen3-Embedding-0.6B 输入做单卡完整采集。核验设备事件和正时长、Store 恢复、离线报告及清理，逐层归因按实列示。原生 6,028 条，组件 6,946 条。组件组启用 FlagTree 和 FlagGems，Torch-FL 限制见[首批说明](ascend910c-profile-r1/LIMITATIONS.md)。
- **F02 验证方法（第二批）**：[脚本](../cases/oracle-ascend910c/run.sh)在[两组团队环境](../cases/oracle-ascend910c/env/README.md)对固定 Qwen3-Embedding-0.6B 输入执行单卡双侧 `accuracy` 采集与 Oracle 四面板对照（19/19 通过）。A 组华为昇腾官方推理基座做 FP32 vs BF16 跨精度对照，129/129 张量与 31/31 边界配对，首个差异位于 `<root>.layers.0`、最终输出余弦 `0.999874`；B 组训练基座做同精度 BF16 FlagGems(`mul, rsqrt`) 开关对照，129/129 张量逐字节一致、FlagTree 498 次 JIT 入口与第 0 层路由归因全核验。两组均通过未声明差异阻断负例、归档恢复复算与离线 HTML 重绘。限制见[第二批说明](ascend910c-oracle-diag-r2/LIMITATIONS.md)。
- **F03 验证方法（第二批）**：[脚本](../cases/runtime-diagnosis-ascend910c/run.sh)在[华为昇腾官方推理环境](../cases/runtime-diagnosis-ascend910c/env/README.md)启动独立 `flagprof watch`（容器内 DSMI 采得 166 条 counter 事件、零中断），同会话串行运行正常组与暂停 9 秒组（9/9 通过）。正常组 95 次请求零业务告警；暂停组 50 次请求在 3 秒阈值下 `4.398 s` 检出唯一 `hang.no_progress`（`open`）、恢复后 `2.632 s` 解除（`resolved`），4 条原始证据可读，离线 `watch replay` 与线上 2 条修订逐对象一致，监控闭包归档恢复、离线 HTML 与清理全通过。限制见[第二批说明](ascend910c-oracle-diag-r2/LIMITATIONS.md)。
- **F04 验证方法（第三批）**：[脚本](../cases/comm-tp2-ascend910c/run.sh)在[现行训练/通信基座环境](../cases/comm-tp2-ascend910c/env/README.md)（`v4/env/v0` + `FlagCX@62fe6153`，物理 die 0/1）对固定 Qwen3-Embedding-0.6B 执行单机 TP2 的 HCCL 与 FlagCX 双后端全链路采集与对比（10/10 通过）。双后端各 2 rank 产出逐字节一致向量（`51accf4e...`），各完成 `168/168` AllReduce 跨 rank 对齐、`168/168` 设备事件关联（`linked`）与控制面分离；双后端对比 `comparable`（rank 0 前向均值 HCCL `112.61 ms` vs FlagCX `117.18 ms`），空声明负例阻断、两组归档恢复复算与 6 份离线 HTML 全通过。限制见[第三批说明](ascend910c-comm-telemetry-replay-r3/LIMITATIONS.md)。
- **F05 验证方法（第三批）**：[脚本](../cases/telemetry-ascend910c/run.sh)在[宿主机 DCMI + 现行推理容器环境](../cases/telemetry-ascend910c/env/README.md)（`v2/env/v0`，物理 die 0）运行宿主机 `flagprof watch`（DCMI `26.1.1`，17 项设备指标 + `card:0` 板级功率域 + 跨容器 `process.device_memory`，107 条 counter 事件、零中断、23 条序列），关联容器内真实 `Qwen3-Embedding-0.6B` 推理（batch 4、40 forwards）产出 `resource` 面板 `ok`（1,081 行，`measure` 阶段能耗估算 `311.34 J`），并保留容器内 DSMI（5 项指标）能力对照、监控闭包归档恢复与离线 HTML 核验（9/9 通过）。限制见[第三批说明](ascend910c-comm-telemetry-replay-r3/LIMITATIONS.md)。
- **F06 验证方法（第三批）**：[脚本](../cases/components-replay-ascend910c/run.sh)在[现行训练基座环境](../cases/components-replay-ascend910c/env/README.md)（`v4/env/v0`，物理 die 0）对固定 Qwen3-Embedding-0.6B 完成同精度 BF16 `FlagGems [pow_tensor_scalar, add]` 精度对照（129 blob、31 边界、`<root>.layers.9` 82 算子与 13 个 `replay_ready`）、同轴性能对照（各 8,037 设备事件、22 项可比指标）、双组未声明负例阻断与双算子隔离重放（10/10 通过）：原生 `aten::softmax.int` 双输入均 0 ULP（纯传播），FlagGems 路由 `aten::pow.Tensor_Scalar` 观测到真实路由并隔离出 7 ULP 自身舍入差异（双侧自复现全等、关联性能 Store），4-Store 联合归档恢复与 8 份离线 HTML 全通过。限制见[第三批说明](ascend910c-comm-telemetry-replay-r3/LIMITATIONS.md)。

**批次索引**：[第一批清单（F01）](ascend910c-profile-r1/README.md) · [第二批清单（F02/F03）](ascend910c-oracle-diag-r2/README.md) · [第三批清单（F04/F05/F06）](ascend910c-comm-telemetry-replay-r3/README.md) · [离线归档清单](ARCHIVE.md)
