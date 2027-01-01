# 昇腾 910C 厂商 Toolkit（MindCluster ToolBox 26.1.0 + npu-smi + HCCL）验收记录

**达标，9/9 项通过。** 遵循团队基座发版说明的“宿主诊断留宿”原则（不向非特权训练/推理容器开放 `--privileged` 或 `/dev/davinci_manager` 诊断权限）与 2026-12-19 单 die 门禁规则，在 `npu1-25` 宿主机（普通用户 `kzhang520`、非 root、零特权容器）按第四批锁定提交 `FlagPerf dev-1.0@840971be`（PR #22 仅修改 `operation/`，`git diff 039ed9a6..840971be -- base` 为空，故本项真机实测沿用 `039ed9a6` 等价 `base/` 产物；`840971be` 离线 `base/toolkits/_common/ascend/A3/tests` 80/80 全绿），对同卡 2 枚空闲 die（物理 die 0、1，对应逻辑 card 0 双 die）执行官方 `evidence_runner.py` 全部 **13 项厂商工具链用例**与官方 `generate_toolkit_report.py` 报告生成。全部 **13/13 项用例**均达到 `measurement_status = passed`、运行前后健康检查 `pre = passed` / `post = passed`、4 项 DMI 硬件专项诊断（`aiflops`、`bandwidth`、`hbm`、`signalQuality`）全部 `passed`、HCCL AllReduce 14 档消息尺寸（8 KiB–64 MiB）`14/14` 数值校验通过，产出官方主报告 `report.md`（17,048 B）、监控专报 `report_monitor.md`（153,266 B）与 18 张 SVG 图表。

**如实记录的平台观测边界**：`manifest.json` 汇总状态为 `partial`（非失败）。唯一原因是物理 die 0 与 die 1 为同卡双 die、经片间 **SIO** 链路互联，而 `interconnect-P2P_intraserver` 与 `interconnect-MPI_intraserver` 的运行时监控明确记录 `"selected topology contains SIO routes; locked CANN 9 stack exposes no dynamic SIO bandwidth counter"`，使两项机内互联用例的 `monitoring_status` 记为 `partial`（两项的测量值与 `signalQuality` 诊断均为 `passed`）。

