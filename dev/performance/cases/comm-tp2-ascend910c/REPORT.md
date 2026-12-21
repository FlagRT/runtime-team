# 昇腾 910C 双卡 TP2 通信分析（HCCL 与 FlagCX 对照）验收记录

**达标，10/10 项通过。** 在团队锁定训练/通信基座环境（`ascend-train-comm/v4/env/v0`，挂载 `FlagCX@62fe6153`，内置 `flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`、`cann-shmem 1.6.0`）的 910C 双 die（物理 die 0、1）上，使用固定输入 `Qwen3-Embedding-0.6B`（BF16、batch 1、eager、`warmup=1, forwards=2`）完成 **HCCL 原生通信** 与 **FlagCX 通信** 双后端单机 TP2 全链路采集、跨 rank 对齐、设备事件关联、双后端性能对比、未声明差异负例阻断、可搬运组归档恢复复算与离线 HTML 重绘核验。两侧各 2 个 rank 产出逐字节完全一致的 `[1, 1024]` 有限输出向量（`51accf4e87cf...`），HCCL 与 FlagCX 均完成 `168/168` 次模型 AllReduce 跨 rank 精确配对（每次前向 56 次 × 3 次前向：1 warmup + 2 measure）、`168/168` 设备事件关联（`device_link_status = linked`）与控制面通信分离（每组 `2` 条 `control_calls`）。在声明 `["comm_backend", "communication"]` 后，双后端对比判定为 `comparable`，实测 rank 0 前向均值 HCCL `112.61 ms` vs FlagCX `117.18 ms`（`+4.1%`），rank 1 HCCL `120.00 ms` vs FlagCX `116.27 ms`（`-3.1%`）；移除差异声明后负例准确阻断为 `not_comparable` 且零数值 delta 泄露。两组组归档（HCCL 287 文件 / 236.0 MB，FlagCX 295 文件 / 224.9 MB）离线校验、恢复复算与 6 份离线 HTML 全部一致，退场清理无残留。

验证在 `npu1-25` 同板卡双 die（物理 die 0、1，`npu:0 -> chip:0`、`npu:1 -> chip:1`）上执行；临时容器内以 `--no-deps` 安装纯 Python 固定依赖 `accelerate==1.10.1`（SHA-256 `3621cff6...`，供 `transformers 5.5.3` `tp_plan='auto'` 使用）及 `flagperf-inference==0.3.0`，不覆盖任何镜像固化包。

