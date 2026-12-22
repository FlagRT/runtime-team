# 910C 第三批 · 多卡通信分析、设备资源遥测与组件对照算子重放

批次 `ascend910c-comm-telemetry-replay-r3`，2026-12-20 锁定完成。产品代码固定为 `FlagRT/FlagPerf dev-1.0@039ed9a6`（基于 Tag [`v0.3.0`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.0) / `7ea7b031` 合入 PR #21 寒武纪 MLU590 全模块适配，不新增产品功能、不另打新 Tag，推理包保持 `0.3.0`，471 项标准库离线单测全通过），新增验收三个功能格：**F04 双卡通信分析 × 昇腾 910C**、**F05 设备资源遥测 × 昇腾 910C** 与 **F06 组件对照与算子重放 × 昇腾 910C**。至此昇腾 910C 的推理功能格 F01–F06 全部 6 格达标（累计 76/76 项真机检查通过）。第一批（F01）与第二批（F02/F03）的全部证据与结论保持原样。

| 接收问题 | 入口 |
|---|---|
| 本批交付了什么 | [矩阵](../MATRIX.md) · [F04 双卡通信报告](../../cases/comm-tp2-ascend910c/REPORT.md) · [F05 设备遥测报告](../../cases/telemetry-ascend910c/REPORT.md) · [F06 组件对照与重放报告](../../cases/components-replay-ascend910c/REPORT.md) |
| 拿哪版代码 | [版本锁](versions.json) · [固定提交 039ed9a6](https://github.com/FlagRT/FlagPerf/tree/039ed9a6f1f1589715ea7d5df2b6ce94741f362f/inference) · [接口指南](https://github.com/FlagRT/FlagPerf/blob/039ed9a6f1f1589715ea7d5df2b6ce94741f362f/inference/docs/usage.md) · [监控指南](https://github.com/FlagRT/FlagPerf/blob/039ed9a6f1f1589715ea7d5df2b6ce94741f362f/inference/docs/monitoring.md) |
| 如何复现 F04 | [双卡通信环境准备](../../cases/comm-tp2-ascend910c/env/README.md) · [单入口](../../cases/comm-tp2-ascend910c/run.sh) · [机器判定](../../cases/comm-tp2-ascend910c/scripts/verify.py) |
| 如何复现 F05 | [设备遥测环境准备](../../cases/telemetry-ascend910c/env/README.md) · [单入口](../../cases/telemetry-ascend910c/run.sh) · [机器判定](../../cases/telemetry-ascend910c/scripts/verify.py) |
| 如何复现 F06 | [组件重放环境准备](../../cases/components-replay-ascend910c/env/README.md) · [单入口](../../cases/components-replay-ascend910c/run.sh) · [机器判定](../../cases/components-replay-ascend910c/scripts/verify.py) |
| 三组对照与边界怎么读 | [本批三组对照与重放解读](COMPARISON.md) · [已知限制和解除条件](LIMITATIONS.md) |
| 材料如何移交 | [流程与合入检查](../README.md) · [离线归档清单](../ARCHIVE.md) · [F04 摘要](../../cases/comm-tp2-ascend910c/evidence/summary.json) · [F05 摘要](../../cases/telemetry-ascend910c/evidence/summary.json) · [F06 摘要](../../cases/components-replay-ascend910c/evidence/summary.json) |

## 取得与调用

生产仓为 [FlagRT/FlagPerf](https://github.com/FlagRT/FlagPerf)，固定提交 `039ed9a6f1f1589715ea7d5df2b6ce94741f362f`（`dev-1.0`，推理包 `0.3.0`）。协调仓以 `dev-1.0@086f510a` 为起点（含 2026-12-18/19 团队固化镜像 `ascend-infer-vllm/v2/env/v0` 与 `ascend-train-comm/v4/env/v0` 及 910C 单 die 门禁规则），三套验收样例全程校验锁定文件 SHA-256、执行 `dev/lib/baseline.py check` 启动前后双核对并在临时容器内从固定 Git 对象离线安装 `flagperf-inference==0.3.0`。

```bash
git clone --no-checkout --branch dev-1.0 git@github.com:FlagRT/FlagPerf.git FlagPerf
git -C FlagPerf cat-file -e 039ed9a6f1f1589715ea7d5df2b6ce94741f362f^{commit}
bash dev/performance/cases/comm-tp2-ascend910c/run.sh
bash dev/performance/cases/telemetry-ascend910c/run.sh
bash dev/performance/cases/components-replay-ascend910c/run.sh
```

- **F04（双卡 TP2 通信分析）**：10/10 项通过。在现行训练/通信基座（`ascend-train-comm/v4/env/v0` + `FlagCX@62fe6153`）物理 die 0/1 上以 `Qwen3-Embedding-0.6B` 完成 HCCL 与 FlagCX 双后端 TP2 采集（各 `168/168` AllReduce 跨 rank 精确配对与设备关联、4 rank 输出逐字节一致）、双后端性能对照、未声明差异阻断负例、两组可搬运归档恢复复算与 6 份离线 HTML 核验。
- **F05（设备资源遥测）**：9/9 项通过。采用宿主机 `flagprof watch start`（DCMI 驱动 `26.1.1`，17 项核心设备指标 + `card:0` 板级功率域 + 跨容器 `process.device_memory`）与团队锁定推理容器（`ascend-infer-vllm/v2/env/v0`）运行真实 `Qwen3-Embedding-0.6B` 推理并关联任务 Store（`resource` 面板 `ok`，1,081 行，覆盖 `measure` 阶段 `311.34 J` 梯形积分能耗估算），同时保留容器内 DSMI（5 项指标）降级能力对照、监控闭包归档恢复与离线 HTML 核验。
- **F06（组件对照与算子重放）**：10/10 项通过。在现行训练基座（`ascend-train-comm/v4/env/v0`）单卡 die 0 上完成同精度 BF16 `FlagGems [pow_tensor_scalar, add]` 精度组件对照（129 blob、31 层边界、`<root>.layers.9` 82 算子与 13 个 `replay_ready`）、同轴性能组件对照（8,037 设备事件、22 项可比指标）、双组未声明差异负例阻断、双算子隔离重放（原生 `aten::softmax.int` 0 ULP 纯传播 + 路由 `aten::pow.Tensor_Scalar` 7 ULP 自身舍入差异，双侧自复现全等且关联性能 Store）、4-Store 联合归档恢复与 8 份离线 HTML 核验。

完整原始日志保留在执行节点 `npu1-25:/tmp/`（F04 `comm-tp2-ascend910c-20261220-154547-feaoa02d`、F05 `telemetry-ascend910c-20261220-121116-cswhw8v3`、F06 `components-replay-ascend910c-20261220-130134-j3pe2lpi`）。审阅与移交离线压缩包 `ascend910c-comm-telemetry-replay-r3.tar.gz`（103,597,448 B / 98.80 MiB，701 文件，SHA-256 `e87a6b4eb9219ad021b01b10cd911201783448de4829731494e88f855a74b032`）不入仓，完整包内清单与获取方式见[离线归档清单](../ARCHIVE.md)（本机绝对路径登记于不追踪的 `BACKUP.local`）。

## fork 增量

本批锁定产品提交 `039ed9a6f1f1589715ea7d5df2b6ce94741f362f`，相对上游同步快照见 [66eb17e4...039ed9a6](https://github.com/FlagRT/FlagPerf/compare/66eb17e4f4f1282c03f2f2ec17f61dba41cb3cee...039ed9a6f1f1589715ea7d5df2b6ce94741f362f)。相对第二批 `v0.3.0 / 7ea7b031` 仅合入 [PR #21](https://github.com/FlagRT/FlagPerf/pull/21)（寒武纪 MLU590 全模块适配），推理包版本保持 `0.3.0`，昇腾 910C 采集、通信、遥测、组件对照与算子重放代码零新增功能；标准库离线回归 471 项全通过（361 通过、110 因可选依赖跳过、0 失败）。
