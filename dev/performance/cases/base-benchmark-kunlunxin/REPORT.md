# B1 · P800-A Base Benchmark

**达标**　10 项适用用例的测量、正确性与同窗监控全部原生通过（10/10 `passed`，全部生成监控与指标 SVG 图），5 项静态跳过；团队 v3 声明已原生内置，零临时补丁。

本格核验单轮功能。团队算子镜像在 6 号卡上完成设备预检和 FP32 最小样本，随后执行单卡测量与同 NUMA 双卡通信。10 项实测中，原生综合结果与监控状态均为 **10/10 `passed`**。下表的样本数只统计与测量窗口重叠的记录：持续型用例门槛为每卡 10 条（1 s 采样），搜索型容量用例（`MODE: capacity`）以 0.1 s 连续轮询 `xpu-smi` 并要求至少 1 条窗口重叠有效样本。

| 用例 | 本轮读数 | 每卡有效样本 | 原生综合结果 |
|---|---:|---:|---|
| FP32 | 113.55 TFLOPS | 20 | passed |
| FP16 | 253.00 TFLOPS | 21 | passed |
| BF16 | 245.03 TFLOPS | 22 | passed |
| INT8 | 492.52 TOPS | 18 | passed |
| H2D | 10.92 GB/s | 61 | passed |
| D2H | 11.81 GB/s | 56 | passed |
| 设备内存带宽 | 2,235.01 GB/s | 16 | passed |
| 设备内存容量 | 102.90 GB | 1（0.1 s 采样） | passed |
| 机内 MPI AllReduce | 28.89、28.89 GB/s | 28、28 | passed |
| 机内 P2P 单向 | 31.14、31.14 GB/s | 31、31 | passed |

容量测试在独占窗口内执行，逐步分配至 98,132 MiB，边界探测共记录 18 次受控 OOM；释放前后的核对以启动时为基准，可用量从 98,140 MiB 恢复到 98,140 MiB，0.114 s 探测窗口内采得 1 条真实重叠监控样本并生成监控 SVG 图。预约范围和截止时间见 `reservation.json`。`FlagPerf 2bd521ff` 为 P800 机内 MPI 与 P2P 正式用例补齐 `qualification` 规模（64M 元素、3000/3500 轮，窗口 27.88 s 与 30.17 s，保留 `case_config.smoke.yaml`），双卡每卡分别采得 28 与 31 条有效监控样本并均生成监控 SVG 图。另计的 FP32 最小样本（`smoke`，0.185 s）保留快速烟测定位，有效样本 1/10，原判 `partial`。

静态跳过的 5 项分别为 FP64、TF32、FP8 以及跨机 MPI、P2P。冻结栈的探测未确认 FP64 输出或 TF32 路由，FP8 接口返回未实现，当前入口限定单机。跳过项仅核验跳过依据。

`FlagPerf 2bd521ff` 已原生内置团队算子 v3 的三份环境声明（`base/configs/kunlunxin_p800_team_v3.yaml` 与 `base/vendors/kunlunxin/xpytorch_2.9_p800_team_v3/`），验收过程只读核验声明哈希（`patched=false`，无 `environment.patch`），摘要见 `environment.json`。17 份 `*-results-transfer.json` 记录 589 个文件的逐项回存与临时目录清理。可从 `benchmark-results.json` 定位每项指标，再对照 `results/<用例名>/report.md` 和 `report_monitor.md`。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/base-benchmark-kunlunxin/run.sh
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| runtime | kunlun-operator-runtime/v3/env/v0 | 6 → /dev/xpu5 → 0000:b6:00.0, 7 → /dev/xpu6 → 0000:bb:00.0 | 2026-12-30T21:18:58+08:00 至 2026-12-30T21:27:37+08:00 |

