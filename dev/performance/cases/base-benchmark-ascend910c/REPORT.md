# 昇腾 910C Base Benchmark（10 项原生基准 + 5 项不支持项静态跳测）验收记录

**达标（含 FlagCX 析构限制），8/8 项通过。** 在团队锁定训练/通信基座环境（`ascend-train-comm/v4/env/v0`，镜像 ID `9d3b597d60b6`，挂载 `FlagCX@62fe6153`，内置 `Torch-FL 0.1.0@162582d6`、`FlagGems@f7ae8e6b`、`FlagTree 3.5.1@15ec1a6c`、`flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`、`cann-shmem 1.6.0`）的 910C 双 die（物理 die 0、1）上，通过 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 启用 Torch-FL 后端（`PrivateUse1 = "flagos"`），按第四批锁定提交 `FlagPerf dev-1.0@840971be`（PR #22 仅修改 `operation/`，`git diff 039ed9a6..840971be -- base` 为空，故本项真机实测沿用 `039ed9a6` 等价 `base/` 产物；`840971be` 离线零 NPU `base/tests` 534 项全绿）完成全部 **15 项 Base Benchmark 契约**的覆盖：10 项 910C 支持用例真机实测（4 项单 die 算力、3 项单 die 显存/主存传输、1 项高风险隔离 HBM 容量 OOM 探测、2 项双 die `flagos`/FlagCX 机内通信），以及 5 项 910C 不支持用例（`FP64`、`FP8`、`TF32`、`MPI_interserver`、`P2P_interserver`）的官方 `base/run.py --dry-run` 静态跳测与原因校验。全部 10 项真机用例均达到 `measurement_status = passed`、`fallback_count = 0`、`report_generation = passed`、`host_postflight = passed` 且产出完整官方 `report.md` 与宿主机 `npu-smi` 监控曲线 SVG。

**实测暴露的跨组件真实缺陷（已定位到源码行号）**：在双 die `flagos` 通信用例（`interconnect-MPI_intraserver` 与 `interconnect-P2P_intraserver`）中，两卡均完整跑通预热、数值正确性校验（`AllReduce SUM expected=3`）、计时迭代并输出 `[FlagPerf Result]`，随后在 `dist.destroy_process_group()` 退出析构阶段稳定触发 `free(): invalid pointer` / `Signal 6 (SIGABRT)`。经核对挂载源码确认根因为 `FlagCX@62fe6153` 的 B 线析构缺陷（`plugin/torch/flagcx/src/backend_flagcx.cpp:413-414` 与 `:333`），FlagPerf 如实记录为 `execution_status = failed` + `measurement_status = passed`，本报告不做掩盖并给出解除条件。

