# 910C 第一批 · 单卡推理 Profiling

批次 `ascend910c-profile-r1`，2026-12-15。只验一个功能格 F01 × 昇腾 910C。接收人可用固定模型从采集走到离线热点报告，复核设备时长、调用与层的关联情况。原生推理为主验收，训练基座内的同负载推理为组件补充验证。

| 接收问题 | 入口 |
|---|---|
| 具体交付了什么 | [矩阵](../MATRIX.md) · [判据、结果和逐层证据](../../cases/profile-ascend910c/REPORT.md) |
| 拿哪版代码 | [版本锁](versions.json) · [生产源码](https://github.com/FlagRT/FlagPerf/tree/2a4d0197936f34aeccb453359d2bc33a678c6943/inference) · [接口和操作指南](https://github.com/FlagRT/FlagPerf/blob/2a4d0197936f34aeccb453359d2bc33a678c6943/inference/docs/usage.md) |
| 如何复现 | [环境准备](../../cases/profile-ascend910c/env/README.md) · [单入口](../../cases/profile-ascend910c/run.sh) · [机器判定](../../cases/profile-ascend910c/scripts/verify.py) |
| 两组结果能说明什么 | [组件观察](COMPARISON.md) · [已知限制和解除条件](LIMITATIONS.md) |
| 材料如何移交 | [流程与合入检查](../README.md) · [离线归档清单](../ARCHIVE.md) · [机器摘要](../../cases/profile-ascend910c/evidence/summary.json) |

## 取得与调用

生产仓为 [FlagRT/FlagPerf](https://github.com/FlagRT/FlagPerf)，版本标记为 dev-1.0@2a4d0197，推理包 0.3.0。协调仓以 [91e74344](https://github.com/FlagRT/runtime-team/tree/91e74344dcab173dac06af1975c264a9c5ba7171) 为公共起点，首批材料在个人分支 `dev-zkm` 上落档提交 `e33f5536`（本地审阅中，尚未合入协调仓 `dev-1.0`）。

在已取得样例的协调仓副本根目录操作。若已有包含固定对象的 FlagPerf 克隆，跳过克隆命令。按环境说明准备基线仓及本地模型。

```bash
git clone --no-checkout --branch dev-1.0 git@github.com:FlagRT/FlagPerf.git FlagPerf
git -C FlagPerf cat-file -e 2a4d0197936f34aeccb453359d2bc33a678c6943^{commit}
bash dev/performance/cases/profile-ascend910c/run.sh
```

入口按提交导出 inference 和许可证，安装后执行 `python3 -m flagprof run <配置> --check`，再带 `--out` 生成新任务目录。输入为 YAML 与本地模型，输出由 summary.json 索引，含 Store、采集回执、校验报告、runner 输出和离线 HTML。可用 `flagprof inspect <Store> --verify --json` 复核。完整日志留在执行节点 `npu1-25:/tmp/`（原生组 `profile-ascend910c-20261215-163450-91kh8e6q`、组件组 `profile-ascend910c-20261215-163752-gczu4oof`）；离线交付包 `ascend910c-profile-r1.tar.gz`（22,733,410 B / 21.68 MiB，SHA-256 `8a061b546feb07f4ecb077d996e8e5def6aa4f75e8cb3c188eae0f98fa16202f`）不入仓，详细清单与获取方式见[离线归档清单](../ARCHIVE.md)（本机绝对路径记于同目录不追踪的 `BACKUP.local`）。

## fork 增量

[相对上游同步快照的完整差异](https://github.com/FlagRT/FlagPerf/compare/66eb17e4f4f1282c03f2f2ec17f61dba41cb3cee...2a4d0197936f34aeccb453359d2bc33a678c6943)及[仓库变更说明](https://github.com/FlagRT/FlagPerf/blob/2a4d0197936f34aeccb453359d2bc33a678c6943/docs/CHANGELOG.md)保留产品历史。相对 11 月看板，#17 合入配置化工作流和昇腾遥测，#18 补充 P800、PPU 遥测，#19 合入壁仞适配。本批只新增协调仓的验收材料。壁仞交付另定提交。
