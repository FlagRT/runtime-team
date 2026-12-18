# 昇腾 910C 单卡推理 Oracle 精度差分验收记录

**达标，19/19 项通过。** 在华为昇腾官方推理环境（A 组）完成 910C 同机跨精度（FP32 参考 vs BF16 候选）逐层与第 0 层算子 Oracle 差分，129/129 张量与 31/31 层边界完整配对，首个数值差异精确定位于 `<root>.layers.0#0#out#0`（前序 `<root>.embed_tokens` 数值一致），最终 1024 维归一化向量余弦相似度 `0.999874`、`max_abs = 0.001966`。在团队训练基座内的推理补充组（B 组）完成同精度 BF16、同 FlagTree 3.5.1 编译器下的 FlagGems(`mul, rsqrt`) 开关对照，129/129 张量、31/31 层边界与第 0 层 82/82 算子逐字节一致（`max_abs = 0.0`），FlagTree 记录 498 次 JIT 入口、第 0 层路由归因 `mul` 14 次与 `rsqrt` 4 次。两组均通过未声明差异阻断负例、双侧归档恢复等价复验、离线 HTML 重绘与设备回收校验。

两组在 npu1-25 的 910C 物理 die 0 上串行执行。使用同一份 Qwen3-Embedding-0.6B，输入 `FlagPerf inference quickstart sample.`，batch 1、eager、预热 0、前向 1 次、重复 1 次，采集全部层边界及 `<root>.layers.0` 内全部算子完整张量 blob。输入与权重指纹同第一批一致。

