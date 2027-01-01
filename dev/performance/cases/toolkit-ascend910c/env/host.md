# 宿主机厂商诊断与 ToolBox 环境（遵循宿主诊断留宿原则）

- 依据：[昇腾训练基座发版说明（2026-12-18）](../../../../../docs/基座发版说明-20261218-昇腾训练.md) 明确规定团队锁定容器使用 `runtime: runc`、不挂载宿主机诊断二进制（`npu-smi` / `ascend-dmi`），诊断命令及其宿主配套文件留在宿主侧。
- 执行路径：宿主机非 root 账号直接运行固定提交 `FlagPerf@039ed9a6` 的 `base/toolkits/_common/ascend/A3/evidence_runner.py`，不拉起 `--privileged` 容器、不修改 `dev/images/ascend-train-comm/v4/env/v0` 或 `dev/images/ascend-infer-vllm/v2/env/v0` 任何文件。
- 宿主机依赖：MindCluster ToolBox `>= 26.1.0`（`FLAGPERF_TOOLBOX_DIR`，默认 `$HOME/Ascend/toolbox` 优先、次选 `/usr/local/Ascend/toolbox`）、宿主机 CANN（`/usr/local/Ascend/ascend-toolkit/latest/tools/hccl_test/bin/all_reduce_test`）、`mpich-3.2.1`（`/usr/local/mpich-3.2.1`）及 `npu-smi`（`26.1.1`）。
- 门禁探针镜像：引用团队锁定镜像 `ascend-train-comm/v4`（`sha256:9d3b597d60b6...`）执行 2026-12-19 修订的 910C 单 die 开卡探针，确保所选 2 枚 die 未被外部活跃进程占用且可正常打开枚举。
