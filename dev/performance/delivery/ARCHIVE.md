# FlagPerf 阶段交付 —— 离线归档清单

> 机器无关清单（规范参照 [`dev/images/README.md`](../../images/README.md) §4.2 与 [`CASE-TEMPLATE.md`](../../images/CASE-TEMPLATE.md) §2 规则 4）。离线压缩包与完整运行日志不入 Git 仓；各机器上的实体绝对路径登记于同目录不追踪的 `BACKUP.local`。

## 1. 阶段交付离线压缩包（两批覆盖 F01 / F02 / F03 三项样例）

> 第一批 F01 独立成包；第二批 F02（Oracle 精度差分）与 F03（运行时监控与停滞诊断）合打为同一批次包（内含三份可搬运归档与五份离线 HTML 报告）。

| 批次与覆盖范围 | 文件名 | 大小 | SHA-256（压缩包） | 对应产品版本 | 内容与获取方式 |
|---|---|---|---|---|---|
| 第一批：F01 单卡推理 Profiling（原生 + 组件） | `ascend910c-profile-r1.tar.gz` | 22,733,410 B（21.68 MiB） | `8a061b546feb07f4ecb077d996e8e5def6aa4f75e8cb3c188eae0f98fa16202f` | `FlagPerf dev-1.0@2a4d0197`（`flagperf-inference 0.3.0`） | 201 文件：导览页 `index.html`、2 份离线 HTML 报告、2 份可搬运 Store 归档、源码包 `FlagPerf-2a4d0197-inference.tar.gz`、审阅补丁、工作表与 `SHA256SUMS`。获取：由方向负责人线下/共享存储移交；验收机本机路径见 `BACKUP.local`（工作区 `personal/deliveries/ascend910c-profile-r1.tar.gz`）。 |
| 第二批：F02 Oracle 精度差分 + F03 运行时监控停滞诊断（2026-12-16 刷新重打） | `ascend910c-oracle-diag-r2.tar.gz` | 117,167,168 B（111.74 MiB） | `461a6853958558826fad287692f5b610980d9ec0ebdb2d73d0acdffefeeef4fe` | `FlagPerf` Tag `v0.3.0` / `dev-1.0@7ea7b031`（910C 全量实测沿用 `2a4d0197`） | 241 文件：导览页 `index.html`、5 份离线 HTML 报告、3 份可搬运 Store/监控闭包归档、源码包 `FlagPerf-7ea7b031-inference.tar.gz`、最新审阅补丁、累计工作表与 `SHA256SUMS`。获取：由方向负责人线下/共享存储移交；验收机本机路径见 `BACKUP.local`（工作区 `personal/deliveries/ascend910c-oracle-diag-r2.tar.gz`）。 |

## 2. 包内可搬运 FlagPerf 归档明细（按 F01 / F02 / F03 索引）

| 功能与分组 | 所属离线交付包 | 包内归档路径 | 文件数 | 大小（B） | 离线复核说明 |
|---|---|---|---:|---:|---|
| F01 · A 华为昇腾官方推理基座 | `ascend910c-profile-r1.tar.gz` | `artifacts/native/archive` | 127 | 106,921,366 | `flagprof delivery verify/restore` 后执行 `inspect --verify --json` |
| F01 · B 团队训练基座组件补充 | `ascend910c-profile-r1.tar.gz` | `artifacts/components/archive` | 132 | 113,371,932 | 同上，核对路由命中与设备事件 |
| F02 · A 跨精度（FP32 vs BF16） | `ascend910c-oracle-diag-r2.tar.gz` | `artifacts/oracle-native/archive` | 30 | 105,036,160 | `delivery verify/restore` 后重跑 `report oracle` 核对 129 张量/31 边界 |
| F02 · B 同精度组件（FlagGems off vs on） | `ascend910c-oracle-diag-r2.tar.gz` | `artifacts/oracle-components/archive` | 31 | 71,578,761 | 同上，核对 31 边界与第 0 层 82 算子逐字节一致 |
| F03 · 运行时监控与暂停 9s 停滞诊断 | `ascend910c-oracle-diag-r2.tar.gz` | `artifacts/diag/archive-pause` | 33 | 247,432 | `delivery verify/restore` 后重生成报告，核对监控闭包与 2 条 Finding 修订 |

## 3. 执行节点完整原始日志目录（不入仓）

| 功能与分组 | 执行节点与绝对路径 | 对应摘要 |
|---|---|---|
| F01 · A 原生推理 | `npu1-25:/tmp/profile-ascend910c-20261215-163450-91kh8e6q` | [`profile-ascend910c/evidence/native/summary.json`](../cases/profile-ascend910c/evidence/native/summary.json) |
| F01 · B 训练基座组件 | `npu1-25:/tmp/profile-ascend910c-20261215-163752-gczu4oof` | [`profile-ascend910c/evidence/components/summary.json`](../cases/profile-ascend910c/evidence/components/summary.json) |
| F02 · A 原生跨精度 | `npu1-25:/tmp/oracle-ascend910c-20261215-213822-0g_n2h31` | [`oracle-ascend910c/evidence/native/summary.json`](../cases/oracle-ascend910c/evidence/native/summary.json) |
| F02 · B 训练基座组件 | `npu1-25:/tmp/oracle-ascend910c-20261215-214239-pg8n47yf` | [`oracle-ascend910c/evidence/components/summary.json`](../cases/oracle-ascend910c/evidence/components/summary.json) |
| F03 · 运行时监控停滞诊断 | `npu1-25:/tmp/runtime-diagnosis-ascend910c-20261215-220539-z1l_qqui` | [`runtime-diagnosis-ascend910c/evidence/summary.json`](../cases/runtime-diagnosis-ascend910c/evidence/summary.json) |

## 4. 依赖的团队基础镜像归档指针

- **华为昇腾官方推理镜像**（`ascend-infer-vllm/v1`）：公开 registry 按 digest 拉取，详见 [`dev/images/ascend-infer-vllm/v1/image.baseline.yaml`](../../images/ascend-infer-vllm/v1/image.baseline.yaml)。
- **团队训练基座镜像**（`ascend-train-comm/v3`）：离线包 `train-comm-v3-round4-npu11-e13a15d0d02b.tar.gz`（10.5 GiB，SHA-256 `c1890db494de27de9671c06fe0129f012bbdcac43cfce4c53dd065f739703c22`），权威归档说明见 [`dev/images/ascend-train-comm/v3/ARCHIVE.md`](../../images/ascend-train-comm/v3/ARCHIVE.md)。

## 5. 校验与离线解包命令

取得压缩包及对应 `.sha256` 文件后，在任意无 NPU 的 Linux 环境执行：

```bash
sha256sum -c ascend910c-profile-r1.tar.gz.sha256
sha256sum -c ascend910c-oracle-diag-r2.tar.gz.sha256
tar -xzf ascend910c-profile-r1.tar.gz
tar -xzf ascend910c-oracle-diag-r2.tar.gz
(cd ascend910c-profile-r1 && sha256sum -c SHA256SUMS)
(cd ascend910c-oracle-diag-r2 && sha256sum -c SHA256SUMS)
```
