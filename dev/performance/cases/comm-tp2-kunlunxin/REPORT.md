# F04 · P800-A 双卡通信

**达标，13/13 项检查通过。** 在 `BKCL_INFERENCE=1` 下，BKCL 和 FlagCX 各有 168/168 次模型 AllReduce 取得双端设备计时。两个 rank 与两个后端的输出逐字节一致，SHA-256 为 `7637dd3858cc8c1dd892577556e9efb24ef6bb228f7e4ac63ccc05d9aff472ce`。

## 实测结果

同机 TP2 在同一 NUMA 节点的 4、6 号卡上依次运行两个后端。Qwen3-Embedding-0.6B 使用 BF16，每层 2 次 AllReduce，28 层每次前向共 56 次。每个后端包含一次预热和两次正式前向，共 56 + 112 次。

| 指标 | NCCL 接口（BKCL） | FlagCX |
|---|---:|---:|
| rank 0 / 1 设备事件数 | 7,679 / 7,679 | 7,679 / 7,679 |
| rank 0 前向均值 | 451.820 ms | 448.529 ms |
| rank 1 前向均值 | 452.159 ms | 449.794 ms |
| 模型通信双端设备计时 | 168/168 | 168/168 |
| 两端设备耗时绝对差的中位数 | 6209.724 μs | 6113.738 μs |
| 单列的 Gloo 屏障调用 | 每个 rank 1 次 | 每个 rank 1 次 |

两后端的 `device_link_status` 均为 `linked`。每个 rank 未关联的 1 次逻辑调用为 Gloo 控制屏障。逐次差值取两个 rank 的设备执行时长之差的绝对值，包含预热，不代表等待时长。前向均值只描述本轮负载。声明后端差异后有 8 个可比指标，撤销声明后比较被阻止。

## 复验

按[环境说明](env/README.md)准备输入和空闲双卡，从协调仓根目录运行。

```bash
BKCL_INFERENCE=1 bash dev/performance/cases/comm-tp2-kunlunxin/run.sh
```

本次使用 [FlagPerf 18fa059e](https://github.com/FlagRT/FlagPerf/tree/18fa059eee7f8463a934e4f718e56003c98c79c7) 和[阶段版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)，团队环境为 `dev/images/kunlun-operator-runtime/v3/env/v0`，时间为 2026-12-30T09:48:18+08:00 至 2026-12-30T09:54:13+08:00。实测监控卡号、设备节点和 PCI 映射为 4 → /dev/xpu4 → 0000:84:00.0、6 → /dev/xpu5 → 0000:b6:00.0。换卡时重新核验设备身份。

## 设备计时关联核验

在 `BKCL_INFERENCE=1` 推理提交模式下，`groups.runtime.metrics` 中 `requested_bkcl_inference` 与 `bkcl_inference` 均为 `"1"`，`cudaLaunchKernel` 发生在注册模型标记的同一线程内，每次提交的 `correlation` 与 `ac2g` 流均指向对应的 AllReduce 内核。按模型通信组与 `group_seq` 0–167 逐次对齐两端，Gloo 控制屏障在 `communication-control-calls.jsonl` 单列。

| 后端 | rank | 标记与提交线程 ID | 模型调用 | 完整 ac2g 流 | 已验证关联 |
|---|---:|---:|---:|---:|---:|
| BKCL | 0 | 870 | 168 | 168 | 168 |
| BKCL | 1 | 869 | 168 | 168 | 168 |
| FlagCX | 0 | 1998 | 168 | 168 | 168 |
| FlagCX | 1 | 1999 | 168 | 168 | 168 |

## 判据与证据

[宿主入口](run.sh)通过[启动脚本](scripts/case.py)传入推理配置。[验收脚本](scripts/verify.py)按模型组与序号对齐两端，并在恢复后复算。详见[机器摘要](evidence/summary.json)。

| 检查 | 结果 |
|---|---|
| `nccl_model_and_control_calls` | 通过 |
| `nccl_device_timing` | 通过 |
| `nccl_archive_and_redraw` | 通过 |
| `flagcx_model_and_control_calls` | 通过 |
| `flagcx_device_timing` | 通过 |
| `flagcx_archive_and_redraw` | 通过 |
| `nccl_rank_outputs_and_traces` | 通过 |
| `flagcx_rank_outputs_and_traces` | 通过 |
| `cross_backend_output_equal` | 通过 |
| `declared_backend_comparison` | 通过 |
| `undeclared_difference_rejected` | 通过 |
| `environment` | 通过 |
| `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)中，`artifacts/comm-tp2-kunlunxin/runtime/` 下的 `job/runs/ref/report`、`job/runs/cmp/report` 分别保存 BKCL 与 FlagCX 的组报告及逐次导出。`archive-nccl`、`archive-flagcx` 用于恢复轨迹，`job/compare-report` 与 `negative-perf` 保存对比和负例。

原始记录位于 `P800-A:/data_427/kzhang519/f04-release-20261230/runs/comm-tp2-kunlunxin-1gu938uu/`。

## 适用范围

此结论覆盖当前镜像、通信库和 `BKCL_INFERENCE=1` 推理提交模式。切换提交模式后需重新核对注册标记、关联 ID 与设备内核。
