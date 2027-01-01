# 昇腾推理固化镜像环境（F05 遥测负载宿主）

- 环境目录：`dev/images/ascend-infer-vllm/v2/env/v0`（[docker-compose.yml](../../../../images/ascend-infer-vllm/v2/env/v0/docker-compose.yml)、[env.baseline.yaml](../../../../images/ascend-infer-vllm/v2/env/v0/env.baseline.yaml)）
- 镜像基线：[image.baseline.yaml](../../../../images/ascend-infer-vllm/v2/image.baseline.yaml)（镜像 ID `sha256:69db39d9e82f...`，离线归档见 [ARCHIVE.md](../../../../images/ascend-infer-vllm/v2/ARCHIVE.md)）
- 固化组件：`flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`（零仓挂载）
- 样例叠加：通过临时 `compose.case.yml` 仅追加共享工作目录 `/workspace/shared` 与本次唯一容器名/标签，用于与宿主机 DCMI `watch` 跨容器关联，不修改锁定环境目录任何文件。
