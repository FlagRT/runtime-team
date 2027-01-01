# F01 · P800-C 单卡推理 Profiling

**达标**　原生与组件组分别记录 9,527 和 9,695 条设备事件，均覆盖 28 层；上层归因率分别达到 98.22%（按时长 98.72%）与 98.25%（按时长 98.85%），热点 `cast_te` 全部已关联。FlagGems 命中 1,527 次，FlagTree 进入 JIT 16 次。

两组固定 Qwen3-Embedding-0.6B、同一句输入和 BF16。批量为 1，连续 3 次前向，采集最后一次。每次均得到有限的 1 × 1,024 向量。`FlagPerf 2bd521ff` 修复了 `capture_mode=final` 下 `each-window` 默认窗口索引偏移并补充模块作用域兜底归因（`flagprof::mod#<corr>`），覆盖绕过 Python `TorchDispatchMode` 的 XPyTorch `LinearFunction` 内部内核（如 `cast_te`、`findmax1d_cluster` 与 `xblas_xpu3` GEMM），模型 `<root>.forward` 内 28 层内核 100% 归因。设备原始记录、导入后的事件数、归档恢复结果、原始 HTML 和重新渲染结果逐项核对。

| 读数 | 原生组 | 组件组 |
|---|---:|---:|
| 有时长的设备事件 | 9,527 / 9,527 | 9,695 / 9,695 |
| 设备事件时长合计 | 31.548 ms | 34.952 ms |
| 可关联到上层调用 | 9,357（98.22%，按时长 98.72%） | 9,525（98.25%，按时长 98.85%） |
| 缺少关联信息（`no_bridge`） | 170（前向边界外） | 170（前向边界外） |
| 热点 `cast_te` 的调用数和总时长 | 1,176 次，6.151 ms（`linked`） | 1,176 次，6.088 ms（`linked`） |

组件组的 12,769 次路由中，`mul` 命中 1,188 次，`rsqrt` 命中 339 次。另有 9,003 次未注册回退和 2,239 次策略排除，路由错误与路由表冲突均为零。两组输出摘要不同，数值差异由 F02 的同精度对照定位。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/profile-kunlunxin/run.sh
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| native | kunlun-infer-vllm/v2/env/v0 | 7 → /dev/xpu6 → 0000:bb:00.0 | 2026-12-30T21:18:53+08:00 至 2026-12-30T21:21:23+08:00 |
| components | kunlun-operator-runtime/v3/env/v0 | 7 → /dev/xpu6 → 0000:bb:00.0 | 2026-12-30T21:21:23+08:00 至 2026-12-30T21:25:11+08:00 |

本格修复已通过 [PR #26](https://github.com/FlagRT/FlagPerf/pull/26) 合入 [FlagPerf dev-1.0@40c52e9b](https://github.com/FlagRT/FlagPerf/tree/40c52e9be5676d42d5cb1bb57bba4b48a88bed0b)（Tag [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)）；真机执行锚定其直接祖先 `2bd521ff`（与 `v0.3.2` 零功能代码差异，仅差 `0.3.2` 版本号与 CHANGELOG 文本），完整版本与公开 wheel 锁定见[固定版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **22/22** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| native | `binding` | 通过 |
| native | `embedding` | 通过 |
| native | `workflow` | 通过 |
| native | `integrity` | 通过 |
| native | `portable_store` | 通过 |
| native | `device_activity` | 通过 |
| native | `attribution_accounted` | 通过 |
| native | `offline_render` | 通过 |
| native | `component_identity` | 通过 |
| native | `environment` | 通过 |
| native | `cleanup` | 通过 |
| components | `binding` | 通过 |
| components | `embedding` | 通过 |
| components | `workflow` | 通过 |
| components | `integrity` | 通过 |
| components | `portable_store` | 通过 |
| components | `device_activity` | 通过 |
| components | `attribution_accounted` | 通过 |
| components | `offline_render` | 通过 |
| components | `component_identity` | 通过 |
| components | `environment` | 通过 |
| components | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/profile-kunlunxin/native/` 下的 `job/report`、`archive`、`redrawn`、`metrics.json`、`device.json`、`health.json`。
- `artifacts/profile-kunlunxin/components/` 下的 `job/report`、`archive`、`redrawn`、`metrics.json`、`device.json`、`health.json`。

本次原始记录保存在 `P800-C:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/profile-kunlunxin-1wz1tr__/`。

## 适用范围

设备采集器未给出丢失计数（`collector_loss_not_certified`）。模型 `<root>.forward` 内部 28 层设备内核已全部关联到对应层与模块；剩余 170 条 `no_bridge` 事件位于模型前向边界外的输入拷入与池化归一化后处理。需要采集器级丢包证明时，应在能提供丢失计数的环境中复核同一输入。
