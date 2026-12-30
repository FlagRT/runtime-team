# B2 · P800-A 厂商 Toolkit

**达标**　12 项用例的测量、诊断和监控均通过。97 个测点各跑 5 轮，485 个目标均有记录。101 组指标中 8 组波动超过 5%。

正式运行 `20261229T134154Z-b3b4d33c` 在同一台 P800-A 的 4、7 号卡完成。先用 FP32 和机内 P2P 做 4 个短测，测量、诊断通过，监控因窗口短为 `partial`。正式运行保留原生矩阵，预热 5 次、至少 50 个样本、每个计时目标至少 15 秒。475 个计时目标在各参与卡上最少取得 28 个有效监控样本，超过每卡 10 个的门槛，另有 10 个静态容量查询。正式监控报告含 5,216 张 SVG，原生索引与附件核对均无错误。

### 五轮中位数

| 测量 | 4 号卡 | 7 号卡 |
|---|---:|---:|
| FP32 | 118.51 TFLOPS | 118.51 TFLOPS |
| FP16 | 269.25 TFLOPS | 269.23 TFLOPS |
| BF16 | 118.85 TFLOPS | 118.87 TFLOPS |
| INT8 | 476.82 TOPS | 477.70 TOPS |
| 设备内存读写，XBLAS Scopy | 2,137.81 GB/s | 2,136.67 GB/s |
| 设备内拷贝，XRE memcpy | 11.26 GB/s | 10.73 GB/s |
| 静态总容量 | 98,304 MiB | 98,304 MiB |

4 → 7 号卡的 32 MiB P2P 单向为 20.18 GB/s，双向为 19.50 GB/s。64 KiB 单向延迟为 18,448 ns。拷贝、内核读写与 B1 的分配容量各自采用原生定义。

容量测点分别给出总量、已用量、可用量，因此 97 个测点展开为 101 组指标。对每组 5 个读数计算样本标准差与均值之比。93 组为 `stable-observed`，8 组超过 5%，包括 H2D 带宽 4 组、H2D 延迟 1 组、D2H 延迟 3 组。最大波动为 13.71%，对应 4 号卡 512 MiB 锁页内存同步 H2D。逐点读数见 `toolkit-repeats.json`。原生性能资格为 `not-qualified`。

### 来源与回存

团队 v3 镜像以固定 ID 启动，原生进程只授予两张选定卡及控制节点。对照 `identity.json` 复核全部测点的设备 UUID、PCI 与节点。正式运行前后健康检查通过，租约已释放。两份回存记录涵盖 7,905 个文件，校验成功后清除本机临时结果。离线包包含原生报告、监控、图表、绑定和健康证据，按包内 `SHA256SUMS` 校验。原生 `sha256-index.json` 对应共享盘完整运行目录。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/toolkit-kunlunxin/run.sh --cards 4,7
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| runtime | kunlun-operator-runtime/v3/env/v0 | 4 → /dev/xpu4 → 0000:84:00.0, 7 → /dev/xpu6 → 0000:bb:00.0 | 2026-12-29T21:40:49+08:00 至 2026-12-29T23:53:23+08:00 |

本批使用 [FlagPerf 18fa059e](https://github.com/FlagRT/FlagPerf/tree/18fa059eee7f8463a934e4f718e56003c98c79c7) 和[固定版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **43/43** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| runtime | `smoke.cleanup` | 通过 |
| runtime | `smoke.integrity` | 通过 |
| runtime | `smoke.reports` | 通过 |
| runtime | `smoke.cases` | 通过 |
| runtime | `smoke.identity` | 通过 |
| runtime | `smoke.measurement` | 通过 |
| runtime | `smoke.computation-FP32.coverage` | 通过 |
| runtime | `smoke.interconnect-P2P_intraserver.coverage` | 通过 |
| runtime | `full.cleanup` | 通过 |
| runtime | `full.integrity` | 通过 |
| runtime | `full.reports` | 通过 |
| runtime | `full.cases` | 通过 |
| runtime | `full.identity` | 通过 |
| runtime | `full.measurement` | 通过 |
| runtime | `full.computation-BF16.coverage` | 通过 |
| runtime | `full.computation-BF16.monitor` | 通过 |
| runtime | `full.computation-FP16.coverage` | 通过 |
| runtime | `full.computation-FP16.monitor` | 通过 |
| runtime | `full.computation-FP32.coverage` | 通过 |
| runtime | `full.computation-FP32.monitor` | 通过 |
| runtime | `full.computation-INT8.coverage` | 通过 |
| runtime | `full.computation-INT8.monitor` | 通过 |
| runtime | `full.interconnect-P2P_intraserver.coverage` | 通过 |
| runtime | `full.interconnect-P2P_intraserver.monitor` | 通过 |
| runtime | `full.interconnect-P2P_intraserver-latency.coverage` | 通过 |
| runtime | `full.interconnect-P2P_intraserver-latency.monitor` | 通过 |
| runtime | `full.interconnect-d2h.coverage` | 通过 |
| runtime | `full.interconnect-d2h.monitor` | 通过 |
| runtime | `full.interconnect-d2h-latency.coverage` | 通过 |
| runtime | `full.interconnect-d2h-latency.monitor` | 通过 |
| runtime | `full.interconnect-h2d.coverage` | 通过 |
| runtime | `full.interconnect-h2d.monitor` | 通过 |
| runtime | `full.interconnect-h2d-latency.coverage` | 通过 |
| runtime | `full.interconnect-h2d-latency.monitor` | 通过 |
| runtime | `full.main_memory-bandwidth.coverage` | 通过 |
| runtime | `full.main_memory-bandwidth.monitor` | 通过 |
| runtime | `full.main_memory-capacity.coverage` | 通过 |
| runtime | `full.main_memory-capacity.monitor` | 通过 |
| runtime | `full.monitor` | 通过 |
| runtime | `full.repeats` | 通过 |
| runtime | `full_matrix` | 通过 |
| runtime | `environment` | 通过 |
| runtime | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/toolkit-kunlunxin/runtime/` 下的 `environment.json`、`environment.patch`、`results/smoke/20261229T134144Z-3509a6a7/code-identity.json`、`results/smoke/20261229T134144Z-3509a6a7/image-identity.json`、`results/smoke/20261229T134144Z-3509a6a7/report-assets/computation-FP32-TFLOPS.svg`、`results/smoke/20261229T134144Z-3509a6a7/report-assets/interconnect-P2P_intraserver-GB-s.svg`、`results/smoke/20261229T134144Z-3509a6a7/report-assets/monitor-card-4-power_w-00000.svg`、`results/smoke/20261229T134144Z-3509a6a7/report-assets/monitor-card-4-temperature_c-00000.svg`。

本次原始记录保存在 `P800-A:/data_427/kzhang519/flagperf-p800-20261229/runs/toolkit-kunlunxin-m65x72eb/`。

## 适用范围

12 项功能通过，性能资格仍为 not-qualified。8 组 H2D 或 D2H 指标的变异系数超过 5%。 需要比较性能时，固定设备拓扑、数据规模、锁页与异步参数，独立复测波动组并复核产品资格要求。
