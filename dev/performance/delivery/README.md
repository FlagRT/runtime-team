# FlagPerf 阶段交付

## 昆仑芯 P800

累计纳入 9/9 格，达标 8 格，部分达标 1 格（O1 失败项源于团队 FlagGems 算子栈，非 FlagPerf 缺陷），未达标或受阻 0 格，累计通过 261/262 项检查。[阶段交付清单](kunlunxin-p800-stage-20261230/README.md) · [对照口径](kunlunxin-p800-stage-20261230/COMPARISON.md) · [适用范围与限制](kunlunxin-p800-stage-20261230/LIMITATIONS.md) · [离线归档](ARCHIVE.md)

从[功能与芯片矩阵](MATRIX.md)定位本期结论，再进入[第一批清单（F01）](ascend910c-profile-r1/README.md)、[第二批清单（F02/F03）](ascend910c-oracle-diag-r2/README.md)、[第三批清单（F04/F05/F06）](ascend910c-comm-telemetry-replay-r3/README.md)、[第四批清单（B1/B2/O1）](ascend910c-base-toolkit-op-r4/README.md)、[离线归档清单](ARCHIVE.md)或[样例索引](../cases/README.md)复验。这里记录监控诊断组件的功能级实测，供总组汇总。项目级多厂商、模型数量、精度和效率目标另行验收。

## 增加一批时怎么做

1. 在新的批次目录冻结产品提交、协调仓起点、镜像和环境修订、输入身份。芯片间可以选用不同提交。保留上一批证据和判据。
2. 对照[交付方案第三节](../../../docs/运行时层交付与验收方案-20261207.md)确定纳入格，给出方法、级别和解除限制的条件。复用[样例规范 §0](../../images/CASE-TEMPLATE.md)的单入口、环境引用、脚本、现状报告与摘要。版本变化后重新核验。
3. 逐组核对退出码、机器摘要、报告和可搬运证据。受阻、未执行是准备状态。执行后在矩阵填达标、部分达标或未达标，给出对应证据。未纳入项不计入通过数。
4. 联动方向 README、STATUS 和矩阵，检查命名、环境一致性、接口确认、自测和材料权限。自建仓（runtime-team）按根 README 标准五步 merge 流程（`bash dev/sync_to_dev.sh`）合入 `dev-1.0`（阶段验收合入 `main` 时走正式 PR），合入后补正式材料提交及接收记录。生产仓（fork 仓 `FlagPerf`）按同仓 PR 合入 `dev-1.0` 并打版本 Tag/Release，完整日志、模型和原始 trace 留在仓外。