[机器摘要](evidence/summary.json) · [版本锁](../../delivery/ascend910c-base-toolkit-op-r4/versions.json) · [环境准备](env/README.md) · [跨模块对照](../../delivery/ascend910c-base-toolkit-op-r4/COMPARISON.md) · [已知限制](../../delivery/ascend910c-base-toolkit-op-r4/LIMITATIONS.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 宿主机、宿主机 MindCluster ToolBox `≥ 26.1.0`（本批使用 `/home/kzhang520/Ascend/toolbox` `26.1.0`）、宿主机 CANN `hccl_test/bin/all_reduce_test`、宿主机 `mpich-3.2.1`、宿主机 `npu-smi`（驱动 `26.1.1`）、Docker（用于单 die 门禁探针）、Git、tar、Python 3.9+（含 PyYAML，本批宿主机为 3.12.16）、FlagPerf 仓与 2 枚空闲 die。按[环境说明](env/README.md)准备后执行：

```bash
bash dev/performance/cases/toolkit-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。默认复验仅将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批归档结果。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定源码 `039ed9a6` 导出、探针镜像 ID 核对、宿主机 ToolBox 版本 ≥ 26.1.0、宿主机 `all_reduce_test` 与 `mpich-3.2.1` 就绪，且 `base/run.py toolkit run --dry-run` 静态计划生成通过 | 通过 |
| T02 | 910C 双 die 空闲门禁选卡（优先同卡相邻双 die）与官方 `run_host_preflight` 通过 | 通过 |
| T03 | 宿主机普通用户执行官方 `evidence_runner.py` 全部 13 项用例（开启 `--compute-monitor on`、`--data-movement-monitor on`、`--allow-disruptive-dmi`），产出 `manifest.json`（`schema_version = 3`）且运行前后健康检查 `pre/post` 均为 `passed` | 通过 |
| T04 | 4 项整卡算力用例（`BF16`、`FP16`、`FP32`、`INT8`）全部 `measurement_status = passed`、监控 `passed`、`aiflops` 诊断通过 | 通过 |
| T05 | 6 项显存与主存传输/时延用例（D2D 带宽、HBM 容量、H2D/D2H 带宽与时延）全部 `measurement_status = passed`、`bandwidth`/`hbm` 诊断通过 | 通过 |
| T06 | 2 项片间 P2P 用例（`P2P_intraserver` 带宽 + `P2P_intraserver-latency` 时延）全部 `measurement_status = passed`、`signalQuality` 诊断通过 | 通过 |
| T07 | `interconnect-MPI_intraserver`（`hccl_test all_reduce_test`，8 KiB–64 MiB）14 档消息尺寸 `14/14` 数值校验通过且带宽指标为正 | 通过 |
| T08 | 官方 `generate_toolkit_report.py` 生成完整主报告 `report.md`、监控专报 `report_monitor.md` 与全部 SVG 资产，`report_generation.status = passed` | 通过 |
| T09 | 退场后探针清理完毕，die 0/1 无残留进程、AI Core 归零且 HBM 回落至启动前基线 | 通过 |

执行环境为 `npu1-25` 宿主机非 root 模式：`FLAGPERF_EXECUTION_CONTEXT=host`、MindCluster ToolBox `26.1.0`（`/home/kzhang520/Ascend/toolbox`）、宿主机 CANN `8.5.0` `hccl_test` + `mpich-3.2.1`、`npu-smi 26.1.1`；第四批产品代码锁定为 `FlagPerf dev-1.0@840971be`（本项实测运行于 `039ed9a6`，`base/` 相对 `840971be` 零改动）。

## 执行架构与关键机制

1. **为什么采用宿主机非 root 路径而非特权容器**：团队 2026-12-18 基座发版说明明确要求“宿主诊断留宿、训练/推理镜像不内置诊断工具且不以 `--privileged` 启动”。本样例在 `npu1-25` 上通过 `source /home/kzhang520/Ascend/toolbox/set_env.sh` 优先加载普通用户可读的 ToolBox `26.1.0`（避免回退到 `/usr/local/Ascend/toolbox` 中旧版 `7.2.RC1`），再加载宿主机 CANN `set_env.sh` 与 `/usr/local/mpich-3.2.1`，全程 `privileged_root = false`，无需 root 权限即可跑通全部 DMI 测量、4 项硬件诊断与 HCCL 测试。
2. **为什么选卡优先同卡双 die（0、1）且单次仅占 2 枚 die**：共享节点严禁无门禁占满 16 枚 die；`host.py` 在执行前通过 `npu-smi` 实时快照 + 单 die 探针核验锁定 2 枚空闲 die，向 `evidence_runner.py` 显式传递 `--device-ids 0,1 --selection-source device-ids`，既验证完整的单卡（双 die 整卡）算力、D2D、H2D/D2H、HBM 容量与片间 P2P/HCCL 能力，又不干扰同节点其他用户的容器。
3. **三状态独立记录语义**：`evidence_runner.py` 将 `measurement_status`（硬件实测结果）、`monitoring_status`（采集期间 `npu-smi` 硬件指标监控覆盖度）与 `diagnosis_status`（DMI 硬件诊断结论）分离记录，防止某项监控计数器缺失掩盖硬件测量通过，也不因测量通过而掩盖监控/诊断边界。

## 实测指标与诊断结果

### 1. 13 项昇腾厂商工具链实测明细（`npu1-25`，die 0、1）

| 用例 | 工具路径 | 实测值 / 范围（目标数） | 测量 / 监控 / 诊断 | 耗时 |
|---|---|---|---:|---:|
| `computation-BF16` | `ascend-dmi -f -t bf16`（整卡双 die） | **729.86 TFLOPS**（1） | `passed / passed / aiflops:passed` | 19.3 s |
| `computation-FP16` | `ascend-dmi -f -t fp16`（整卡双 die） | **752.06 TFLOPS**（1） | `passed / passed / aiflops:passed` | 12.0 s |
| `computation-FP32` | `ascend-dmi -f -t fp32`（整卡双 die） | **199.12 TFLOPS**（1） | `passed / passed / aiflops:passed` | 12.6 s |
| `computation-INT8` | `ascend-dmi -f -t int8`（整卡双 die） | **1,459.71 TOPS**（1） | `passed / passed / aiflops:passed` | 11.6 s |
| `main_memory-bandwidth` | `ascend-dmi --bw -t d2d` | **1,519.44 – 1,539.30 GB/s**（50） | `passed / passed / bandwidth:passed` | 216.5 s |
| `main_memory-capacity` | `npu-smi` / DMI HBM 规格 | **65,536 MB / die**（2） | `passed / passed / hbm:passed` | 3.0 s |
| `interconnect-h2d` | `ascend-dmi --bw -t h2d` | **59.73 – 59.98 GB/s**（2） | `passed / passed / bandwidth:passed` | 54.7 s |
| `interconnect-d2h` | `ascend-dmi --bw -t d2h` | **42.19 – 42.39 GB/s**（2） | `passed / passed / bandwidth:passed` | 53.8 s |
| `interconnect-h2d-latency` | `ascend-dmi -l -t h2d` | **728.73 – 831.63 ns**（8） | `passed / not-run / not-run` | 47.0 s |
| `interconnect-d2h-latency` | `ascend-dmi -l -t d2h` | **754.45 – 821.38 ns**（8） | `passed / not-run / not-run` | 46.5 s |
| `interconnect-P2P_intraserver` | `ascend-dmi --bw -t p2p`（die 0 ↔ 1，SIO） | 单向 **198.62 GB/s** / 双向 **372.99 GB/s**（2） | `passed / partial* / signalQuality:passed` | 20.3 s |
| `interconnect-P2P_intraserver-latency` | `ascend-dmi -l -t p2p`（die 0 ↔ 1，SIO） | **510.12 ns**（1） | `passed / not-run / signalQuality:passed` | 8.0 s |
| `interconnect-MPI_intraserver` | `hccl_test/bin/all_reduce_test`（8 KiB–64 MiB） | **0.123 – 117.34 GB/s**（`14/14` 校验通过） | `passed / partial* / not-run` | 20.0 s |

> **关键读数边界**：
> - **`computation-*` 为整卡（双 die 合并）算力**：ToolBox 26.1.0 在 910C/A3 上以物理卡粒度输出 `ascend-dmi -f` 算力（FP16 `752.06 TFLOPS`、BF16 `729.86 TFLOPS`、INT8 `1,459.71 TOPS`、FP32 `199.12 TFLOPS`），相当于 2 枚 die 的硬件峰值汇总；对比 Base Benchmark 单 die 算力（FP16 `297.10` / BF16 `298.59 TFLOPS`）时必须先对齐“单 die vs 整卡双 die”与“Torch-FL 框架 GEMM vs DMI 原生微基准”两个口径（详见[跨模块对照](../../delivery/ascend910c-base-toolkit-op-r4/COMPARISON.md)）。
> - **`partial*` 监控原因**：die 0 与 die 1 属同卡 SIO 互联，当前驱动/CANN 栈不暴露动态 SIO 带宽硬件计数器，故两项互联用例的 `monitoring_status` 如实记录为 `partial`；若在跨卡 HCCS 拓扑（例如 die 0 与 die 2）复验，HCCS 计数器可独立观测。
> - **官方报告与图表资产**：`generate_toolkit_report.py`（`schema_version = 6`）产出 `report.md`（17,048 B）、`report_monitor.md`（153,266 B）以及 18 张离线 SVG 图表（6 张指标总览图 + 12 张硬件监控时序曲线图）。

### 2. 健康检查与退场清理

- **运行前后健康检查**：`manifest.health.pre = passed`、`manifest.health.post = passed`；4 项专项诊断 `aiflops`、`bandwidth`、`hbm`、`signalQuality` 均为 `passed`。
- **退场清理**：探针容器全部移除，die 0 HBM `3,149 -> 3,146 MiB`、die 1 HBM `2,888 -> 2,890 MiB`，两枚 die 进程数归零、AI Core 0%、健康状态 `OK`。

## 如何核验

1. 获取并校验第四批离线交付包 `ascend910c-base-toolkit-op-r4.tar.gz`（大小、SHA-256 与获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后查看 `reports/toolkit/report.md`、`reports/toolkit/report_monitor.md` 及 `reports/toolkit/report-assets/` 下的 18 张 SVG 图表。
2. 对照 `artifacts/toolkit/metrics.json`、`artifacts/toolkit/manifest.json`、`artifacts/toolkit/dry-run.json` 与 `artifacts/toolkit/before.log` / `after.log`，核验 13 项实测值、14 档 HCCL 数值校验、4 项 DMI 诊断结论与退场状态。
3. 在 `npu1-25` 上按[环境说明](env/README.md)直接复跑 `bash dev/performance/cases/toolkit-ascend910c/run.sh` 即可端到端复验。节点完整原始日志位于 `npu1-25:/tmp/toolkit-ascend910c-20261220-170523-ee8r8moh`，仓内仅存轻量摘要。