[机器总表](evidence/summary.json) · [A 原生跨精度](evidence/native/summary.json) · [B 组件同精度](evidence/components/summary.json) · [版本锁](../../delivery/ascend910c-oracle-diag-r2/versions.json) · [两组结果解读](../../delivery/ascend910c-oracle-diag-r2/COMPARISON.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 节点、Docker Compose v2、Git、tar、npu-smi、Python 3.9+ 与 PyYAML、团队锁定镜像、基线仓、FlagPerf 仓、本地模型和 B 组华为昇腾官方 CANN PyPI 源（`cann-shmem`）、FlagCX 子模块网络。A 需一枚、B 需两枚空闲 die，两组各用一枚执行推理。按[环境说明](env/README.md)准备后执行。

```bash
bash dev/performance/cases/oracle-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。可传入 `native` 或 `components` 单独核验对应组；默认只将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批归档结果。

| 项 | 判据 | A | B |
|---|---|---|---|
| T01 | 固定源码可导出、团队脚本及基线校验值与镜像 ID 匹配 | 通过 | 通过 |
| T02 | `up.sh --strict` 前后核对、挂载激活和容器镜像一致 | 通过 | 通过 |
| T03 | 包 0.3.0、可见设备数 1、ACL 物理映射正确、未加载 Torch-FL | 通过 | 通过 |
| T04 | 模型权重、输入指纹、批量、前向次数、输出形状及参考侧有限性 | 通过 | 通过 |
| T05 | `flagprof run --check`、`--dry-run` 与 `mode: compare` 五步工作流退出码为 0，双侧 accuracy Store 完整且 blob 逐个校验通过 | 通过 | 通过 |
| T06 | 四面板核验：`identity_diff` 仅声明字段变化、`layer` 全 31 边界完整配对、`first_divergence` 与 `op_sensitivity` 证据完整 | 通过 | 通过 |
| T07 | 离线负例：移除 `--declare` 后重跑 Oracle，正确阻断为 `not_comparable`、`paired_tensors = 0` 并指出阻断字段 | 通过 | 通过 |
| T08 | 双侧 Store 归档打包、校验、恢复后重跑 Oracle 与原报告逐层一致；原始与 `report render` 重绘 HTML 均离线自洽 | 通过 | 通过 |
| T09 | 本次容器移除，相关 die 无进程，计算空闲且 HBM 回落 | 通过 | 通过 |
| T10 | 同精度组件激活：双侧 FlagTree 3.5.1、`cmp` 启用 FlagGems(`mul, rsqrt`) 且 JIT 调用 > 0、第 0 层算子路由准确归因 | 不适用 | 通过 |

A 使用 `ascend-infer-vllm/v1/env/v2`（镜像 ID `2e56022ae5b3`），B 使用 `ascend-train-comm/v3/env/v2`（镜像 ID `e13a15d0d02b`）。两组 Python 3.11.15、torch 2.10.0+cpu、torch_npu 2.10.0、Transformers 5.5.3。本批交付代码已更新锁定为 `FlagPerf dev-1.0@7ea7b031`（Tag `v0.3.0`，合入 PR #20 / `779d54ae` 修复 `compare --check` 顶层 `profile` 读取，离线 463 项单测通过），单入口已恢复执行 `--check` 与 `--dry-run --json`；下表 2026-12-15 910C 全量实测在父提交 `2a4d0197` 上采集，两提交间仅含 `dependencies.py` 单行预检修复，采集、Oracle 与报告路径零变更，按最小增量免全量重跑。已知边界见[已知限制](../../delivery/ascend910c-oracle-diag-r2/LIMITATIONS.md)。

## 双侧对照与归因汇总

| 实测项 | A 原生跨精度（FP32 vs BF16） | B 组件同精度（FlagGems off vs on） |
|---|---|---|
| 启动时间 | 2026-12-15T21:38:22+08:00 | 2026-12-15T21:42:39+08:00 |
| 参考侧 Store（ref） | `20261215T133930Z-npu1-25-9e1e4818`（FP32，输出 `3b464140…`） | `20261215T140130Z-npu1-25-9727e2dc`（BF16 off，输出 `187d6cb9…`） |
| 候选侧 Store（cmp） | `20261215T133946Z-npu1-25-b595b3ab`（BF16，输出 `187d6cb9…`） | `20261215T140148Z-npu1-25-bc494b40`（BF16 on，输出 `187d6cb9…`） |
| 声明允许变化字段 | `["dtype"]`（自动放宽派生 `oracle_id`） | `["flaggems", "include"]` |
| 校验通过张量 blob 数 | ref 129 / cmp 129 | ref 129 / cmp 129 |
| 实际配对张量 / 层边界 | 129 / 31（含全部 28 层，均为 `full`） | 129 / 31（含全部 28 层，均为 `full`） |
| 整体状态 / 算子面板状态 | `partial` / `partial`（5 次 `to.dtype` 配置不同、2 次残差生产者不同） | `comparable` / `ok`（0 失配） |
| 首个差异边界 | `<root>.layers.0#0#out#0`（前序 `<root>.embed_tokens` 一致） | 无（全部 31 边界与 82 算子逐字节一致） |
| 最终输出（1×1024）误差 | `max_abs = 0.001966`、`mae = 0.000391`、`relative_l2 = 0.015858`、`cos = 0.999874` | `max_abs = 0.0`、`relative_l2 = 0.0`、`cos = 1.0` |
| 第 0 层算子数 / 路由归因 | 82（7 等输入、73 异输入、2 生产者不同；`replay_identity = 82`） | 82（82 等输入；路由命中 `mul` 14、`rsqrt` 4；`replay_same_input = 13`） |
| 未声明差异负例阻断 | `not_comparable`，阻断字段 `["dtype", "oracle_id"]`，配对 0 | `not_comparable`，阻断字段 `["flaggems", "include"]`，配对 0 |
| 归档核验文件数与大小 | 30 文件，105,036,160 B（100.2 MiB） | 31 文件，71,578,761 B（68.3 MiB） |
| 启动前与清理后 HBM（MiB） | die 0 从 3149 到 3150 | die 0 从 3150 到 3149、die 1 从 2891 到 2891 |

**如何理解 A 组算子面板的 `partial` 状态**：在 FP32 与 BF16 跨精度对照中，RMSNorm 和 Attention 内的 5 次显式 `aten::to.dtype` 调用目标 dtype 参数必然不同（`float32` vs `bfloat16`），因此记为 5 项 `call_config_mismatch`。其中 `<root>.layers.0#0#op:aten::to.dtype/1/0#0` 输入数值完全一致（前序 FP32 RMSNorm 归约无差异），在类型截断回 BF16 时首次产生 `max_abs = 0.007805`、`relative_l2 = 0.001677` 的舍入误差；另 2 次残差 `aten::add.Tensor` 因 FP32 下无拷贝别名与 BF16 下新建张量导致生产者标识不同。该 `partial` 反映跨精度类型转换的真实语义，非采集缺损。同时 `FlagPerf` 纯算子重放要求双侧 `dtype` 一致，因此 A 组全部 82 条算子行如实标为 `replay_identity`。

## 28 个 Transformer 块逐层精度记录

| 层号 | A `max_abs` | A `relative_l2` | A `cosine` | B `max_abs` | B `relative_l2` | B `cosine` |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.019222 | 0.008337 | 0.999965 | 0.000000 | 0.000000 | 1.000000 |
| 1 | 0.046585 | 0.008288 | 0.999966 | 0.000000 | 0.000000 | 1.000000 |
| 2 | 8.348145 | 0.001398 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 3 | 9.022461 | 0.001513 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 4 | 9.415039 | 0.001583 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 5 | 9.435059 | 0.001581 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 6 | 11.205566 | 0.001871 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 7 | 12.825684 | 0.002135 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 8 | 16.633789 | 0.002764 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 9 | 22.233398 | 0.003695 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 10 | 23.215332 | 0.003858 | 1.000000 | 0.000000 | 0.000000 | 1.000000 |
| 11 | 26.639648 | 0.004432 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 12 | 28.793945 | 0.004794 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 13 | 30.854980 | 0.005142 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 14 | 34.875000 | 0.005803 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 15 | 35.908691 | 0.005982 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 16 | 37.336426 | 0.006236 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 17 | 35.999023 | 0.006017 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 18 | 30.977051 | 0.005220 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 19 | 21.152832 | 0.003691 | 0.999999 | 0.000000 | 0.000000 | 1.000000 |
| 20 | 15.622559 | 0.002991 | 0.999998 | 0.000000 | 0.000000 | 1.000000 |
| 21 | 6.313965 | 0.002073 | 0.999998 | 0.000000 | 0.000000 | 1.000000 |
| 22 | 4.351257 | 0.001955 | 0.999998 | 0.000000 | 0.000000 | 1.000000 |
| 23 | 5.400391 | 0.002467 | 0.999997 | 0.000000 | 0.000000 | 1.000000 |
| 24 | 9.882812 | 0.002987 | 0.999997 | 0.000000 | 0.000000 | 1.000000 |
| 25 | 12.490723 | 0.003514 | 0.999996 | 0.000000 | 0.000000 | 1.000000 |
| 26 | 15.325684 | 0.004089 | 0.999994 | 0.000000 | 0.000000 | 1.000000 |
| 27 | 120.688965 | 0.066740 | 0.998161 | 0.000000 | 0.000000 | 1.000000 |

每层为 `[9, 1024]`（9,216 个元素）的完整 FP64 数值对照，非有限值失配均为 0。A 组在 `layers.27` 处原始隐藏态幅值放大导致 `max_abs = 120.69`（`relative_l2 = 0.0667`），经最终 RMSNorm、last-token pooling 与 L2 归一化后，最终输出向量收束至 `max_abs = 0.001966`、`cosine = 0.999874`。关于 B 组前期试跑观测到的 FlagGems 首次 autotune 偶发非确定性现象，见[两组结果解读](../../delivery/ascend910c-oracle-diag-r2/COMPARISON.md)与[已知限制](../../delivery/ascend910c-oracle-diag-r2/LIMITATIONS.md)。

## 如何核验

1. 获取并校验第二批离线交付包 `ascend910c-oracle-diag-r2.tar.gz`（117,167,168 B / 111.74 MiB，SHA-256 `461a6853958558826fad287692f5b610980d9ec0ebdb2d73d0acdffefeeef4fe`，获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后打开 `reports/oracle-native/report.html` 与 `reports/oracle-components/report.html`，依次检查「比较条件」「逐层数值差异与首差异」「算子敏感度」。HTML 已完成数据解码、零外链检查与 `report render` 重绘一致校验。
2. 对照同目录 `result.json` 的 `results -> oracle.identity_diff / oracle.layer / oracle.first_divergence / oracle.op_sensitivity`，以及 `negative-undeclared/result.json` 的阻断字段。
3. 交付包 `artifacts/oracle-native/archive`（30 文件，105,036,160 B）与 `artifacts/oracle-components/archive`（31 文件，71,578,761 B）保留双侧 `flagprof delivery` 可搬运归档，可在无 NPU 机器上执行 `delivery verify`、`delivery restore` 与 `report oracle` 独立复算。节点完整原始日志位于 `npu1-25:/tmp/oracle-ascend910c-20261215-213822-0g_n2h31`（A 原生跨精度组）与 `npu1-25:/tmp/oracle-ascend910c-20261215-214239-pg8n47yf`（B 组件同精度组），仓内仅存轻量摘要。
