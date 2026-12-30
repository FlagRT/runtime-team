# F03 · P800-C 停滞诊断与重放

**达标**　正常组 95 次请求零告警。暂停组在停滞 4.335 秒后告警，恢复进度后 2.594 秒解除。

在一个独立监控会话中，以 1 秒周期采集设备计数器，并将无进展阈值设为 3 秒。监控侧取得 157 条原始计数器事件，未记录采集中断。两次任务的退出码均为 0，分别取得 19 条执行观测。

| 负载 | 完成请求 | 告警与时间 |
|---|---:|---|
| 持续处理 | 95 | 零告警 |
| 第 21 次请求后暂停 9.009 秒 | 50 | 同一条 `hang.no_progress` 从 `open` 到 `resolved` |

检测延迟从停止处理请求算起，解除延迟从恢复处理算起。两次状态变化保留相同的告警 ID。线上记录与离线 `watch replay` 逐项一致，4 条原始证据可读。归档恢复后再次核对告警和证据，重绘的报告也包含两次状态变化。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/runtime-diagnosis-kunlunxin/run.sh
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| native | kunlun-infer-vllm/v2/env/v0 | 2 → /dev/xpu3 → 0000:1c:00.0 | 2026-12-29T14:23:39+08:00 至 2026-12-29T14:24:55+08:00 |

本批使用 [FlagPerf 18fa059e](https://github.com/FlagRT/FlagPerf/tree/18fa059eee7f8463a934e4f718e56003c98c79c7) 和[固定版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **7/7** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| native | `device_telemetry` | 通过 |
| native | `agent_and_exit_receipts` | 通过 |
| native | `normal_and_pause` | 通过 |
| native | `watch_replay` | 通过 |
| native | `archive_and_html` | 通过 |
| native | `environment` | 通过 |
| native | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/runtime-diagnosis-kunlunxin/native/` 下的 `verified.json`、`container-telemetry-check.json`、`watch-status.json`、`node-report`、`normal-report`、`pause-report`、`replay`、`archive`。

本次原始记录保存在 `P800-C:/data1/home/kzhang519/flagperf-stage-20261229/runs/runtime-diagnosis-kunlunxin-_1gqhgzc/`。

## 适用范围

本格采用受控的请求停顿，覆盖无进展告警与恢复后的解除。驱动未返回有效的计算频率、累计能量和显存温度等读数。 变更采样周期、阈值或设备管理库时，复核两组请求、告警时序与离线重放。
