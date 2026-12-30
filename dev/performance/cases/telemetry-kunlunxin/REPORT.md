# F05 · P800-A 设备遥测

**达标**　宿主与容器通过 UUID 关联同一张卡。采得 81 条原始计数器事件，未记录中断，设备与进程显存峰值均为 1,454 MiB。

宿主通过 `flagprof watch` 采集设备计数器，容器内由同 UID 推理进程登记任务。宿主与容器各报告 15 项指标能力。按 1 秒周期观测 Qwen3-Embedding-0.6B，批量 4，预热 3 次，正式前向 40 次，40 份输出均为有限的 4 × 1,024 向量。

| 观测对象 | 有效点数 | 实测范围 |
|---|---:|---|
| 设备已用显存 | 33 | 0 至 1,454 MiB |
| 进程设备显存 | 6 | 32 至 1,454 MiB |
| 设备利用率 | 33 | 0 至 14% |
| 功率 | 33 | 94 至 104 W |
| 芯片温度 | 17 | 41 ℃ |

推理进程与设备的显存峰值一致。采集结束后重绘 HTML，资源序列表含 415 行，离线恢复可读。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/telemetry-kunlunxin/run.sh
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| native | kunlun-infer-vllm/v2/env/v0 | 6 → /dev/xpu5 → 0000:b6:00.0 | 2026-12-29T16:09:11+08:00 至 2026-12-29T16:10:22+08:00 |

本批使用 [FlagPerf 18fa059e](https://github.com/FlagRT/FlagPerf/tree/18fa059eee7f8463a934e4f718e56003c98c79c7) 和[固定版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **7/7** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| native | `host_container_identity` | 通过 |
| native | `watch_and_40_forwards` | 通过 |
| native | `device_and_process_telemetry` | 通过 |
| native | `task_resources` | 通过 |
| native | `archive_and_html` | 通过 |
| native | `environment` | 通过 |
| native | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/telemetry-kunlunxin/native/` 下的 `verified.json`、`host-telemetry-check.json`、`container-telemetry-check.json`、`watch-status.json`、`node-report`、`task-report`、`archive`、`verify.json`。

本次原始记录保存在 `P800-A:/data_427/kzhang519/flagperf-p800-20261229/runs/telemetry-kunlunxin-qg3kj9cy/`。

## 适用范围

测量范围为单卡短任务。未返回有效值的计算时钟、累计能量等指标按缺失处理。 改变驱动或采样策略后重新执行校准，按有效时间序列和任务关联复验。
