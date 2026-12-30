# F06 · P800-A 组件对照与算子重放

**达标**　194 个张量及 31 个层边界全部配对，13 个调用可重放。第 9 层 softmax 两侧结果一致，pow 两侧结果有差异。

对照组固定 BF16 输入，在两次运行中切换 FlagGems 路由。每侧记录 12,888 个设备事件。组件组进入 FlagTree JIT 8 次。精度对照在第 0 层输出首次观测到差异，最大绝对误差 0.015625，最终输出余弦相似度 0.999709。第 9 层算子中有 13 项具备重放条件。

| 第 9 层调用 | 分别固定参考侧、候选侧输入后的结果 | 重放观察 |
|---|---|---|
| softmax | 两次对照的输出摘要均一致，最大绝对误差为 0 | 未观测到 FlagGems 实现调用 |
| pow | 两次对照的最大绝对误差均为 28，相对 L2 约为 7.65 × 10⁻⁷ | 两次均观测到 `pow_tensor_scalar` |

每次重放都先检验同侧执行能复现记录，再在固定相同输入下比较两种实现。两份性能记录、两份精度记录和四份重放记录共 8 份，已归档并恢复复算。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/components-replay-kunlunxin/run.sh
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| runtime | kunlun-operator-runtime/v3/env/v0 | 6 → /dev/xpu5 → 0000:b6:00.0 | 2026-12-29T16:26:38+08:00 至 2026-12-29T16:41:17+08:00 |

本批使用 [FlagPerf 18fa059e](https://github.com/FlagRT/FlagPerf/tree/18fa059eee7f8463a934e4f718e56003c98c79c7) 和[固定版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **13/13** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| runtime | `all_31_boundaries_and_tensors_paired` | 通过 |
| runtime | `numeric_component_divergence` | 通过 |
| runtime | `at_least_four_ready_calls` | 通过 |
| runtime | `fixed_input_and_outputs` | 通过 |
| runtime | `oracle_and_component_routes` | 通过 |
| runtime | `performance_traces_and_comparison` | 通过 |
| runtime | `undeclared_differences_rejected` | 通过 |
| runtime | `replay_softmax` | 通过 |
| runtime | `replay_pow` | 通过 |
| runtime | `archive_restored_and_recomputed` | 通过 |
| runtime | `offline_html_redrawn` | 通过 |
| runtime | `environment` | 通过 |
| runtime | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/components-replay-kunlunxin/runtime/` 下的 `job-accuracy/compare-report`、`job-perf/compare-report`、`negative-perf`、`negative-oracle`、`empty-declaration.json`、`redrawn-oracle`、`redrawn-perf`、`job-accuracy/inputs/declare.json`。

本次原始记录保存在 `P800-A:/data_427/kzhang519/flagperf-p800-20261229/runs/components-replay-kunlunxin-fsbftjiq/`。

## 适用范围

重放结论限定在本次选取的两个第 9 层调用。首个输出差异出现在第 0 层，不能用第 9 层局部差异推断整模型差异的单一原因。 分析其他调用时，需按调用键和输入摘要重新确认同侧复现与两条性能记录的关联。
