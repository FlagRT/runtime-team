# 昇腾 910C 组件对照与算子重放验收记录

**达标，10/10 项通过。** 在团队锁定训练/通信基座环境（`ascend-train-comm/v4/env/v0`，内置 `FlagTree 3.5.1`、`FlagGems`、`flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`、`cann-shmem 1.6.0`）单卡 die 0 上，以固定输入 `Qwen3-Embedding-0.6B`（BF16、eager）串行完成 **FlagGems 组件精度对照**、**同轴性能对照** 与 **双算子隔离重放（原生对照 `aten::softmax.int` + 路由算子 `aten::pow.Tensor_Scalar`）** 全链路闭环验证。精度对照在两侧各封存并核验 129 个完整张量 blob（全部 31 个层边界 + `<root>.layers.9` 内 82 个算子），准确捕获冷启动下首差异边界 `<root>.layers.0#0#out#0`，并确认 `<root>.layers.9` 内全部 13 个支持重放算子均为 `replay_ready`；性能对照（`warmup = 1, forwards = 3`）双侧各采得 8,037 条设备事件，量化揭示前向均值 `73.15 ms -> 158.14 ms`（`+116.2%`）增量主要落于主机侧采集空白（`blank_ns` `5.09 s -> 36.92 s`）而非 NPU 计算并集（`57.79 ms -> 54.71 ms`）。双算子隔离重放关联性能 Store（每侧 `performance_links = 2`），均达到双侧逐字节自复现（`self_reproduction.digest_equal = true`）：原生 `aten::softmax.int` 在双输入下均产出 `0.0` 差异（`ulp_max = 0`，证实纯上游传播）；路由算子 `aten::pow.Tensor_Scalar` 观测到 `FlagGems` `pow_tensor_scalar` 真实执行并在同输入下定量分离出 `7 ULP` 浮点舍入差异（`relative_l2 = 1.98e-7` / `7.65e-7`）。两组未声明差异负例准确阻断、4-Store 联合归档恢复复算一致、5 份原始与 3 份重绘离线 HTML 全部通过，退场清理无残留。

验证在 `npu1-25` 上执行，容器按 `v4/env/v0` 契约映射双 die（物理 die 0、1），被测组件对照与算子重放固定 `ASCEND_RT_VISIBLE_DEVICES=0`（ACL 反查物理 die 0 / `chip:0`）。

