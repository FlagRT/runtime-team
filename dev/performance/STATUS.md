# performance · STATUS

2026-12-17 跨厂商同步：壁仞 BR166 全模块适配已随 [PR #19](https://github.com/FlagRT/FlagPerf/pull/19) 合入 `dev-1.0`（合入提交 `2a4d01979`，分支 head `2d1a683d9`）；寒武纪 MLU590 全模块适配已提交 [PR #21](https://github.com/FlagRT/FlagPerf/pull/21)（head `56f8a6abf`，46 提交，CI 全绿、`mergeable=clean`），待评审合并。两家运行栈均为 candidate / `validated:false`，实测摘要见 [BR166 全模块实测结果](evidence/BR166-全模块实测结果-20261216.md) 与 [MLU590 全模块实测结果](evidence/MLU590-全模块实测结果-20261216.md)，使用入口见[适配说明](docs/BR166与MLU590全模块适配说明.md)。这与下文“跨厂商与其余功能格补齐”不冲突：模块适配已完成，F04/F05/F06 验收格与两段 Demo 联合验收仍待后续批次。下文 910C 阶段交付与 v0.3.0 状态保持 2026-12-16 记录不变。

2026-12-16 现状：FlagRT/FlagPerf 已发布 Release [`v0.3.0`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.0)（`dev-1.0@7ea7b031`，合入 PR #20 修复 `compare --check` 顶层 `profile` 读取，离线 463 项单测通过，推理包 `0.3.0`）。910C 阶段交付累计 3 格达标（47/47 项验收检查通过）：第一批 F01 单卡推理 Profiling（19/19 通过，固定 `2a4d0197`，原生与双组件补充验证）、第二批 F02 Oracle 逐层精度差分（19/19 通过，锁定 `7ea7b031` / 沿用 `2a4d0197` 实测，华为昇腾官方推理跨精度 FP32/BF16 与训练基座同精度组件对照）及 F03 运行时监控与停滞诊断（9/9 通过，锁定 `7ea7b031` / 沿用 `2a4d0197` 实测，容器内 DSMI 遥测、停滞检出解除、离线重放与监控闭包恢复）。交付材料已随协调仓 `dev-1.0` 同步交付（离线大件见归档清单）。[范围矩阵](delivery/MATRIX.md) · [第一批（F01）](delivery/ascend910c-profile-r1/README.md) · [第二批（F02/F03）](delivery/ascend910c-oracle-diag-r2/README.md) · [离线归档](delivery/ARCHIVE.md) · [第二批限制](delivery/ascend910c-oracle-diag-r2/LIMITATIONS.md)

## 2026-11-25 历史快照（46450a2d）

- **推理性能与精度诊断已进入公共分支。** 支持单卡和单机 TP2 的逐层精度对照、算子重放、设备耗时及通信分析。P800/PPU 适配已随 PR #12 合入。PR #15 增加昇腾/NVIDIA 资源监控、OOM 与停滞等故障诊断、计算图导出及离线报告。[组件复验](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/validation-components-20261110.md) · [PR #15](https://github.com/FlagRT/FlagPerf/pull/15)
- **训练适配已于 11-25 随 PR #16 合入。** 910C、P800、PPU 有单卡及 DDP/FSDP2 实测，报告按 rank 分列通信与计算。双卡 rerank-0.6B 已完成三组跨厂商逐层对照。P800 能核对通信次数和字节数，设备内核事件缺失，等待时间与带宽待补。[训练验证记录](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/docs/training/v2-validation.md) · [FlagScale 接入](docs/training/FlagScale使用FlagPerf最佳实践.md)
- **生产仓本地已提交 0.3.0。** 用户可指定结果盘，报告支持从概览下钻到证据。其上的配置化工作流尚未提交，11-25 已在 CPU 和昇腾完成首用实测。单卡 Qwen3 两次相同输入的 31 个张量边界全部一致。[11 月演进快照](README.md#flagperf-生产进展)
- **战略验收对齐 §3 第 2、5 条及 §5 performance 四项任务。** 两段环境已登记，Base/Toolkit/Operation 已有分平台测量与监控证据。两段 Demo 的同口径性能数据仍待收齐，统一验收报告待生成。[战略目标](../../docs/运行时层原型验证-战略目标-910C.v1.md) · [910C 环境锁](../stack.lock.910c.v4.yaml) · [基础规格与算子实测](evidence/README.md)

## 当前阻塞与待同步事项

- **总组同步与接口确认**：本次合入同步更新了 `FlagPerf` 在 `dev/repos.yaml`、`VERSIONS.md` 与 `dev/images/USAGE_MATRIX.md` 的协作分支（`dev-1.0`）与 `v0.3.0` 发版登记，待总组及下游方向确认接口文档与全组登记变更。
- **两段 Demo 联合验收**需要锁定镜像下的双卡训练吞吐、单卡 vLLM 服务的向量正确性及吞吐/时延，并对齐预热、并发和计时窗口。当前 F01–F03 证据为 PyTorch/Transformers 与确定性投影路径，属于组件级真机验证证据。
- **跨厂商与其余功能格补齐**：当前阶段交付四件套覆盖 910C 的 F01/F02/F03（3 格）；P800、PPU、BR166、MLU590 及 F04（双卡通信）、F05（设备遥测）、F06（算子重放）、Training 观测留待后续批次补齐。其中 P800 OneRec 单卡与 TP2 第 14 个生成 token 分歧、PPU 缺 OneRec 设备端生成记录、训练多模态与流水并行待验。[P800 实测](evidence/P800-Inference-v2实测结果-20261105.md) · [PPU 实测](evidence/PPU-Inference-v2实测结果-20261104.md) · [训练完成报告](docs/training/FlagPerf训练适配完成报告.md)
- **运维恢复能力边界**：F01–F03 已在锁定环境内补齐 28/28 Transformer 层设备归因、离线 HTML 与监控闭包归档恢复；当前在线能力到故障检测、解除与取证，自动任务重试、节点隔离和模型热加载留待后续阶段与调度/设备方向联调交付。[生产路线图](https://github.com/FlagRT/FlagPerf/blob/7ea7b03126e398c26c5f3a7f4f41f2e879ee0977/inference/docs/10-roadmap.md)
