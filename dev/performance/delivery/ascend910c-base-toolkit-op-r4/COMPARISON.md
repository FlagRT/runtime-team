# 第四批跨模块实测对照与口径解读（Base Benchmark · 厂商 Toolkit · Operation）

本批在 `npu1-25` 上基于锁定产品代码 `FlagPerf dev-1.0@840971be`（PR #22 修复 `operation/runtime/__init__.py`，`base/` 相对 `039ed9a6` 零改动），分别在团队锁定训练/通信基座（`ascend-train-comm/v4/env/v0`，B1 与 O1）与宿主机非 root 诊断环境（ToolBox `26.1.0` + CANN `hccl_test`，B2）完成了 910C 物理 die 0/1 的全量实测。由于三个模块的**物理粒度、计时边界、软件栈与公式口径各不相同**，下表将关键读数并列对照，明确“为什么数字不同”以及“哪些数值不能直接相减或求比”。

## 1. Base Benchmark（Torch-FL 框架栈）vs 厂商 Toolkit（硬件微基准）

| 观测维度 | B1 Base Benchmark（`v4/env/v0`，Torch-FL `flagos`） | B2 厂商 Toolkit（宿主机 ToolBox `26.1.0` + HCCL） | 口径差异与工程解读 |
|---|---|---|---|
| **FP16 算力** | **297.10 TFLOPS**（单 die 0，`8192³` GEMM） | **752.06 TFLOPS**（整卡双 die 0+1，`ascend-dmi -f`） | 粒度为**单 die vs 双 die 整卡**；折合单 die 约 376.0 TFLOPS，Torch-FL 框架达成硬件峰值的 ~79.0% |
| **BF16 算力** | **298.59 TFLOPS**（单 die 0，`8192³` GEMM） | **729.86 TFLOPS**（整卡双 die 0+1，`ascend-dmi -f`） | 折合单 die 约 364.9 TFLOPS，Torch-FL 框架达成硬件峰值的 ~81.8% |
| **FP32 算力** | **134.13 TFLOPS**（单 die 0，`8192³` GEMM） | **199.12 TFLOPS**（整卡双 die 0+1，`ascend-dmi -f`） | Base FP32 默认未关闭 HF32；两套微基准输入形状与硬件数学模式独立，不可直接以比值定论 |
| **INT8 算力** | **194.17 TOPS**（单 die 0，`flag_gems.scaled_mm` → BF16） | **1,459.71 TOPS**（整卡双 die 0+1，`ascend-dmi -f`） | Base 走 Triton/FlagGems `scaled_mm` 含反量化输出 BF16，Toolkit 测纯硬件 INT8 矩阵引擎峰值，路径完全不同 |
| **显存 D2D 带宽** | **7.02 GB/s**（4 GiB FP32 同步 `tensor.clone()`） | **1,519.44 – 1,539.30 GB/s**（`ascend-dmi --bw -t d2d`，50 目标） | **严禁混比**：Base `main_memory-bandwidth` 测的是锁定 Torch-FL 的同步 `clone` 框架路径（见 `ascend/case_config.yaml:16-18`），Toolkit 测的是硬件级 HBM 峰值带宽 |
| **HBM 容量** | **65.31 GB（60.83 GiB）**（单 die 真实阶梯分配至 OOM） | **65,536 MB（64.00 GiB / die）**（设备报告总规格） | 差值 ~3.17 GiB 为系统/运行时/ACL 上下文常驻占用（启动前空闲 HBM 约 `3,151 MiB`），二者完全自洽 |
| **H2D 传输带宽** | **59.69 GB/s**（4 GiB pinned，复用目标缓冲） | **59.73 – 59.98 GB/s**（`ascend-dmi --bw -t h2d`） | **高度吻合（误差 < 0.5%）**，说明 Torch-FL pinned H2D 路径几乎无额外框架损耗 |
| **D2H 传输带宽** | **40.74 GB/s**（4 GiB pinned） | **42.19 – 42.39 GB/s**（`ascend-dmi --bw -t d2h`） | 高度一致（约 96.3% 硬件可达率）；Toolkit 另提供 H2D/D2H 时延（729–832 ns / 754–821 ns） |
| **机内双 die 集合通信** | **20.91–20.92 GB/s**（`flagos`/FlagCX 固定 4 MiB AllReduce） | **0.123 – 117.34 GB/s**（原生 `hccl_test` 8 KiB–64 MiB，14/14 校验） | Base 固定 4 MiB 轻载与 FlagCX 封装；Toolkit 扫描至 64 MiB 展现同卡 SIO 链路大包饱和带宽 |
| **机内双 die P2P** | **15.78–15.81 GB/s**（`case_config.smoke.yaml` 4 MiB 烟测，含 2× 公式） | 单向 **198.62 GB/s** / 双向 **372.99 GB/s**、时延 **510.12 ns** | Base 4 MiB 烟测仅验通路与 FlagCX P2P 正确性，非大包带宽认证；Toolkit 呈现同卡 SIO 物理峰值与亚微秒延迟 |

