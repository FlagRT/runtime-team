# F02 · P800-C 逐层精度

**达标，19/19 项检查通过。** 跨精度组配对 145/145 个张量，组件组配对 194/194 个张量，两组均配对全部 31/31 个完整层边界，且总体与算子面板原生判定均为 `comparable` / `ok`。[机器摘要](evidence/summary.json) · [阶段版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)

## 实测结果

两组固定 Qwen3-Embedding-0.6B、相同输入和 eager 注意力，在第 0 层同时采集算子输入输出。跨精度组（FP32 对 BF16）在两侧采用 `runner.numerics: reference`（确定性算法开启，TF32 与 BF16 降精度归约关闭），消除默认数值模式下的单侧临时张量分配与形状错位；`FlagPerf 2bd521ff` 在已声明 `dtype` 的跨精度对照中，将 5 处浮点目标精度转换（`aten::to.dtype`）归为 `expected_dtype_cast`、将 2 处逐字节一致的同精度无操作转换来源归为 `expected_noop_cast_producer`（恢复残差加法的 `error_in` 与 `amplification`），并将 104 行算子重放状态标为 `replay_cross_precision`（跨精度对照不适用同精度算子隔离回放），不再误判为 `partial` 或 `replay_identity`。组件组（BF16 关闭对开启 FlagGems）保持默认配置，在第 0 层识别出 14 个 `mul` 和 4 个 `rsqrt` 路由条目。

| 指标 | 跨精度 FP32 对 BF16 | BF16 关闭对开启 FlagGems |
|---|---:|---:|
| 已配对张量 / 单侧已核验张量 | 145 / 145 | 194 / 194 |
| 完整层边界 | 31 / 31 | 31 / 31 |
| 第 0 层算子行 | 104 | 146 |
| 首个差异边界 | 第 0 层输出 | 第 0 层输出 |
| 第 0 层最大绝对误差 | 0.0192213 | 0.0625 |
| 最终输出余弦相似度 | 0.999861 | 0.999643 |
| 最终输出最大绝对误差 | 0.00231446 | 0.00294314 |
| 总体 / 算子面板 | `comparable` / `ok` | `comparable` / `ok` |
| 第 0 层重放状态分布 | `replay_cross_precision: 104` | `replay_operator: 133`, `replay_ready: 10`, `replay_same_input: 3` |

[样例判据](scripts/comparison.py)逐行核对跨精度组全部 104 条算子记录：两侧已核验张量全部配对、31 个边界无遗漏且均为 `full`、首差异与算子面板均为 `ok`、`call_config_mismatch=0`、`misaligned_producer=0`（`expected_dtype_cast=5`、`expected_noop_cast_producer=2`）。两组均通过未声明差异阻断负例、归档恢复复算、离线 HTML 重绘与退场清理。

## 复验条件

在[环境说明](env/README.md)列出的输入就绪后，从协调仓根目录执行以下命令。

```bash
bash dev/performance/cases/oracle-kunlunxin/run.sh
```

| 组 | 团队环境 | 监控卡号 → 设备节点 → PCI | 实测时间 |
|---|---|---|---|
| native | kunlun-infer-vllm/v2/env/v0 | 7 → /dev/xpu6 → 0000:bb:00.0 | 2026-12-30T21:25:11+08:00 至 2026-12-30T21:26:23+08:00 |
| components | kunlun-operator-runtime/v3/env/v0 | 7 → /dev/xpu6 → 0000:bb:00.0 | 2026-12-30T21:26:23+08:00 至 2026-12-30T21:29:35+08:00 |

本格修复已通过 [PR #26](https://github.com/FlagRT/FlagPerf/pull/26) 合入 [FlagPerf dev-1.0@40c52e9b](https://github.com/FlagRT/FlagPerf/tree/40c52e9be5676d42d5cb1bb57bba4b48a88bed0b)（Tag [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)）；真机执行锚定其直接祖先 `2bd521ff`（与 `v0.3.2` 零功能代码差异，仅差 `0.3.2` 版本号与 CHANGELOG 文本），完整版本与公开 wheel 锁定见[阶段版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。容器内用 XPyTorch 的 CUDA 兼容接口；宿主 UUID 与框架设备逐卡绑定。设备编号仅描述本轮实测。

## 判据与证据

[宿主入口](run.sh)调用[验收脚本](scripts/case.py)。[机器摘要](evidence/summary.json)中 `groups` 按上表分组，`metrics` 记录读数，`checks` 给出逐项结果。共 **19/19** 项检查通过。

| 组 | 检查 | 结果 |
|---|---|---|
| native | `all_31_boundaries_and_tensors_paired` | 通过 |
| native | `fixed_input_and_outputs` | 通过 |
| native | `two_accuracy_stores_verified` | 通过 |
| native | `oracle_four_panels` | 通过 |
| native | `undeclared_difference_rejected` | 通过 |
| native | `archive_restored_and_recomputed` | 通过 |
| native | `offline_html_redrawn` | 通过 |
| native | `environment` | 通过 |
| native | `cleanup` | 通过 |
| components | `all_31_boundaries_and_tensors_paired` | 通过 |
| components | `fixed_input_and_outputs` | 通过 |
| components | `two_accuracy_stores_verified` | 通过 |
| components | `oracle_four_panels` | 通过 |
| components | `undeclared_difference_rejected` | 通过 |
| components | `archive_restored_and_recomputed` | 通过 |
| components | `offline_html_redrawn` | 通过 |
| components | `flaggems_routes_and_flagtree_jit` | 通过 |
| components | `environment` | 通过 |
| components | `cleanup` | 通过 |

[离线包](../../delivery/ARCHIVE.md)内可直接打开 `index.html`。以下是本格主要证据，完整清单见摘要的 `artifacts`。

- `artifacts/oracle-kunlunxin/native/` 下的 `archive-oracle`、`job/compare-report`、`negative-oracle`、`redrawn-oracle`、`restored-oracle`、`job/inputs/declare.json`、`health.json`。
- `artifacts/oracle-kunlunxin/components/` 下的 `archive-oracle`、`job/compare-report`、`negative-oracle`、`redrawn-oracle`、`restored-oracle`、`job/inputs/declare.json`、`health.json`。

本次原始记录保存在 `P800-C:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/oracle-kunlunxin-7i4tigex/`。

## 适用范围

跨精度组采用 `runner.numerics: reference` 完成全部 145 对张量与 31 层边界配对，FlagPerf 原生总体与算子面板均为 `comparable` / `ok`，第 0 层 104 行标为 `replay_cross_precision`（跨精度对照不适用同精度算子隔离回放）。更换数值配置或模型版本后，需重新核对全部层边界、第 0 层算子配对与未声明差异阻断。
