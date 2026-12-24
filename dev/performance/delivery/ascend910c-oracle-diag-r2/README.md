# 910C 第二批 · Oracle 精度差分与运行时监控停滞诊断

批次 `ascend910c-oracle-diag-r2`，2026-12-15 首测、2026-12-16 锁定发版。产品代码固定为 `FlagRT/FlagPerf dev-1.0@7ea7b031`（Tag [`v0.3.0`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.0)，推理包 `0.3.0`），新增验收两个功能格：**F02 逐层精度 × 昇腾 910C** 与 **F03 停滞诊断与重放 × 昇腾 910C**。`7ea7b031` 相对 12-15 实测提交 `2a4d0197` 仅合入 PR #20（`779d54ae` 修复 `compare --check` 顶层 `profile` 读取及单测，已通过 463 项离线单测），采集、Oracle、监控与报告执行路径零变更，因此沿用 `2a4d0197` 的 910C 全量实测证据（免全量重跑）。第一批 `ascend910c-profile-r1` 的全部证据与结论保持原样。

| 接收问题 | 入口 |
|---|---|
| 本批交付了什么 | [矩阵](../MATRIX.md) · [F02 Oracle 验收报告](../../cases/oracle-ascend910c/REPORT.md) · [F03 监控停滞验收报告](../../cases/runtime-diagnosis-ascend910c/REPORT.md) |
| 拿哪版代码 | [版本锁](versions.json) · [Tag v0.3.0](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.0) · [生产源码](https://github.com/FlagRT/FlagPerf/tree/7ea7b03126e398c26c5f3a7f4f41f2e879ee0977/inference) · [接口指南](https://github.com/FlagRT/FlagPerf/blob/7ea7b03126e398c26c5f3a7f4f41f2e879ee0977/inference/docs/usage.md) · [监控指南](https://github.com/FlagRT/FlagPerf/blob/7ea7b03126e398c26c5f3a7f4f41f2e879ee0977/inference/docs/monitoring.md) |
| 如何复现 F02 | [Oracle 环境准备](../../cases/oracle-ascend910c/env/README.md) · [单入口](../../cases/oracle-ascend910c/run.sh) · [机器判定](../../cases/oracle-ascend910c/scripts/verify.py) |
| 如何复现 F03 | [监控诊断环境准备](../../cases/runtime-diagnosis-ascend910c/env/README.md) · [单入口](../../cases/runtime-diagnosis-ascend910c/run.sh) · [机器判定](../../cases/runtime-diagnosis-ascend910c/scripts/verify.py) |
| 两组对照与边界怎么读 | [F02 双环境对照解读](COMPARISON.md) · [已知限制和解除条件](LIMITATIONS.md) |
| 材料如何移交 | [流程与合入检查](../README.md) · [离线归档清单](../ARCHIVE.md) · [F02 摘要](../../cases/oracle-ascend910c/evidence/summary.json) · [F03 摘要](../../cases/runtime-diagnosis-ascend910c/evidence/summary.json) |

## 取得与调用

生产仓为 [FlagRT/FlagPerf](https://github.com/FlagRT/FlagPerf)，版本标记为 Tag `v0.3.0`（`dev-1.0@7ea7b031`），推理包 `0.3.0`（910C 全量硬件证据采自父提交 `2a4d0197`，两提交间仅含 PR #20 的 `compare --check` 单行修复与单测）。协调仓以 `dev-1.0@91e74344` 为公共基线、接续第一批提交 `e33f5536`。两套验收样例均使用团队锁定环境 `dev/images/ascend-infer-vllm/v1/env/v2`（F02 B 组另用 `dev/images/ascend-train-comm/v3/env/v2`），经原版 `dev/lib/up.sh --strict` 启动并在临时容器内从固定 Git 对象离线安装 `flagperf-inference==0.3.0`。

```bash
git clone --no-checkout --branch dev-1.0 git@github.com:FlagRT/FlagPerf.git FlagPerf
git -C FlagPerf cat-file -e 7ea7b03126e398c26c5f3a7f4f41f2e879ee0977^{commit}
bash dev/performance/cases/oracle-ascend910c/run.sh
bash dev/performance/cases/runtime-diagnosis-ascend910c/run.sh
```

- **F02（Oracle 精度差分）**：19/19 项通过（A 原生跨精度 9/9 + B 组件同精度 10/10）。包含完整双侧 accuracy Store 采集、`inspect --verify`、四面板 Oracle 报告、未声明差异阻断负例、`delivery publish/verify/restore` 恢复复算与离线 HTML 重绘。
- **F03（运行时监控与停滞诊断）**：9/9 项通过。在华为昇腾官方推理容器内通过 DSMI 驱动接口采集真实 910C 设备遥测，同会话完成正常组（零告警）与暂停组（`hang.no_progress` 打开→解除）验证、退出回执核验、`watch replay` 逐对象一致核对、含监控闭包的 `delivery` 归档恢复与三份离线 HTML 核验。

完整日志留在执行节点 `npu1-25:/tmp/`（F02 原生组 `oracle-ascend910c-20261215-213822-0g_n2h31`、F02 组件组 `oracle-ascend910c-20261215-214239-pg8n47yf`、F03 监控停滞组 `runtime-diagnosis-ascend910c-20261215-220539-z1l_qqui`）。审阅与移交副本已打包为离线交付包 `ascend910c-oracle-diag-r2.tar.gz`（117,167,168 B / 111.74 MiB，SHA-256 `461a6853958558826fad287692f5b610980d9ec0ebdb2d73d0acdffefeeef4fe`，2026-12-16 刷新重打对齐 `v0.3.0` / `7ea7b031`），不入仓，详细包内清单与获取方式见[离线归档清单](../ARCHIVE.md)（本机绝对路径记于同目录不追踪的 `BACKUP.local`）。

## fork 增量

本批锁定产品提交 `7ea7b03126e398c26c5f3a7f4f41f2e879ee0977`（Tag `v0.3.0`），相对上游同步快照见 [66eb17e4...7ea7b031](https://github.com/FlagRT/FlagPerf/compare/66eb17e4f4f1282c03f2f2ec17f61dba41cb3cee...7ea7b03126e398c26c5f3a7f4f41f2e879ee0977) 与 [CHANGELOG](https://github.com/FlagRT/FlagPerf/blob/7ea7b03126e398c26c5f3a7f4f41f2e879ee0977/docs/CHANGELOG.md)。相对第一批 `2a4d0197` 仅合入 [PR #20](https://github.com/FlagRT/FlagPerf/pull/20)（提交 `779d54ae`，修复 `compare --check` 读取顶层 `profile.preset` 并新增单元测试，463 项离线单测全通过）；不新增新功能，采集/Oracle/监控/报告执行路径零改动。
