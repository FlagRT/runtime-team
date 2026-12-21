# 团队训练与通信基座（双卡 TP2 环境）

- 环境目录：`dev/images/ascend-train-comm/v4/env/v0`（[docker-compose.yml](../../../../images/ascend-train-comm/v4/env/v0/docker-compose.yml)、[env.baseline.yaml](../../../../images/ascend-train-comm/v4/env/v0/env.baseline.yaml)）
- 镜像基线：[image.baseline.yaml](../../../../images/ascend-train-comm/v4/image.baseline.yaml)（镜像 ID `sha256:9d3b597d60b6...`，离线归档见 [ARCHIVE.md](../../../../images/ascend-train-comm/v4/ARCHIVE.md)）
- 固化组件：`flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`、`cann-shmem 1.6.0`、`FlagTree 3.5.1`、`FlagGems`、`HCCL`
- 挂载覆盖：`FlagCX@62fe6153`（`pip-editable`，`USE_ASCEND=1`）
- 样例叠加：通过临时 `compose.case.yml` 仅追加只读模型目录 `/workspace/models:ro` 与本次唯一容器名/标签，不改写锁定环境目录任何文件。
