# 第三批三组对照与算子隔离重放解读

本批在 `npu1-25` 的团队现行锁定镜像（`ascend-infer-vllm/v2/env/v0` 与 `ascend-train-comm/v4/env/v0`）上验证了三类跨维度对照与隔离能力：**F04 双卡通信后端对照（HCCL vs FlagCX）**、**F05 遥测采集拓扑对照（宿主机 DCMI vs 容器内 DSMI）**、**F06 组件精度/性能对照与双算子隔离重放（FlagGems off vs on）**。

## 1. F04 · 双卡 TP2 通信后端对照（HCCL vs FlagCX）

同节点同板卡物理 die 0/1、同镜像 `v4/env/v0`、同模型 `Qwen3-Embedding-0.6B`（BF16、batch 1、eager、`warmup=1, forwards=2`）、唯一变化量为通信后端（`declare: ["comm_backend", "communication"]`）：

| 维度 | HCCL 原生（`ref`） | FlagCX（`cmp`，`62fe6153`） | 观察与解读 |
|---|---|---|---|
| 输出数值一致性 | `51accf4e87cf...`（rank 0/1 一致） | `51accf4e87cf...`（rank 0/1 一致） | 双后端 4 rank 产出逐字节完全一致 |
| 模型 AllReduce 配对与设备关联 | `168 / 168`，`linked` | `168 / 168`，`linked` | 56 次/前向 × 3 次前向全部精确对齐，控制面调用分离（各 2 条） |
| rank 0 前向均时 / 吞吐 | `112.61 ms` / `8.88 samples/s` | `117.18 ms` / `8.53 samples/s` | FlagCX 前向均时 `+4.1%` |
| rank 1 前向均时 / 吞吐 | `120.00 ms` / `8.33 samples/s` | `116.27 ms` / `8.60 samples/s` | FlagCX 前向均时 `-3.1%`（两后端端到端耗时接近） |
| 168 次 AllReduce 跨 rank 累计（min / max） | `68.28 ms` / `300.83 ms`（中位差 `981 us`） | `30.93 ms` / `66.34 ms`（中位差 `84 us`） | 双后端单次通信下界接近（中位 min `150.6 vs 146.4 us`），本次运行中 FlagCX 两卡到达偏斜明显更小 |
| 未声明差异负例 | — | — | 空声明 `differences: []` 阻断为 `not_comparable`，零数值泄露 |

## 2. F05 · 宿主机 DCMI 全指标 vs 容器内 DSMI 降级对照

同硬件 die 0、同锁定推理容器 `ascend-infer-vllm/v2/env/v0`（`runtime: runc`，不含 `npu-smi`），对比两种遥测部署边界：

| 维度 | 宿主机 `watch`（DCMI `26.1.1`） | 容器内探测（DSMI） | 工程意义 |
|---|---|---|---|
| 探得设备指标数 | 17 项核心设备指标（节点会话共 23 条序列） | 5 项基础指标 | 宿主机 DCMI 完整覆盖频率、7 引擎活跃度、板级功耗与进程显存 |
| 板级功耗 `card:0 power.draw` | `152.3 -> 176.3 W`（`+24.0 W`），支持 `measure` 阶段 `311.34 J` 梯形积分能耗估算 | 明确标为不可用（未建立整卡功率域） | 910C 整卡双 die 共用功率域（`includes_other_chips=true`），按契约不强行折算 `joules_per_token` |
| 算力主频 `clock.compute` | `800 -> 1,800 MHz`（`clock.compute.max = 1,800 MHz`） | 不可用 | 完整捕获真实推理负载触发的 NPU 升频 |
| 跨容器进程显存 `process.device_memory` | `116 -> 1,384 MiB`（`proc:4026567250:245:509707782/chip:0`） | 明确标为不可用（DSMI 未枚举进程） | 经 `SO_PEERCRED` 同 UID + `/proc/<pid>/ns/pid` + `NSpid` 反查，无需放宽容器特权即可将容器内推理进程精确归因到物理 die 0 |

## 3. F06 · FlagGems 组件对照与双算子隔离重放

同镜像 `v4/env/v0`、同 die 0、同 BF16、同 FlagTree 3.5.1，唯一变化量为 `FlagGems` 开关与白名单（`off` vs `on [pow_tensor_scalar, add]`）：

1. **性能增量来源定位（设备算力 vs 主机侧空白）**：性能对照（`warmup=1, forwards=3`）中，`cmp` 前向均值由 `73.15 ms` 升至 `158.14 ms`（`+116.2%`），采集总窗口由 `5.15 s` 升至 `36.97 s`（`+617.6%`）；但设备纯计算并集时长 `compute_union_ns` 反由 `57.79 ms` 降至 `54.71 ms`（`-5.3%`），增量几乎全部落入采集空白 `blank_ns`（`5.09 s -> 36.92 s`），直接指向主机侧 Python 封装及 Triton `libentry` 调度/编译开销，而非 NPU 核函数算力退化。
2. **整网精度偏差与运行期波动取证**：无预热精度对照（`warmup=0`）中，`<root>.embed_tokens` 一致，`<root>.layers.0` 首次出现大幅偏移（`max_abs=92.93`、`cos=-0.0070`），最终输出 `cos=-0.00064`（零 NaN/Inf）；同次实验的性能对照（`warmup=1`）中，原生 `ref` 3 次前向输出摘要恒定（`187d6cb9...`），而 `cmp` 3 次前向摘要在 `6a527c58...`（第 1、3 次）与 `c50f3da2...`（第 2 次）之间波动。这与第二批试跑中观测到的 `FlagTree 3.5.1 + FlagGems (libentry` 事件计时回退`)` 非确定性现象一致，属底层组件栈待排查问题。
3. **双算子隔离重放如何区分“传播误差”与“自身引入误差”**：
   - 在 `<root>.layers.9` 的 13 个 `replay_ready` 算子中，对未路由 `FlagGems` 的原生算子 **`aten::softmax.int`** 执行双输入重放，两侧自复现均逐字节一致（`self_reproduction.digest_equal=true`），且同一输入在两侧执行产出 **`max_abs = 0.0`、`ulp_max = 0`**，证明 `softmax` 零自引入误差，其层内差异纯属上游传播。
   - 对路由至 `FlagGems` 的 **`aten::pow.Tensor_Scalar`** 执行双输入重放，`cmp` 侧实测路由观测准确记录 `pow_tensor_scalar`（零观测错误）、双侧自复现均逐字节一致，而在**完全相同的输入张量**下两侧输出稳定存在 **`7 ULP`** 浮点舍入差异（`ref` 输入侧 `relative_l2 = 7.654e-7`，`cmp` 输入侧 `relative_l2 = 1.979e-7`），且每条重放记录关联到两侧性能 Store（`performance_links = 2`），实现了“整网首差异 → 层内算子筛选 → 纯算子同输入隔离 → 路由与性能双向关联”的完整闭环。

[F04 报告](../../cases/comm-tp2-ascend910c/REPORT.md) · [F05 报告](../../cases/telemetry-ascend910c/REPORT.md) · [F06 报告](../../cases/components-replay-ascend910c/REPORT.md)