本格修复已通过 [PR #26](https://github.com/FlagRT/FlagPerf/pull/26) 合入 [FlagPerf dev-1.0@40c52e9b](https://github.com/FlagRT/FlagPerf/tree/40c52e9be5676d42d5cb1bb57bba4b48a88bed0b)（Tag [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)）；真机执行锚定其直接祖先 `2bd521ff`（与 `v0.3.2` 零功能代码差异），完整版本锁定见[固定版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **84/84** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| runtime | `identity.reports` | 通过 |
| runtime | `identity.cleanup` | 通过 |
| runtime | `identity.identity` | 通过 |
| runtime | `smoke.reports` | 通过 |
| runtime | `smoke.cleanup` | 通过 |
| runtime | `smoke.identity` | 通过 |
| runtime | `smoke.measurement` | 通过 |
| runtime | `smoke.monitor_evidence` | 通过 |
| runtime | `smoke.charts` | 通过 |
| runtime | `computation-FP64.reports` | 通过 |
| runtime | `computation-FP64.skipped` | 通过 |
| runtime | `computation-TF32.reports` | 通过 |
| runtime | `computation-TF32.skipped` | 通过 |
| runtime | `computation-FP8.reports` | 通过 |
| runtime | `computation-FP8.skipped` | 通过 |
| runtime | `interconnect-MPI_interserver.reports` | 通过 |
| runtime | `interconnect-MPI_interserver.skipped` | 通过 |
| runtime | `interconnect-P2P_interserver.reports` | 通过 |
| runtime | `interconnect-P2P_interserver.skipped` | 通过 |
| runtime | `computation-FP32.reports` | 通过 |
| runtime | `computation-FP32.cleanup` | 通过 |
| runtime | `computation-FP32.identity` | 通过 |
| runtime | `computation-FP32.measurement` | 通过 |
| runtime | `computation-FP32.monitor_evidence` | 通过 |
| runtime | `computation-FP32.charts` | 通过 |
| runtime | `computation-FP16.reports` | 通过 |
| runtime | `computation-FP16.cleanup` | 通过 |
| runtime | `computation-FP16.identity` | 通过 |
| runtime | `computation-FP16.measurement` | 通过 |
| runtime | `computation-FP16.monitor_evidence` | 通过 |
| runtime | `computation-FP16.charts` | 通过 |
| runtime | `computation-BF16.reports` | 通过 |
| runtime | `computation-BF16.cleanup` | 通过 |
| runtime | `computation-BF16.identity` | 通过 |
| runtime | `computation-BF16.measurement` | 通过 |
| runtime | `computation-BF16.monitor_evidence` | 通过 |
| runtime | `computation-BF16.charts` | 通过 |
| runtime | `computation-INT8.reports` | 通过 |
| runtime | `computation-INT8.cleanup` | 通过 |
| runtime | `computation-INT8.identity` | 通过 |
| runtime | `computation-INT8.measurement` | 通过 |
| runtime | `computation-INT8.monitor_evidence` | 通过 |
| runtime | `computation-INT8.charts` | 通过 |
| runtime | `interconnect-h2d.reports` | 通过 |
| runtime | `interconnect-h2d.cleanup` | 通过 |
| runtime | `interconnect-h2d.identity` | 通过 |
| runtime | `interconnect-h2d.measurement` | 通过 |
| runtime | `interconnect-h2d.monitor_evidence` | 通过 |
| runtime | `interconnect-h2d.charts` | 通过 |
| runtime | `interconnect-d2h.reports` | 通过 |
| runtime | `interconnect-d2h.cleanup` | 通过 |
| runtime | `interconnect-d2h.identity` | 通过 |
| runtime | `interconnect-d2h.measurement` | 通过 |
| runtime | `interconnect-d2h.monitor_evidence` | 通过 |
| runtime | `interconnect-d2h.charts` | 通过 |
| runtime | `main_memory-bandwidth.reports` | 通过 |
| runtime | `main_memory-bandwidth.cleanup` | 通过 |
| runtime | `main_memory-bandwidth.identity` | 通过 |
| runtime | `main_memory-bandwidth.measurement` | 通过 |
| runtime | `main_memory-bandwidth.monitor_evidence` | 通过 |
| runtime | `main_memory-bandwidth.charts` | 通过 |
| runtime | `main_memory-capacity.reports` | 通过 |
| runtime | `main_memory-capacity.cleanup` | 通过 |
| runtime | `main_memory-capacity.identity` | 通过 |
| runtime | `main_memory-capacity.measurement` | 通过 |
| runtime | `main_memory-capacity.monitor_evidence` | 通过 |
| runtime | `main_memory-capacity.charts` | 通过 |
| runtime | `main_memory-capacity.oom` | 通过 |
| runtime | `main_memory-capacity.release` | 通过 |
| runtime | `interconnect-MPI_intraserver.reports` | 通过 |
| runtime | `interconnect-MPI_intraserver.cleanup` | 通过 |
| runtime | `interconnect-MPI_intraserver.identity` | 通过 |
| runtime | `interconnect-MPI_intraserver.measurement` | 通过 |
| runtime | `interconnect-MPI_intraserver.monitor_evidence` | 通过 |
| runtime | `interconnect-MPI_intraserver.charts` | 通过 |
| runtime | `interconnect-P2P_intraserver.reports` | 通过 |
| runtime | `interconnect-P2P_intraserver.cleanup` | 通过 |
| runtime | `interconnect-P2P_intraserver.identity` | 通过 |
| runtime | `interconnect-P2P_intraserver.measurement` | 通过 |
| runtime | `interconnect-P2P_intraserver.monitor_evidence` | 通过 |
| runtime | `interconnect-P2P_intraserver.charts` | 通过 |
| runtime | `coverage` | 通过 |
| runtime | `environment` | 通过 |
| runtime | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/base-benchmark-kunlunxin/runtime/` 下的 `environment.json`、`reservation.json`、`benchmark-results.json`、`results/identity/artifacts/{probe-observation,probe,runtime-audit,runtime-bindings}.json` 及 10 项适用用例的 `results/<用例名>/{report.md,report_monitor.md,report-assets/*.svg}`。

本次原始记录保存在 `P800-A:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/base-benchmark-kunlunxin-pdft25a7/`。

## 适用范围

单轮结果只支持功能验收；另计的 FP32 `smoke` 最小烟测（0.185 s）因测量窗口极短保留原判 `partial`。P800 Base 未提供通用 CPU 回退计数。如需性能定级，按产品要求独立重复五轮并审计。
