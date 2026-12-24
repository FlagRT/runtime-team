# F02 两组 910C Oracle 精度对照结果解读

**两组分别验证了 Oracle 工具的两类核心判定路径：有差异定位（A 组）与同精度组件一致确认（B 组）。** 两组均在 `npu1-25` 物理 die 0 上使用同一份 `Qwen3-Embedding-0.6B` 模型和同一条输入（`FlagPerf inference quickstart sample.`，batch 1、eager、forwards 1），分别保存 129 个完整张量 blob 并覆盖全部 31 个层边界与 `<root>.layers.0` 内 82 个算子调用。

| 观察项 | A 华为昇腾官方推理基座（跨精度对照） | B 训练基座内的推理（组件开关对照） |
|---|---|---|
| 对照变量 | `ref: float32` vs `cmp: bfloat16` | `ref: flaggems=off` vs `cmp: flaggems=on [mul, rsqrt]` |
| 固定控制项 | 同 910C die 0、同厂商 Triton 3.2.0、FlagGems 关闭 | 同 910C die 0、同 BF16、同 FlagTree 3.5.1 |
| 差异声明（`declare`） | `["dtype"]`（自动放宽派生 `oracle_id`） | `["flaggems", "include"]`（`declare: auto` 推导） |
| 配对张量 / 层边界 | 129 / 31（全部 `full`） | 129 / 31（全部 `full`） |
| 首个数值差异边界 | `<root>.layers.0#0#out#0`（`embed_tokens` 一致） | 无（31 边界与 82 算子逐字节一致） |
| 第 0 层算子面板 | 82 算子，`partial`（5 次 `to.dtype` 配置不同、2 次残差生产者不同） | 82 算子，`ok`（82/82 等输入，路由归因 `mul` 14、`rsqrt` 4） |
| 最终 1×1024 向量差异 | `max_abs = 0.001966`、`relative_l2 = 0.015858`、`cos = 0.999874` | `max_abs = 0.0`、`relative_l2 = 0.0`、`cos = 1.0` |
| 未声明差异负例 | 阻断为 `not_comparable`，阻断字段 `["dtype", "oracle_id"]` | 阻断为 `not_comparable`，阻断字段 `["flaggems", "include"]` |

## 关键机制与现场观察

1. **A 组如何追到误差源头**：`embed_tokens` 输出数值完全一致（模型权重原始为 BF16 可精确表示），进入 `layers.0` 后 RMSNorm 在 FP32 中完成 `pow -> mean -> add -> rsqrt`（均无误差），随后在 `<root>.layers.0#0#op:aten::to.dtype/1/0#0` 将结果写回目标精度时，`ref` 保持 FP32、`cmp` 截断为 BF16，首次产生 `max_abs = 0.007805` 舍入误差并沿残差链路传播至 `layers.27`；最终经归一化输出收束到余弦相似度 `0.999874`。
2. **B 组验证了什么**：在同镜像、同卡、同 BF16、同 FlagTree 3.5.1 下，`cmp` 侧 FlagTree 记录 498 次 JIT 入口、第 0 层 18 次算子调用按路由表准确归因至 FlagGems `mul`（14 次）与 `rsqrt`（4 次）。本次正式复验中 31 个层边界与 82 个算子全部逐字节相等，验证了“声明差异放行、零差异确认、未声明阻断”的完整闭环。
3. **前期试跑观测到的非确定性风险（需如实保留）**：在正式复验前的单次 B 组试跑（`20261215-212803`）中，`FlagGems` 首次执行 Triton autotune（`libentry.py` 走事件计时回退路径）曾出现 `position_embeddings[1]`（RoPE `sin`）全零，导致 `layers.0` 相对 L2 误差 `0.2786`、`layers.1` 出现 `4,096` 个 NaN、`layers.2..27` 与输出全 NaN；该次试跑中 `FlagPerf` Oracle 完整捕获并定位到该输入与首差异层及 4 个 `replay_ready` 算子。因此本次正式复验的零差异证明工具链在正常与异常两类场景下均能如实取证，不构成对 `FlagTree 3.5.1 + FlagGems(mul, rsqrt)` 算子栈长期确定性的认证。

[A 摘要](../../cases/oracle-ascend910c/evidence/native/summary.json) · [B 摘要](../../cases/oracle-ascend910c/evidence/components/summary.json) · [F02 验收报告](../../cases/oracle-ascend910c/REPORT.md)
