# P800-A 运行环境

使用算子 v3/env/v0 和单卡。按团队环境启用 GEMM 兼容包，核验固化组件来源和挂载的 FlagGems 版本。[K-5 的数值限制](../../../../images/kunlun-operator-runtime/v3/env/v0/README.md)同样适用。

按[公共前提](../../_kunlunxin/README.md)准备[固定版本](../../_kunlunxin/versions.json)，从协调仓根目录运行。默认执行代表样本，以下复验命令包含代表样本和全量矩阵。

```bash
bash dev/performance/cases/operation-kunlunxin/run.sh --full-matrix
```

使用隔离副本读取原生内置的团队 v3 环境声明（`p800-xpytorch29-v3` 与 `xpytorch_2.9_p800_team_v3`），`environment.json` 记录只读声明核验结果（`patched=false`，零补丁）。团队镜像内组件的版本按 v3 基线核验，GEMM 兼容模式使用锁定的挂载源树。在实际算子运行前，脚本核对逻辑卡 0 对应的 UUID 与选定宿主卡一致。

设置 `--update-evidence` 后，`evidence/summary.json` 记录验收流程的检查数，含完整矩阵时另存 `evidence/full_matrix_summary.json`。后者的 `counts` 为原生任务分布，`verified` 为复核过正确性、路由、设备绑定和内存的通过任务数。
