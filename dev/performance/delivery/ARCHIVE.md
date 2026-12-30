# FlagPerf 阶段交付 —— 离线归档清单

> 机器无关清单（规范参照 [`dev/images/README.md`](../../images/README.md) §4.2 与 [`CASE-TEMPLATE.md`](../../images/CASE-TEMPLATE.md) §2 规则 4）。离线压缩包与完整运行日志不入 Git 仓；各机器上的实体绝对路径登记于同目录不追踪的 `BACKUP.local`。

## 昆仑芯 P800 阶段交付

产品代码固定于 [FlagPerf dev-1.0@40c52e9b](https://github.com/FlagRT/FlagPerf/tree/40c52e9be5676d42d5cb1bb57bba4b48a88bed0b)（[PR #26](https://github.com/FlagRT/FlagPerf/pull/26)，Tag [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)）：受本轮修复影响的 4 格（F01/F02/B1/O1）真机证据锚定直接祖先 `2bd521ff`（与 `v0.3.2` 零功能代码差异），其余 5 格（F03–F06、B2）沿用 [FlagPerf dev-1.0@18fa059e](https://github.com/FlagRT/FlagPerf/tree/18fa059eee7f8463a934e4f718e56003c98c79c7) 真机证据。本期使用单一[九格阶段交付包](kunlunxin-p800-stage-20261230/README.md)，含 261/262 项通过记录、九格工作表、原生报告与 9 份可搬运归档（F04 仅收录 `BKCL_INFERENCE=1` 的 13/13 正式复验；O1 团队算子栈独立复现排障材料不随包分发）。文件名为 `kunlunxin-p800-stage-20261230.tar.gz`，压缩包及同名 `.sha256` 在本机 `BACKUP.local` 登记。

| 离线包 | 大小（B） | SHA-256 | 协调仓内容提交 | 包内校验文件数 |
|---|---:|---|---|---:|
| `kunlunxin-p800-stage-20261230.tar.gz` | 744,931,779 | `bcc450d430d322b0d18ca680eec70bba9c02e03e1c441d4b4b8b0f22b817f044` | `c6b5d46541eede323680abaa80fc972ca2b34a14` | 9,289 |

解压复核通过。已核对 9 份可搬运归档、72 个 HTML 页面的 566 个本地链接、6,815 处 Markdown 附件链接、完整评审补丁与九格工作表。

在离线包所在目录执行以下命令，校验成功后打开解压目录中的 `index.html`。

```bash
batch=kunlunxin-p800-stage-20261230
sha256sum -c "$batch.tar.gz.sha256" &&
out=$(mktemp -d) &&
tar -xzf "$batch.tar.gz" -C "$out" &&
(cd "$out/$batch" && sha256sum -c --quiet SHA256SUMS)
```

推理与算子运行时分别按[推理镜像归档](../../images/kunlun-infer-vllm/v2/ARCHIVE.md)和[算子镜像归档](../../images/kunlun-operator-runtime/v3/ARCHIVE.md)恢复。镜像、模型文件与完整执行工作区另存。各组环境和设备要求见[共同前提](../cases/_kunlunxin/README.md)。

### 可搬运归档

| 功能 | 包内相对路径 | 文件数 | 载荷大小（B） | 回传复核 |
|---|---|---:|---:|---|
| F01 | `artifacts/profile-kunlunxin/components/archive` | 43 | 214,252,180 | 已校验并恢复 |
| F01 | `artifacts/profile-kunlunxin/native/archive` | 43 | 213,670,751 | 已校验并恢复 |
| F02 | `artifacts/oracle-kunlunxin/components/archive-oracle` | 30 | 137,075,240 | 已校验并恢复 |
| F02 | `artifacts/oracle-kunlunxin/native/archive-oracle` | 30 | 12,991,344 | 已校验并恢复 |
| F03 | `artifacts/runtime-diagnosis-kunlunxin/native/archive` | 33 | 328,086 | 已校验并恢复 |
| F04 | `artifacts/comm-tp2-kunlunxin/runtime/archive-flagcx` | 87 | 315,977,586 | 已校验并恢复 |
| F04 | `artifacts/comm-tp2-kunlunxin/runtime/archive-nccl` | 87 | 319,823,705 | 已校验并恢复 |
| F05 | `artifacts/telemetry-kunlunxin/native/archive` | 30 | 562,042 | 已校验并恢复 |
| F06 | `artifacts/components-replay-kunlunxin/runtime/archive-components` | 148 | 618,717,519 | 已校验并恢复 |

### 真机原始记录

| 功能 | 执行机器与目录 | 判定 |
|---|---|---|
| F01 | `P800-C:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/profile-kunlunxin-1wz1tr__/` | [摘要](../cases/profile-kunlunxin/evidence/summary.json) |
| F02 | `P800-C:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/oracle-kunlunxin-7i4tigex/` | [摘要](../cases/oracle-kunlunxin/evidence/summary.json) |
| F03 | `P800-C:/data1/home/kzhang519/flagperf-stage-20261229/runs/runtime-diagnosis-kunlunxin-_1gqhgzc/` | [摘要](../cases/runtime-diagnosis-kunlunxin/evidence/summary.json) |
| F04 | `P800-A:/data_427/kzhang519/f04-release-20261230/runs/comm-tp2-kunlunxin-1gu938uu/` | [摘要](../cases/comm-tp2-kunlunxin/evidence/summary.json) |
| F05 | `P800-A:/data_427/kzhang519/flagperf-p800-20261229/runs/telemetry-kunlunxin-qg3kj9cy/` | [摘要](../cases/telemetry-kunlunxin/evidence/summary.json) |
| F06 | `P800-A:/data_427/kzhang519/flagperf-p800-20261229/runs/components-replay-kunlunxin-fsbftjiq/` | [摘要](../cases/components-replay-kunlunxin/evidence/summary.json) |
| B1 | `P800-A:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/base-benchmark-kunlunxin-pdft25a7/` | [摘要](../cases/base-benchmark-kunlunxin/evidence/summary.json) |
| B2 | `P800-A:/data_427/kzhang519/flagperf-p800-20261229/runs/toolkit-kunlunxin-m65x72eb/` | [摘要](../cases/toolkit-kunlunxin/evidence/summary.json) |
| O1 | `P800-A:/data_427/kzhang519/flagperf-p800-fix-20261230/runs/operation-kunlunxin-xnxy6m97/` | [摘要](../cases/operation-kunlunxin/evidence/summary.json) |

## 1. 昇腾 910C 阶段交付离线压缩包（四批覆盖 F01 – F06 + B1/B2/O1 全部 9 格）

> 第一批 F01 独立成包；第二批 F02（Oracle 精度差分）与 F03（运行时监控与停滞诊断）合打为同一批次包；第三批 F04（双卡 TP2 通信分析）、F05（设备资源遥测）与 F06（组件对照与算子重放）合打为同一批次包；第四批 B1（Base Benchmark）、B2（厂商 Toolkit）与 O1（Operation 代表算子 + 52 算子全矩阵）合打为同一批次包（至此昇腾 910C 阶段矩阵全部 9/9 格完成）。

| 批次与覆盖范围 | 文件名 | 大小 | SHA-256（压缩包） | 对应产品版本 | 内容与获取方式 |
|---|---|---|---|---|---|
| 第一批：F01 单卡推理 Profiling（原生 + 组件） | `ascend910c-profile-r1.tar.gz` | 22,733,410 B（21.68 MiB） | `8a061b546feb07f4ecb077d996e8e5def6aa4f75e8cb3c188eae0f98fa16202f` | `FlagPerf dev-1.0@2a4d0197`（`flagperf-inference 0.3.0`） | 201 文件：导览页 `index.html`、2 份离线 HTML 报告、2 份可搬运 Store 归档、源码包 `FlagPerf-2a4d0197-inference.tar.gz`、审阅补丁、工作表与 `SHA256SUMS`。获取：由方向负责人线下/共享存储移交；验收机本机路径见 `BACKUP.local`（工作区 `personal/deliveries/ascend910c-profile-r1.tar.gz`）。 |
| 第二批：F02 Oracle 精度差分 + F03 运行时监控停滞诊断（2026-12-16 刷新重打） | `ascend910c-oracle-diag-r2.tar.gz` | 117,167,168 B（111.74 MiB） | `461a6853958558826fad287692f5b610980d9ec0ebdb2d73d0acdffefeeef4fe` | `FlagPerf` Tag `v0.3.0` / `dev-1.0@7ea7b031`（910C 全量实测沿用 `2a4d0197`） | 241 文件：导览页 `index.html`、5 份离线 HTML 报告、3 份可搬运 Store/监控闭包归档、源码包 `FlagPerf-7ea7b031-inference.tar.gz`、最新审阅补丁、累计工作表与 `SHA256SUMS`。获取：由方向负责人线下/共享存储移交；验收机本机路径见 `BACKUP.local`（工作区 `personal/deliveries/ascend910c-oracle-diag-r2.tar.gz`）。 |
| 第三批：F04 双卡通信 + F05 设备遥测 + F06 组件对照与算子重放（2026-12-20） | `ascend910c-comm-telemetry-replay-r3.tar.gz` | 103,597,448 B（98.80 MiB） | `e87a6b4eb9219ad021b01b10cd911201783448de4829731494e88f855a74b032` | `FlagPerf dev-1.0@039ed9a6`（基于 `v0.3.0`，`flagperf-inference 0.3.0`） | 701 文件：导览页 `index.html`、9 份离线 HTML 报告、4 份可搬运组/监控闭包/重放归档、源码包 `FlagPerf-039ed9a6-inference.tar.gz`、与主交付提交 1:1 对齐的审阅补丁、累计 6 格工作表与 `SHA256SUMS`。获取：由方向负责人线下/共享存储移交；验收机本机路径见 `BACKUP.local`（工作区 `personal/deliveries/ascend910c-comm-telemetry-replay-r3.tar.gz`）。 |
| 第四批：B1 Base Benchmark + B2 厂商 Toolkit + O1 Operation 全矩阵（2026-12-20 刷新重打） | `ascend910c-base-toolkit-op-r4.tar.gz` | 3,045,857 B（2.90 MiB） | `8cd9265f9d5268db7f40a22979d5d42b3cdc8d90b672edb2c76f183fa7f66b91` | `FlagPerf dev-1.0@840971be`（PR #22 修复 `operation/runtime/__init__.py`，`base/` 零改动沿用 `039ed9a6` 实测，`v4` 零 shim 离线单测 852 项全绿） | 195 文件：导览页 `index.html`、B1 10 份官方报告与监控 SVG、B2 主/监控报告与 18 张 SVG 图表、O1 零 shim 代表算子/msprof 时间线/离线诊断及 52 算子 308 适用组合全矩阵报告与 JSON、源码包 `FlagPerf-840971be-base-operation.tar.gz`、与主交付提交 `f74e7d6` 1:1 对齐的审阅补丁、累计 9/9 格工作表（B1 注明含 FlagCX 析构限制）与 `SHA256SUMS`。获取：由方向负责人线下/共享存储移交；验收机本机路径见 `BACKUP.local`（工作区 `personal/deliveries/ascend910c-base-toolkit-op-r4.tar.gz`）。 |

## 2. 包内可搬运 FlagPerf 归档明细（按 F01 – F06 索引）

| 功能与分组 | 所属离线交付包 | 包内归档路径 | 文件数 | 大小（B） | 离线复核说明 |
|---|---|---|---:|---:|---|
| F01 · A 华为昇腾官方推理基座 | `ascend910c-profile-r1.tar.gz` | `artifacts/native/archive` | 127 | 106,921,366 | `flagprof delivery verify/restore` 后执行 `inspect --verify --json` |
| F01 · B 团队训练基座组件补充 | `ascend910c-profile-r1.tar.gz` | `artifacts/components/archive` | 132 | 113,371,932 | 同上，核对路由命中与设备事件 |
| F02 · A 跨精度（FP32 vs BF16） | `ascend910c-oracle-diag-r2.tar.gz` | `artifacts/oracle-native/archive` | 30 | 105,036,160 | `delivery verify/restore` 后重跑 `report oracle` 核对 129 张量/31 边界 |
| F02 · B 同精度组件（FlagGems off vs on） | `ascend910c-oracle-diag-r2.tar.gz` | `artifacts/oracle-components/archive` | 31 | 71,578,761 | 同上，核对 31 边界与第 0 层 82 算子逐字节一致 |
| F03 · 运行时监控与暂停 9s 停滞诊断 | `ascend910c-oracle-diag-r2.tar.gz` | `artifacts/diag/archive-pause` | 33 | 247,432 | `delivery verify/restore` 后重生成报告，核对监控闭包与 2 条 Finding 修订 |
| F04 · 双卡 TP2 通信分析（HCCL 组） | `ascend910c-comm-telemetry-replay-r3.tar.gz` | `artifacts/comm-tp2/archive-hccl` | 287 | 235,970,817 | `delivery verify/restore` 后重跑 `report <group>/group.json`，核对 168/168 AllReduce 与设备关联 |
| F04 · 双卡 TP2 通信分析（FlagCX 组） | `ascend910c-comm-telemetry-replay-r3.tar.gz` | `artifacts/comm-tp2/archive-flagcx` | 295 | 224,945,770 | 同上，核对 FlagCX 168/168 AllReduce 与双 rank 计数一致 |
| F05 · 宿主机 DCMI 设备资源遥测（监控闭包） | `ascend910c-comm-telemetry-replay-r3.tar.gz` | `artifacts/telemetry/archive-telemetry` | 31 | 552,432 | `delivery verify/restore` 后重跑任务报告，核对 `resource` 面板 1,081 行与 `measure` 能耗 |
| F06 · 组件对照与算子重放（精度 + pow 重放 4-Store） | `ascend910c-comm-telemetry-replay-r3.tar.gz` | `artifacts/components-replay/archive-accuracy-replay` | 46 | 71,641,984 | `delivery verify/restore` 后重跑 `report oracle --replay-ref-run --replay-cmp-run`，核对 31 层与 `pow.Tensor_Scalar` 重放 |

## 3. 执行节点完整原始日志目录（不入仓）

| 功能与分组 | 执行节点与绝对路径 | 对应摘要 |
|---|---|---|
| F01 · A 原生推理 | `npu1-25:/tmp/profile-ascend910c-20261215-163450-91kh8e6q` | [`profile-ascend910c/evidence/native/summary.json`](../cases/profile-ascend910c/evidence/native/summary.json) |
| F01 · B 训练基座组件 | `npu1-25:/tmp/profile-ascend910c-20261215-163752-gczu4oof` | [`profile-ascend910c/evidence/components/summary.json`](../cases/profile-ascend910c/evidence/components/summary.json) |
| F02 · A 原生跨精度 | `npu1-25:/tmp/oracle-ascend910c-20261215-213822-0g_n2h31` | [`oracle-ascend910c/evidence/native/summary.json`](../cases/oracle-ascend910c/evidence/native/summary.json) |
| F02 · B 训练基座组件 | `npu1-25:/tmp/oracle-ascend910c-20261215-214239-pg8n47yf` | [`oracle-ascend910c/evidence/components/summary.json`](../cases/oracle-ascend910c/evidence/components/summary.json) |
| F03 · 运行时监控停滞诊断 | `npu1-25:/tmp/runtime-diagnosis-ascend910c-20261215-220539-z1l_qqui` | [`runtime-diagnosis-ascend910c/evidence/summary.json`](../cases/runtime-diagnosis-ascend910c/evidence/summary.json) |
| F04 · 双卡 TP2 通信分析（HCCL + FlagCX） | `npu1-25:/tmp/comm-tp2-ascend910c-20261220-154547-feaoa02d` | [`comm-tp2-ascend910c/evidence/summary.json`](../cases/comm-tp2-ascend910c/evidence/summary.json) |
| F05 · 宿主机 DCMI 设备资源遥测 | `npu1-25:/tmp/telemetry-ascend910c-20261220-121116-cswhw8v3` | [`telemetry-ascend910c/evidence/summary.json`](../cases/telemetry-ascend910c/evidence/summary.json) |
| F06 · 组件对照与算子重放 | `npu1-25:/tmp/components-replay-ascend910c-20261220-130134-j3pe2lpi` | [`components-replay-ascend910c/evidence/summary.json`](../cases/components-replay-ascend910c/evidence/summary.json) |
| B1 · Base Benchmark（10 实测 + 5 跳测） | `npu1-25:/tmp/base-benchmark-ascend910c-20261220-165604-8mu02i4r` | [`base-benchmark-ascend910c/evidence/summary.json`](../cases/base-benchmark-ascend910c/evidence/summary.json) |
| B2 · 厂商 Toolkit（宿主机非 root 13 项） | `npu1-25:/tmp/toolkit-ascend910c-20261220-170523-ee8r8moh` | [`toolkit-ascend910c/evidence/summary.json`](../cases/toolkit-ascend910c/evidence/summary.json) |
| O1 · Operation（零 shim 代表算子 + 52 算子全矩阵） | `npu1-25:/tmp/operation-ascend910c-20261220-211814-qsk2xlc2` | [`operation-ascend910c/evidence/summary.json`](../cases/operation-ascend910c/evidence/summary.json) · [`full_matrix_summary.json`](../cases/operation-ascend910c/evidence/full_matrix_summary.json) |

## 4. 依赖的团队基础镜像归档指针

- **华为昇腾官方推理镜像（第一、二批）**（`ascend-infer-vllm/v1`）：公开 registry 按 digest 拉取，详见 [`dev/images/ascend-infer-vllm/v1/image.baseline.yaml`](../../images/ascend-infer-vllm/v1/image.baseline.yaml)。
- **团队训练基座镜像（第一、二批）**（`ascend-train-comm/v3`）：离线包 `train-comm-v3-round4-npu11-e13a15d0d02b.tar.gz`（10.5 GiB，SHA-256 `c1890db494de27de9671c06fe0129f012bbdcac43cfce4c53dd065f739703c22`），权威归档说明见 [`dev/images/ascend-train-comm/v3/ARCHIVE.md`](../../images/ascend-train-comm/v3/ARCHIVE.md)。
- **现行昇腾推理固化镜像（第三批 F05）**（`ascend-infer-vllm/v2`）：镜像 ID `sha256:69db39d9e82f...`，离线包 SHA-256 `7e1e2f5ca9088d9444adde85c372d700b36d06e5fd42edea619dbff8a2ee2e30`，权威归档说明见 [`dev/images/ascend-infer-vllm/v2/ARCHIVE.md`](../../images/ascend-infer-vllm/v2/ARCHIVE.md)。
- **现行昇腾训练/通信固化镜像（第三批 F04 / F06 与第四批 B1 / O1）**（`ascend-train-comm/v4`）：镜像 ID `sha256:9d3b597d60b6...`，离线包 SHA-256 `23f3e09e4ed76f302d062cffd67397523a7cf86a33dc33986e8182cb91b541c9`，权威归档说明见 [`dev/images/ascend-train-comm/v4/ARCHIVE.md`](../../images/ascend-train-comm/v4/ARCHIVE.md)。

## 5. 校验与离线解包命令

取得压缩包及对应 `.sha256` 文件后，在任意无 NPU 的 Linux 环境执行：

```bash
sha256sum -c ascend910c-profile-r1.tar.gz.sha256
sha256sum -c ascend910c-oracle-diag-r2.tar.gz.sha256
sha256sum -c ascend910c-comm-telemetry-replay-r3.tar.gz.sha256
sha256sum -c ascend910c-base-toolkit-op-r4.tar.gz.sha256
tar -xzf ascend910c-profile-r1.tar.gz
tar -xzf ascend910c-oracle-diag-r2.tar.gz
tar -xzf ascend910c-comm-telemetry-replay-r3.tar.gz
tar -xzf ascend910c-base-toolkit-op-r4.tar.gz
(cd ascend910c-profile-r1 && sha256sum -c SHA256SUMS)
(cd ascend910c-oracle-diag-r2 && sha256sum -c SHA256SUMS)
(cd ascend910c-comm-telemetry-replay-r3 && sha256sum -c SHA256SUMS)
(cd ascend910c-base-toolkit-op-r4 && sha256sum -c SHA256SUMS)
```