## 2. Operation（O1）：主机端耗时 vs NPU 设备核函数耗时（`nativetorch` vs `flaggems`）

在 `v4/env/v0` 的 `smoke` 负载下，全部 **126 对双路径均通过**的算子组合中，主机倍率范围 `0.07×–1.06×`，绝大多数小形状算子的同步主机中位耗时 `flaggems` 长于 `nativetorch`。通过官方 `--profiling timeline`（`msprof` + `MSTX`）将主机提交与 NPU 设备执行拆开观测，结论一目了然：

| 算子（`smoke`） | 路径 | 同步主机中位 | 实测 NPU 核函数 | 设备核函数并集（中位） | 主机侧非设备占比 |
|---|---|---:|---|---:|---:|
| `abs` FP32 | `nativetorch` | 21.16 us | `aclnnAbs_AbsAiCore_Abs` | **1.52 us** | ~92.8% |
| `abs` FP32 | `flaggems` | 166.29 us | `abs_func_kernel_rank_1` | **2.06 us** | ~98.8% |
| `bmm` FP16 | `nativetorch` | 25.77 us | `aclnnBatchMatMul_BatchMatMulNd_BatchMatMulV2` | **3.98 us** | ~84.6% |
| `bmm` FP16 | `flaggems` | 112.76 us | `bmm_kernel` | **2.00 us** | ~98.2% |

- **工程判断**：在 `bmm` FP16 上，FlagTree 3.5.1 编译的 `bmm_kernel` 在 NPU 硬件上反而比原生 `aclnnBatchMatMul` **快 49.7%**（`2.00 us` vs `3.98 us`）。当前主机端 4.4× 差距并非算子核函数性能落后，而是 `FlagGems` + `Triton` Python 侧封装/调度开销在小张量 `smoke` 形状下占主导。这一单算子微观测与第三批 F06 整网推理性能对照（设备计算并集下降 5.3%、耗时增量落入 `blank_ns`）相互印证。

## 3. Operation 52 算子全矩阵演进对照（旧 `0.2.0` 镜像 vs 团队锁定 `v4/env/v0`）

| 指标（52 算子 × 7 数据类型 × 双路径） | FlagPerf 历史 `0.2.0` 记录 | 本批锁定 `v4/env/v0` 实测（`e5195c7927e6`） | 变化定位 |
|---|---:|---:|---|
| 适用组合总数 / 不适用组合 | 308 / 420 | 308 / 420 | 目录契约完全一致 |
| `passed`（全部 / `nativetorch` / `flaggems`） | 277 / 141 / 136 | **280** / 141 / **139** | **`+3`**：`mm`（FP32/FP16/BF16 `flaggems`）全部转通 |
| `blocked`（全部 / `nativetorch` / `flaggems`） | 24 / 6 / 18 | **21** / 6 / **15** | **`-3`**：Triton `SPLIT_K` 参数冲突（3 项）完全消除 |
| `failed`（数值容差超限） | 5（全为 FP32 `nativetorch`） | 5（全为 FP32 `nativetorch`） | `addmm`/`bmm`/`linear`/`mm`/`mv` FP32 保持原样未放宽阈值 |
| `partial`（正确性过、路由不完整） | 2（`linear` FP16/BF16 `nativetorch`） | 2（`linear` FP16/BF16 `nativetorch`） | `F.linear` 组合派发行为一致 |

[B1 报告](../../cases/base-benchmark-ascend910c/REPORT.md) · [B2 报告](../../cases/toolkit-ascend910c/REPORT.md) · [O1 报告](../../cases/operation-ascend910c/REPORT.md)