[机器摘要](evidence/summary.json) · [版本锁](../../delivery/ascend910c-comm-telemetry-replay-r3/versions.json) · [环境准备](env/README.md) · [已知限制](../../delivery/ascend910c-comm-telemetry-replay-r3/LIMITATIONS.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 节点、Docker Compose v2、Git、tar、npu-smi、Python 3.9+（含 PyYAML，本批实测宿主机为 3.12.16）、团队锁定训练/通信镜像 `ascend-train-comm/v4/env/v0`、基线仓、FlagPerf 仓、`FlagCX@62fe6153`、固定版本 `accelerate==1.10.1` wheel、本地只读 `Qwen3-Embedding-0.6B` 模型权重和 2 枚空闲 die。按[环境说明](env/README.md)准备后执行。

```bash
bash dev/performance/cases/comm-tp2-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。默认复验只将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批归档结果。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定源码可导出、团队基线文件校验值、干净 `FlagCX@62fe6153`、`accelerate==1.10.1` SHA-256、模型权重与镜像 ID 匹配 | 通过 |
| T02 | `baseline.py check` 启动前后核对通过、容器 `v4/env/v0` 达到 `healthy` 且运行镜像一致 | 通过 |
| T03 | 推理包 `0.3.0`、`accelerate 1.10.1` 与固化组件版本核验、可见设备数 2、ACL 物理映射 `chip:0/chip:1` 正确、未加载 Torch-FL | 通过 |
| T04 | `comm_tp2.yaml --check` / `--dry-run` / `run` 完成；双后端 4 份 `runner.json` 身份、模型/输入哈希与跨 rank/跨后端输出向量完全一致，FlagCX 携带 `source_sha256` | 通过 |
| T05 | 9 步工作流全部 `exit_code=0`，4 份 rank 级 `inspect/2` 均为 `complete` 且 trace 完整性 `verified` | 通过 |
| T06 | HCCL 组报告 `complete`（`issues=[]`、`device_link_status=linked`），168/168 AllReduce 跨 rank 配对与设备关联、控制面分离、双 rank 设备事件非空 | 通过 |
| T07 | FlagCX 组报告 `complete`（`issues=[]`、`device_link_status=linked`），168/168 AllReduce 跨 rank 配对与设备关联、控制面分离、双 rank 设备事件非空 | 通过 |
| T08 | 双后端性能对照（`declare: auto` → `["comm_backend", "communication"]`）状态 `comparable` 含有效 delta；空声明负例阻断为 `not_comparable` 且零数值泄露 | 通过 |
| T09 | HCCL 与 FlagCX 双组 Store 经 `delivery publish/verify/restore` 恢复重跑组报告逐项一致；3 份原始与 3 份 `report render` 重绘 HTML 离线自洽 | 通过 |
| T10 | 容器移除，die 0/1 无残留进程，计算空闲且 HBM 回落 | 通过 |

环境为 `ascend-train-comm/v4/env/v0`（镜像 ID `9d3b597d60b6`），Python 3.11.15、torch 2.10.0+cpu、torch_npu 2.10.0、transformers 5.5.3、`FlagCX@62fe6153`（源码路径 `/workspace/FlagCX/plugin/torch/flagcx`）；产品代码锁定为 `FlagPerf dev-1.0@039ed9a6`（推理包 `0.3.0`）。

## 实测通信指标与双后端对照

### 1. HCCL 与 FlagCX 双卡 TP2 组报告明细

| 观察项 | HCCL 原生组（`ref`） | FlagCX 通信组（`cmp`） |
|---|---|---|
| 组 ID（`group_id`） | `96cbec660f4e4cf89b6a0084664329cc` | `e4c8001fe82f457d92ab06f45c592854` |
| 物理 die 映射 | `npu:0 -> chip:0`，`npu:1 -> chip:1` | `npu:0 -> chip:0`，`npu:1 -> chip:1` |
| 通信后端与源码指纹 | `hccl`（原生 CANN） | `flagcx`（`source_sha256: 9490c8ed...`） |
| 输出向量摘要（4 rank × 2 forwards） | `51accf4e87cf...`（全有限，rank 0/1 一致） | `51accf4e87cf...`（与 HCCL 逐字节全等） |
| 组报告状态 / 设备关联 | `complete` / `linked`（`issues = []`） | `complete` / `linked`（`issues = []`） |
| 模型 AllReduce 配对 / 设备关联 | `168 / 168`（`56/forward`：warmup 56 + measure 112） | `168 / 168`（`56/forward`：warmup 56 + measure 112） |
| 控制面通信调用（`control_calls`） | 2（rank 0/1 各 1） | 2（rank 0/1 各 1） |
| 单 rank 原始 trace 记录数 / 设备事件数 | `15,905` / `15,774`（含 compute 6,025、comm 168、memcpy 1,347） | `15,734` / `15,605`（含 compute 6,025、comm 168、memcpy 1,347） |
| 跨 rank 对齐通信累计时长（min / max 和） | `68.278 ms` / `300.831 ms` | `30.928 ms` / `66.341 ms` |
| 单次 AllReduce 跨 rank 中位时长（min / max / 差值） | `150.58 us` / `1,142.13 us` / `981.38 us` | `146.36 us` / `232.87 us` / `84.26 us` |

### 2. 双后端前向性能对照（`device-comparison/1`，`measure` 阶段）

| 指标（`scope=forward`, `batch=1`, `seq_len=9`） | HCCL（baseline） | FlagCX（candidate） | 差值（delta） | 相对变化 | 状态 |
|---|---:|---:|---:|---:|---|
| rank 0 `mean_ns` / `median_ns` | `112.61 ms` | `117.18 ms` | `+4.57 ms` | `+4.1%` | `comparable` |
| rank 0 `p95_ns` | `117.02 ms` | `119.95 ms` | `+2.94 ms` | `+2.5%` | `comparable` |
| rank 0 `samples_per_second` | `8.88 samples/s` | `8.53 samples/s` | `-0.35 samples/s` | `-3.9%` | `comparable` |
| rank 1 `mean_ns` / `median_ns` | `120.00 ms` | `116.27 ms` | `-3.72 ms` | `-3.1%` | `comparable` |
| rank 1 `p95_ns` | `123.42 ms` | `118.42 ms` | `-5.00 ms` | `-4.1%` | `comparable` |
| rank 1 `samples_per_second` | `8.33 samples/s` | `8.60 samples/s` | `+0.27 samples/s` | `+3.2%` | `comparable` |
| 未声明差异负例（`differences: []`） | — | — | `None`（全阻断） | — | `not_comparable` |

### 3. 归档恢复与清理

- **双组可搬运归档**：`delivery publish` 分别打包 HCCL 组（287 文件、235,970,817 B）与 FlagCX 组（295 文件、224,945,770 B），均通过 `delivery verify`；恢复至新目录后重跑 `flagprof report <restored_group>/group.json`，`backend`、`status`、`model_call_count`、`paired_model_calls`、`device_link_status` 与 `rank_counts` 与原报告逐字段一致。
- **离线 HTML 与清理**：HCCL、FlagCX、双后端对比共 3 份原始 HTML 与 3 份 `report render` 重绘 HTML 均离线自洽且区块记录数逐项一致（`communication.aligned: 168`、`comparison.metrics: 8`）。容器彻底移除，die 0 HBM `3154 -> 3152 MiB`、die 1 HBM `2894 -> 2894 MiB`，零残留进程、AI Core 0%。

## 如何核验

1. 获取并校验第三批离线交付包 `ascend910c-comm-telemetry-replay-r3.tar.gz`（大小、SHA-256 与获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后打开 `reports/comm-hccl/report.html`、`reports/comm-flagcx/report.html` 与 `reports/comm-compare/report.html`，核对 168 次 AllReduce 跨 rank 对齐视图、设备关联状态与双后端前向对比指标。
2. 对照 `artifacts/comm-tp2/metrics.json` 与未声明差异负例 `artifacts/comm-tp2/negative-undeclared/result.json`。
3. 使用 `artifacts/comm-tp2/archive-hccl`（287 文件，235,970,817 B）与 `artifacts/comm-tp2/archive-flagcx`（295 文件，224,945,770 B）在无 NPU 机器执行 `flagprof delivery verify`、`delivery restore` 与 `flagprof report <restored_group>/group.json` 独立复现双卡通信组报告。节点完整原始日志位于 `npu1-25:/tmp/comm-tp2-ascend910c-20261220-154547-feaoa02d`，仓内仅存轻量摘要。
