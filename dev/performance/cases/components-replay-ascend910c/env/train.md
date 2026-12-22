# 团队训练与通信基座（F06 组件对照与算子重放环境）

- 环境目录：`dev/images/ascend-train-comm/v4/env/v0`（[docker-compose.yml](../../../../images/ascend-train-comm/v4/env/v0/docker-compose.yml)、[env.baseline.yaml](../../../../images/ascend-train-comm/v4/env/v0/env.baseline.yaml)）
- 镜像基线：[image.baseline.yaml](../../../../images/ascend-train-comm/v4/image.baseline.yaml)（镜像 ID `sha256:9d3b597d60b6...`）
- 固化组件：`FlagTree 3.5.1`（`15ec1a6c`）、`FlagGems`（`f7ae8e6b`）、`flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`、`cann-shmem 1.6.0`
- 挂载覆盖：`FlagCX@62fe6153`（`pip-editable`）
- 样例叠加：通过临时 `compose.case.yml` 仅追加只读模型目录 `/workspace/models:ro` 与本次唯一容器名/标签。