[机器摘要](evidence/summary.json) · [版本锁](../../delivery/ascend910c-base-toolkit-op-r4/versions.json) · [环境准备](env/README.md) · [跨模块对照](../../delivery/ascend910c-base-toolkit-op-r4/COMPARISON.md) · [已知限制](../../delivery/ascend910c-base-toolkit-op-r4/LIMITATIONS.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 节点、Docker Compose v2、Git、tar、npu-smi、Python 3.9+（含 PyYAML，本批实测宿主机为 3.12.16）、团队锁定训练/通信镜像 `ascend-train-comm/v4/env/v0`、基线仓、FlagPerf 仓、`FlagCX@62fe6153` 与 2 枚空闲 die。按[环境说明](env/README.md)准备后执行：

```bash
bash dev/performance/cases/base-benchmark-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。默认复验仅将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批归档结果。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定源码导出（`840971be`，`base/` 与 `039ed9a6` 逐字节一致）、团队基线文件校验值、干净 `FlagCX@62fe6153` 与镜像 ID 匹配；官方 `base/run.py --dry-run` 校验 10 项 `applicable` 与 5 项 `skipped`（含跳测原因） | 通过 |
| T02 | `baseline.py check` 启动前后双核对通过、团队容器 `v4/env/v0` 达到 `running healthy` 且运行镜像一致 | 通过 |
| T03 | 容器内 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 激活 Torch-FL（`PrivateUse1 = flagos`），核验 `torch_fl 0.1.0`、`flag_gems`（含 `scaled_mm`）、`flagtree 3.5.1`、`flagcx 0.13.0` 与 4 个固化组件版本并通过真实矩阵乘烟测 | 通过 |
| T04 | 4 项单 die 算力用例（`FP16`、`BF16`、`FP32`、`INT8`）全部 `exec=passed`、`meas=passed`、`fallback=0`、`report=passed`、`host_postflight=passed` 且指标为正 | 通过 |
| T05 | 3 项单 die 显存与主存传输用例（`main_memory-bandwidth`、`interconnect-h2d`、`interconnect-d2h`）全部 `exec=passed`、`meas=passed`、`fallback=0`、`report=passed`、`host_postflight=passed` | 通过 |
| T06 | 高风险单 die OOM 容量探测（`main_memory-capacity`）`exec=passed`、`meas=passed`、`fallback=0`、实测容量 ≥ 50 GiB 且 HBM 无泄露 | 通过 |
| T07 | 2 项双 die `flagos`/FlagCX 通信用例（`MPI_intraserver` 默认配置 + `P2P_intraserver` `case_config.smoke.yaml`）双 rank 全部 `meas=passed`、`fallback=0`、`report=passed`、`host_postflight=passed`，`MPI_intraserver` 双 rank `AllReduce SUM expected=3` 通过，退出阶段若出现非零返回则精确断言仅为 `FlagCX@62fe6153` 析构 `SIGABRT` | 通过 |
| T08 | 容器移除，die 0/1 无残留进程，AI Core 归零且 HBM 回落至启动前基线 | 通过 |

环境为 `ascend-train-comm/v4/env/v0`（镜像 ID `9d3b597d60b6`），Python 3.11.15、torch 2.10.0+cpu、torch_fl 0.1.0、flag_gems `f7ae8e6b`、flagtree `0.6.0+ascend.git15ec1a6c`、triton 3.5.1、`FlagCX@62fe6153`（源码路径 `/workspace/FlagCX/plugin/torch/flagcx`）；第四批产品代码锁定为 `FlagPerf dev-1.0@840971be`（本项实测运行于 `039ed9a6`，`base/` 相对 `840971be` 零改动）。

## 执行架构与关键机制

1. **为什么在锁定训练基座中额外设置 `TORCH_DEVICE_BACKEND_AUTOLOAD=0`**：`v4/env/v0` 镜像默认走 A 线（`torch_npu` 自动加载并注册 `npu` 后端），而 FlagPerf 的 Base Benchmark Ascend 驱动（`FlagPerf/base/benchmarks/drivers/ascend.py`）走 B 线（Torch-FL 注册 `PrivateUse1 = "flagos"`，并配合 `FlagGems` + `FlagCX`）。依照 `dev/stack.lock.910c.v4.yaml`，在单次 `docker exec` 中声明 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 即可在不修改镜像与 compose 锁文件的前提下切换到 B 线，同时复用容器内已固化的 `Torch-FL 0.1.0`、`FlagGems`、`FlagTree 3.5.1` 和挂载的 `FlagCX@62fe6153`。
2. **为什么将只读导出的 FlagPerf 复制到容器 `/tmp/FlagPerf` 再执行**：`computation-INT8` 通过 `flag_gems.scaled_mm` 触发 `triton/backends/ascend/driver.py:280`，该 Triton 后端会在当前工作目录（即用例源码目录）下创建编译锁文件 `.lock`。若直接以 `:ro` 只读挂载执行会触发 `OSError: [Errno 30] Read-only file system`。验收脚本将干净 `git archive 039ed9a6` 经 `docker cp` 放入临时容器可写路径 `/tmp/FlagPerf` 并显式设置 `TRITON_CACHE_DIR=/tmp/flagrt-cache/triton`，既保持宿主机与源码仓完全只读零改动，又使 Triton/FlagGems 编译缓存隔离在临时容器内随退场销毁。
3. **宿主侧预检、监控与官方报告链路**：每个用例在宿主机执行官方 `AscendProvider.preflight()` / `postflight()` 与 `create_usage_monitor()`（采集物理 die 的 `npu-smi` 实时利用率、显存、温度与功耗），在容器内通过 `benchmark_worker.py --monitor-events` 写入计时起止边界事件，结束后在宿主机调用官方 `parse_benchmark_results()`、`aggregate_benchmark_status()` 与 `generate_benchmark_report()` 生成标准 `summary.json`、`benchmark-result.json`、`report.md` 及监控曲线 SVG。

## 实测指标与边界核验

### 1. 10 项 910C 支持用例真机实测明细（`npu1-25`，die 0 / die 0–1）

| 用例 | 物理 die | 负载配置（`ascend/case_config*.yaml`） | 实测指标 | 执行 / 测量 / 监控 | Fallback | 墙钟耗时 |
|---|---:|---|---|---|---:|---:|
| `computation-FP16` | 0 | GEMM `8192³`, warmup 100, iters 5000 | **297.10 TFLOPS** | `passed / passed / passed` | 0 | 42.2 s |
| `computation-BF16` | 0 | GEMM `8192³`, warmup 100, iters 5000 | **298.59 TFLOPS** | `passed / passed / passed` | 0 | 43.1 s |
| `computation-FP32` | 0 | GEMM `8192³`, warmup 100, iters 1000 | **134.13 TFLOPS** | `passed / passed / partial` | 0 | 33.3 s |
| `computation-INT8` | 0 | `flag_gems.scaled_mm` `8192³`→BF16, warmup 10, iters 100 | **194.17 TOPS** | `passed / passed / partial` | 0 | 41.1 s |
| `main_memory-bandwidth` | 0 | 4 GiB FP32 `tensor.clone()` 同步路径, warmup 2, iters 10 | **7.02 GB/s**（6.54 GiB/s） | `passed / passed / partial` | 0 | 41.0 s |
| `interconnect-h2d` | 0 | 4 GiB FP32 pinned H2D（复用目标缓冲）, warmup 10, iters 100 | **59.69 GB/s**（55.59 GiB/s） | `passed / passed / partial` | 0 | 35.8 s |
| `interconnect-d2h` | 0 | 4 GiB FP32 pinned D2H, warmup 10, iters 100 | **40.74 GB/s**（37.94 GiB/s） | `passed / passed / passed` | 0 | 38.2 s |
| `main_memory-capacity` | 0 | 阶梯真实分配直至 1 MiB OOM（`BOUND_REQUEST_BY_FREE_MEMORY=true`） | **65.31 GB**（60.83 GiB） | `passed / passed / partial` | 0 | 29.5 s |
| `interconnect-MPI_intraserver` | 0, 1 | `DIST_BACKEND=flagos`, 4 MiB AllReduce, warmup 10, iters 100 | Rank 0 **20.91 GB/s**（19.47 GiB/s）<br>Rank 1 **20.92 GB/s**（19.48 GiB/s） | `failed* / passed / partial` | 0 | 24.4 s |
| `interconnect-P2P_intraserver` | 0, 1 | `DIST_BACKEND=flagos`, `case_config.smoke.yaml`（4 MiB）, warmup 2, iters 10 | Rank 0 **15.78 GB/s**（14.70 GiB/s）<br>Rank 1 **15.81 GB/s**（14.72 GiB/s） | `failed* / passed / partial` | 0 | 25.1 s |

> **关键读数边界（避免误读）**：
> - **`main_memory-bandwidth = 7.02 GB/s` 不是 910C 硬件 HBM 峰值带宽**：由 `FlagPerf/base/benchmarks/main_memory-bandwidth/main.py:70-85` 与 `ascend/case_config.yaml:16-18` 可确认，该用例测的是锁定 Torch-FL 运行时上 4 GiB FP32 张量同步 `tensor.clone()` 的框架路径带宽（公式 `2 × 4 GiB × ITERS / elapsed`）；910C 硬件级 D2D HBM 带宽需对照 [Toolkit 报告](../toolkit-ascend910c/REPORT.md) 的 `ascend-dmi --bw` 读数，切勿直接混比（详见[跨模块对照](../../delivery/ascend910c-base-toolkit-op-r4/COMPARISON.md)）。
> - **`computation-FP16 / BF16`（~297–299 TFLOPS）为单 die 算力**：910C 单张物理卡含 2 枚 die，不可直接与 Toolkit `ascend-dmi -f` 的整卡双 die 汇总读数直接画等号。
> - **`interconnect-P2P_intraserver` 使用 `case_config.smoke.yaml`（4 MiB）**：按 FlagPerf 官方 `docs/ascend/p2p.md` 契约，该配置为 2 卡功能烟测而非大包峰值带宽认证，且原公式带双向 `2×` 系数。
> - **`monitoring_status = partial` 的原因**：7 项短窗口用例（有效计时窗口仅数秒至十余秒，总墙钟 24–41 s）内宿主机 `npu-smi` 轮询落在计时边界内的有效样本数低于 `passed` 阈值，但所有 10 项用例均成功产出了监控采样记录与 SVG 曲线，`host_postflight` 全部通过。

### 2. 双 die 通信用例析构异常的源码级归因（`failed*`）

两项双卡通信用例在 `torchrun` 进程退出时出现 `container_returncode = 1`（子进程 `exitcode: -6`），但**测量段与正确性校验均已完整结束**（`MPI_intraserver` 双 rank 均输出 `AllReduce SUM correctness passed; expected=3` 与 `[FlagPerf Result]`；`P2P_intraserver` 双 rank 均输出 `[FlagPerf Result]`）。

经核查挂载源码 `/workspace/FlagCX/plugin/torch/flagcx/src/backend_flagcx.cpp`（提交 `62fe6153852658f17e729a06be4da1c766201ef7`）：
- **代码事实**：在 `getStreamByIndex(0)`（第 375–421 行）中，A 线（已加载 `libtorch_npu.so`，如第三批 F04）会在第 395 行提前返回，不向 `flagcxStreams_` 插入成员地址；而在 B 线（`TORCH_DEVICE_BACKEND_AUTOLOAD=0` + `torch_fl`，未加载 `libtorch_npu.so`）下，函数落入第 413–414 行并将成员地址 `&acl_stream` 写入 `flagcxStreams_[0]`。
- **失效触发点**：当用例末尾执行 `dist.destroy_process_group()` 析构 `~flagcxBackend()`（第 333 行）时，循环调用 `devHandle_->streamDestroy(s.second)` 对非堆分配的 `&acl_stream` 执行 `free()`，从而触发 glibc `free(): invalid pointer` 并中止进程（`SIGABRT`）。
- **结论边界**：该缺陷属于 `FlagCX@62fe6153` 与 B 线（Torch-FL）组合的退出析构问题，不影响 A 线 `torch_npu`（F04 零报错），也不污染本次计时窗口内的通信测量值；FlagPerf 保持原样将 `execution_status` 标为 `failed`、将 `measurement_status` 标为 `passed`。解除条件已登记于[已知限制](../../delivery/ascend910c-base-toolkit-op-r4/LIMITATIONS.md)。

### 3. 5 项 910C 不支持用例静态跳测明细（`base/run.py --dry-run`）

| 用例 | 静态判定 | 官方跳测原因 |
|---|---|---|
| `computation-FP64` | `skipped` | 当前 Ascend 910C/A3 不支持本 Case 所需的原生 FP64 GEMM；Torch-FL 的 FP64 转 FP32 路径不能作为 FP64 算力结果 |
| `computation-FP8` | `skipped` | 当前 Ascend 910C/A3 不支持本 Case 所需的原生 FP8 GEMM；转为 FP16/BF16 计算不能作为原生 FP8 算力结果 |
| `computation-TF32` | `skipped` | TF32 Case 未原生适配 Ascend，暂时跳过；Ascend HF32 不在本 Case 的当前适配范围内 |
| `interconnect-MPI_interserver` | `skipped` | 跨机 AllReduce 不在当前 Ascend 单宿主统一入口的适配范围内；该入口固定 `nnodes=1` |
| `interconnect-P2P_interserver` | `skipped` | 跨机 P2P 不在当前 Ascend 单宿主统一入口的适配范围内；该入口固定 `nnodes=1` |

### 4. 资源隔离与退场清理

- 仅占用物理 die 0（单卡 8 项）与 die 0、1（双卡 2 项），未触碰同节点其他用户容器。
- 高风险 `main_memory-capacity` 在打满 60.83 GiB 触发 OOM 退出后 HBM 即刻释放；整批退场后容器彻底移除，die 0 HBM `3,151 -> 3,150 MiB`、die 1 HBM `2,889 -> 2,888 MiB`，两枚 die 进程数均为 0、AI Core 均为 0%、健康状态 `OK`。

## 如何核验

1. 获取并校验第四批离线交付包 `ascend910c-base-toolkit-op-r4.tar.gz`（大小、SHA-256 与获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后查看 `reports/base-benchmark/` 下全部 10 份官方 `report.md` 及宿主机监控 SVG 曲线。
2. 对照 `artifacts/base-benchmark/metrics.json`、`artifacts/base-benchmark/dry-runs.json`、`artifacts/base-benchmark/device.json` 与 `artifacts/base-benchmark/before.log` / `after.log`，核验 10 项实测指标、5 项跳测原因、零 fallback 与退场 HBM 基线。
3. 在 `npu1-25` 上按[环境说明](env/README.md)直接复跑 `bash dev/performance/cases/base-benchmark-ascend910c/run.sh` 即可端到端复验。节点完整原始日志位于 `npu1-25:/tmp/base-benchmark-ascend910c-20261220-165604-8mu02i4r`，仓内仅存轻量摘要。
