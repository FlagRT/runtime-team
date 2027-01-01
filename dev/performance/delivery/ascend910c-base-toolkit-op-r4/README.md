# 910C 第四批 · Base Benchmark、厂商 Toolkit 与 Operation 全量验收

批次 `ascend910c-base-toolkit-op-r4`，2026-12-20 锁定完成。产品代码更新锁定为 `FlagRT/FlagPerf dev-1.0@840971be`（基于第三批 `039ed9a6` 合入 [PR #22](https://github.com/FlagRT/FlagPerf/pull/22) / `018e644b`：为 `operation/runtime/` 补建 `__init__.py` 常规包声明及防 PEP-420 遮蔽回归测试，彻底消除 `v4` 镜像内 `flagos-device-context 0.4.0` 的顶层 `runtime` 包遮蔽；不新增业务功能、不另打新 Tag；`base/` 相对 `039ed9a6` 零改动；锁定 `v4` 镜像零 NPU、零 shim、零 `PYTHONPATH` 离线单测 **852 项全绿**：`public_distribution` 15/15、`ascend_toolkit` 80/80、`base` 534 [533 通过 / 1 跳过]、`operation` 223/223）。本批新增验收 910C 最后三个阶段矩阵格：**B1 Base Benchmark × 昇腾 910C（达标（含 FlagCX 析构限制））**、**B2 厂商 Toolkit × 昇腾 910C** 与 **O1 Operation × 昇腾 910C**（25/25 项真机检查通过）。至此**昇腾 910C 阶段矩阵全部 9/9 格（F01–F06 + B1/B2/O1）全部完成验收**，累计 101/101 项真机检查通过。第一批至第三批（F01–F06）全部证据与结论保持原样。

| 接收问题 | 入口 |
|---|---|
| 本批交付了什么 | [矩阵](../MATRIX.md) · [B1 Base Benchmark 报告](../../cases/base-benchmark-ascend910c/REPORT.md) · [B2 厂商 Toolkit 报告](../../cases/toolkit-ascend910c/REPORT.md) · [O1 Operation 报告](../../cases/operation-ascend910c/REPORT.md) |
| 拿哪版代码 | [版本锁](versions.json) · [固定提交 840971be（base）](https://github.com/FlagRT/FlagPerf/tree/840971be763158e983a42aba362050ddee97b40a/base) · [固定提交 840971be（operation）](https://github.com/FlagRT/FlagPerf/tree/840971be763158e983a42aba362050ddee97b40a/operation) · [Ascend 使用与验证文档](https://github.com/FlagRT/FlagPerf/blob/840971be763158e983a42aba362050ddee97b40a/docs/ascend/README.md) |
| 如何复现 B1 | [Base Benchmark 环境准备](../../cases/base-benchmark-ascend910c/env/README.md) · [单入口](../../cases/base-benchmark-ascend910c/run.sh) · [机器判定](../../cases/base-benchmark-ascend910c/scripts/verify.py) |
| 如何复现 B2 | [厂商 Toolkit 环境准备](../../cases/toolkit-ascend910c/env/README.md) · [单入口](../../cases/toolkit-ascend910c/run.sh) · [机器判定](../../cases/toolkit-ascend910c/scripts/verify.py) |
| 如何复现 O1 | [Operation 环境准备](../../cases/operation-ascend910c/env/README.md) · [单入口](../../cases/operation-ascend910c/run.sh) · [机器判定](../../cases/operation-ascend910c/scripts/verify.py) · [52 算子全矩阵摘要](../../cases/operation-ascend910c/evidence/full_matrix_summary.json) |
| 跨模块口径与缺陷怎么读 | [跨模块实测对照与口径解读](COMPARISON.md) · [已知限制和解除条件](LIMITATIONS.md) |
| 材料如何移交 | [流程与合入检查](../README.md) · [离线归档清单](../ARCHIVE.md) · [B1 摘要](../../cases/base-benchmark-ascend910c/evidence/summary.json) · [B2 摘要](../../cases/toolkit-ascend910c/evidence/summary.json) · [O1 摘要](../../cases/operation-ascend910c/evidence/summary.json) |

## 取得与调用

生产仓为 [FlagRT/FlagPerf](https://github.com/FlagRT/FlagPerf)，固定提交 `840971be763158e983a42aba362050ddee97b40a`（`dev-1.0`，PR #22）。协调仓承接第三批本地提交 `47a26c9b`（基于 `dev-1.0@086f510a`，锁定 2026-12-18/19 团队固化镜像 `ascend-train-comm/v4/env/v0` 与 910C 单 die 门禁规则）。B1 与 O1 全程校验锁定文件 SHA-256、执行 `dev/lib/baseline.py check` 启动前后双核对并在临时容器内以 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 启用 Torch-FL（O1 零 shim、零 `PYTHONPATH` 覆写）；B2 遵循“宿主诊断留宿”原则在宿主机普通用户态直接对 2 枚单 die 门禁锁定空闲 die 执行官方工具链。

```bash
git clone --no-checkout --branch dev-1.0 git@github.com:FlagRT/FlagPerf.git FlagPerf
git -C FlagPerf cat-file -e 840971be763158e983a42aba362050ddee97b40a^{commit}
bash dev/performance/cases/base-benchmark-ascend910c/run.sh
bash dev/performance/cases/toolkit-ascend910c/run.sh
bash dev/performance/cases/operation-ascend910c/run.sh               # 代表算子闭环（~10–11 min）
bash dev/performance/cases/operation-ascend910c/run.sh --full-matrix # 附加 52 算子 308 适用组合全矩阵（~60 min）
```

- **B1（Base Benchmark，达标（含 FlagCX 析构限制））**：8/8 项通过（`base/` 相对 `039ed9a6` 零改动，真机实测沿用 `039ed9a6`）。在 `ascend-train-comm/v4/env/v0`（`TORCH_DEVICE_BACKEND_AUTOLOAD=0`，物理 die 0/1）完成 10 项支持用例真机实测（FP16 `297.10 TFLOPS`、BF16 `298.59 TFLOPS`、FP32 `134.13 TFLOPS`、INT8 `194.17 TOPS`、同步 `clone` 带宽 `7.02 GB/s`、H2D `59.69 GB/s`、D2H `40.74 GB/s`、高风险 OOM 容量 `65.31 GB / 60.83 GiB`、双 die `MPI_intraserver` `20.91–20.92 GB/s` + `AllReduce SUM expected=3`、`P2P_intraserver` 4 MiB smoke `15.78–15.81 GB/s`，全部 `measurement=passed`、`fallback=0`、`report=passed`）与 5 项不支持用例静态跳测核验；实测暴露并定位了 `FlagCX@62fe6153` B 线退出析构 `SIGABRT`（`backend_flagcx.cpp:333,413-414`）。
- **B2（厂商 Toolkit）**：9/9 项通过（`base/` 相对 `039ed9a6` 零改动，真机实测沿用 `039ed9a6`）。在 `npu1-25` 宿主机非 root 模式（MindCluster ToolBox `26.1.0` + CANN `hccl_test` + `mpich-3.2.1` + `npu-smi 26.1.1`，物理 die 0/1）跑通全部 13 项官方用例（整卡算力 FP16 `752.06` / BF16 `729.86` / FP32 `199.12 TFLOPS` / INT8 `1,459.71 TOPS`，D2D `1,519–1,539 GB/s`，HBM `65,536 MB/die`，H2D `59.73–59.98 GB/s`，D2H `42.19–42.39 GB/s`，H2D/D2H 时延 `729–832 / 754–821 ns`，P2P 单向 `198.62` / 双向 `372.99 GB/s` / 时延 `510.12 ns`，HCCL 14 档 `14/14` 校验最高 `117.34 GB/s`），运行前后健康检查与 4 项 DMI 硬件专项诊断（`aiflops`/`bandwidth`/`hbm`/`signalQuality`）全过，生成官方 `report.md`、`report_monitor.md` 与 18 张 SVG 图表。
- **O1（Operation）**：8/8 项通过（基于 `FlagPerf@840971be` PR #22 零 shim、零 `PYTHONPATH` 全量重测）。在 `ascend-train-comm/v4/env/v0`（物理 die 0）确认固化 `flagos-device-context 0.4.0` 原包完好且原生解析 `operation/runtime/__init__.py`，完成 52 项目录核验、8 项代表算子跨 5 精度双路径（16/16 通过、8/8 可比）、`abs`/`bmm` 双路径 `msprof+MSTX` 设备时间线（4/4 `measured`，其中 `bmm` FP16 FlagGems 设备核函数 `2.00 us` 优于原生 `3.98 us`）、单次封存 `report` 重绘、本地跨 run 合并门禁拦截、离线 `diagnose`、封存 `reference-check` 与 `isnan` 阻塞诊断；并完整跑完 **52 算子 × 7 数据类型 × 双路径全矩阵（728 任务 / 308 适用组合）**，实测 `280 passed`（90.9%，较历史 `0.2.0` +3，`mm` `SPLIT_K` 阻塞消除）、`21 blocked`、`5 failed`、`2 partial`，52/52 算子均有通过组合。

完整原始日志保留在执行节点 `npu1-25:/tmp/`（B1 `base-benchmark-ascend910c-20261220-165604-8mu02i4r`、B2 `toolkit-ascend910c-20261220-170523-ee8r8moh`、O1 `operation-ascend910c-20261220-211814-qsk2xlc2`）。审阅与移交离线压缩包 `ascend910c-base-toolkit-op-r4.tar.gz`（3,045,857 B / 2.90 MiB，195 文件，SHA-256 `8cd9265f9d5268db7f40a22979d5d42b3cdc8d90b672edb2c76f183fa7f66b91`）不入仓，完整包内清单与获取方式见[离线归档清单](../ARCHIVE.md)（本机绝对路径登记于不追踪的 `BACKUP.local`）。

## fork 增量

本批锁定产品提交 `840971be763158e983a42aba362050ddee97b40a`，相对上游同步快照见 [66eb17e4...840971be](https://github.com/FlagRT/FlagPerf/compare/66eb17e4f4f1282c03f2f2ec17f61dba41cb3cee...840971be763158e983a42aba362050ddee97b40a)。相对第三批 `039ed9a6` 仅合入 [PR #22](https://github.com/FlagRT/FlagPerf/pull/22)（`018e644b`，补建 `operation/runtime/__init__.py` 常规包声明及防 PEP-420 遮蔽回归测试，`base/` 零改动）；锁定 `v4` 镜像零 NPU、零 shim、零 `PYTHONPATH` 离线单测 **852 项全绿**（851 通过、1 跳过、0 失败）。