[机器摘要](evidence/summary.json) · [版本锁](../../delivery/ascend910c-comm-telemetry-replay-r3/versions.json) · [环境准备](env/README.md) · [已知限制](../../delivery/ascend910c-comm-telemetry-replay-r3/LIMITATIONS.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 节点、Docker Compose v2、Git、tar、npu-smi、Python 3.9+（含 PyYAML，本批实测宿主机为 3.12.16）、团队锁定训练基座镜像 `ascend-train-comm/v4/env/v0`、基线仓、FlagPerf 仓、`FlagCX@62fe6153`、本地只读 `Qwen3-Embedding-0.6B` 模型权重和 2 枚空闲 die。按[环境说明](env/README.md)准备后执行。

```bash
bash dev/performance/cases/components-replay-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。默认复验只将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批归档结果。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定源码可导出、团队基线文件校验值、干净 `FlagCX@62fe6153` 挂载副本、模型权重与镜像 ID 匹配 | 通过 |
| T02 | `baseline.py check` 启动前后核对通过、容器 `v4/env/v0` 达到 `healthy` 且运行镜像一致 | 通过 |
| T03 | 推理包 `0.3.0` 与固化组件版本核验、FlagTree 3.5.1 / FlagGems 可导入、ACL 物理映射 `chip:0` 正确、未加载 Torch-FL | 通过 |
| T04 | 精度对照模型/输入/BF16 身份一致、`ref`（`flaggems=off`）与 `cmp`（`flaggems=on [pow_tensor_scalar, add]`）组件激活及 FlagTree JIT 入口非零 | 通过 |
| T05 | 精度双侧 `inspect --verify` 完整（各 129 blob）、Oracle 31 边界零失配、`first_divergence` 有数值差异、`<root>.layers.9` 具备 ≥4 个 `replay_ready` 算子、未声明差异负例阻断 | 通过 |
| T06 | 同轴性能对照（`preset: perf`）双侧 `inspect` 与设备事件非空（各 8,037 条）、`device-comparison/1` 状态 `comparable` 含有效 delta、未声明差异负例阻断且零数值泄露 | 通过 |
| T07 | 原生对照算子 `aten::softmax.int` 完成 `replay prepare` / 双侧独立进程 `replay run` / `oracle.replay`（`valid=true`、双侧自复现全等、双输入输出 `digest_equal=true` / `max_abs=0.0`） | 通过 |
| T08 | FlagGems 路由算子 `aten::pow.Tensor_Scalar` 完成重放闭环（`valid=true`、双侧自复现全等、`cmp` 实测路由观测 `pow_tensor_scalar` 零错误、关联性能 Store） | 通过 |
| T09 | 精度双 Store + 重放双 Store 联合 `delivery publish/verify/restore` 恢复重跑 Oracle 报告一致；5 份原始与 3 份 `report render` 重绘 HTML 离线自洽 | 通过 |
| T10 | 容器移除，die 0/1 无残留进程，计算空闲且 HBM 回落 | 通过 |

环境为 `ascend-train-comm/v4/env/v0`（镜像 ID `9d3b597d60b6`），Python 3.11.15、torch 2.10.0+cpu、torch_npu 2.10.0、transformers 5.5.3、FlagTree 3.5.1；产品代码锁定为 `FlagPerf dev-1.0@039ed9a6`（推理包 `0.3.0`）。

## 实测指标与隔离重放结论

### 1. 同精度组件精度对照与性能对照（FlagGems `off` vs `on [pow_tensor_scalar, add]`）

| 维度 | 精度对照（`compare_accuracy.yaml`） | 性能对照（`compare_perf.yaml`） |
|---|---|---|
| 对照变量与声明 | `declare: auto` → `["flaggems", "include"]` | `declare: auto` → `["flaggems", "include"]` |
| 运行配置 | BF16、batch 1、eager、`warmup=0, forwards=1` | BF16、batch 1、eager、`warmup=1, forwards=3` |
| 关键取证量 | 双侧各 129 blob、31 层边界、`<root>.layers.9` 82 算子（13 `replay_ready`） | 双侧各 8,037 设备事件、22 项可比指标 |
| 路由与编译观测 | 第 9 层路由命中 `pow_tensor_scalar` 4 次、`add` 9 次；FlagTree JIT 9 次 | 同镜像、同 FlagTree 3.5.1、同硬件 die 0 |
| 核心观测结果 | `embed_tokens` 逐字节一致；首差异 `<root>.layers.0#0#out#0`（`max_abs=92.93`、`cos=-0.0070`），最终输出 `cos=-0.00064`（零 NaN/Inf） | 前向均值 `73.15 ms -> 158.14 ms`（`+116.2%`），吞吐 `13.67 -> 6.32 samples/s`；但 `compute_union_ns` `57.79 ms -> 54.71 ms`（`-5.3%`），采集窗口增量落于 `blank_ns`（`5.09 s -> 36.92 s`） |
| 未声明差异负例 | `not_comparable`，阻断字段 `["flaggems", "include"]`，0 行输出 | `not_comparable`，原因 `["workload_identity:different"]`，零数值 delta |

> **关于 `FlagGems` 冷启动/运行期波动的实测记录**：本轮中性能对照 `cmp` 三次前向输出摘要在 `6a527c58...`（第 1、3 次）与 `c50f3da2...`（第 2 次）间出现波动，而无预热精度对照首次前向出现大幅偏移（`cos=-0.0070`），原生 `ref` 全部 4 次前向则逐字节恒定为 `187d6cb9...`。该现象与第二批观测到的 `FlagTree 3.5.1 + FlagGems (libentry` 事件计时回退`)` 非确定性一致，由工具链如实取证并交付算子/编译方向排查，详见[对比解读](../../delivery/ascend910c-comm-telemetry-replay-r3/COMPARISON.md)与[已知限制](../../delivery/ascend910c-comm-telemetry-replay-r3/LIMITATIONS.md)。

### 2. 双算子隔离重放结果（`<root>.layers.9`，关联双侧性能 Store）

| 重放对象 | 输入侧 | 有效性 / 双侧自复现 | `cmp` 实际路由观测 | `digest_equal` | `max_abs` | `relative_l2` | `ulp_max` | 性能链接 | 归因判定 |
|---|---|---|---|---|---:|---:|---:|---:|---|
| 原生对照 `aten::softmax.int/0/0#0` | `ref` 输入 | `valid` / 双侧 `true` | `observed = []`（原生） | `true` | `0.0` | `0.0` | `0` | 2 | 自身引入误差为零，属上游传播 |
| 原生对照 `aten::softmax.int/0/0#0` | `cmp` 输入 | `valid` / 双侧 `true` | `observed = []`（原生） | `true` | `0.0` | `0.0` | `0` | 2 | 自身引入误差为零，属上游传播 |
| 路由算子 `aten::pow.Tensor_Scalar/0/0#0` | `ref` 输入 | `valid` / 双侧 `true` | `pow_tensor_scalar`（0 错） | `false` | `28.0` | `7.654e-7` | `7` | 2 | 算子自身引入浮点舍入差异（≤7 ULP） |
| 路由算子 `aten::pow.Tensor_Scalar/0/0#0` | `cmp` 输入 | `valid` / 双侧 `true` | `pow_tensor_scalar`（0 错） | `false` | `0.00342` | `1.979e-7` | `7` | 2 | 算子自身引入浮点舍入差异（≤7 ULP） |

### 3. 归档恢复与清理

- **4-Store 联合可搬运归档**：`delivery publish` 将精度 `ref/cmp` 与 `pow.Tensor_Scalar` 重放 `ref/cmp` 共 4 个 Store 打包为 `46` 文件、`71,641,984 B`（`verified`）。独立恢复至新目录后按 `manifest.json` 的 `run_id` 重跑 `flagprof report oracle --replay-ref-run --replay-cmp-run`，`oracle.replay = ok`（2 行全 `valid`）、`oracle.layer = 31` 行完全一致。
- **离线 HTML 与清理**：精度 Oracle、性能对比、softmax 重放、pow 重放、恢复复算共 5 份原始 HTML 与 3 份 `report render` 重绘 HTML 均离线自洽且区块记录数逐项一致。容器彻底移除，die 0 HBM `3151 -> 3152 MiB`、die 1 HBM `2893 -> 2893 MiB`，零残留进程、AI Core 0%。

## 如何核验

1. 获取并校验第三批离线交付包 `ascend910c-comm-telemetry-replay-r3.tar.gz`（大小、SHA-256 与获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后依次打开 `reports/comp-accuracy/report.html`、`reports/comp-perf/report.html`、`reports/comp-replay-softmax/report.html` 与 `reports/comp-replay-pow/report.html`，核对组件精度/性能对照、路由命中与双算子重放隔离面板。
2. 对照 `artifacts/components-replay/metrics.json` 与两组未声明差异负例 `negative-undeclared-oracle`、`negative-undeclared-perf`。
3. 使用 `artifacts/components-replay/archive-accuracy-replay`（46 文件，71,641,984 B）在无 NPU 机器执行 `flagprof delivery verify`、`delivery restore` 与 `flagprof report oracle --replay-ref-run --replay-cmp-run` 独立复现 31 层对照与 `pow.Tensor_Scalar` 算子重放报告。节点完整原始日志位于 `npu1-25:/tmp/components-replay-ascend910c-20261220-130134-j3pe2lpi`，仓内仅存轻量摘要。
