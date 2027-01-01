#!/usr/bin/env bash
# 需 910C 主机（宿主机具备 libdcmi.so 访问权限）、Docker Compose v2、npu-smi、Git、tar、Python 3.9+ 和 PyYAML。
# 预放团队现行推理基座镜像（ascend-infer-vllm/v2）、FlagPerf@039ed9a6、本地 Qwen3-Embedding-0.6B 模型与 1 枚空闲 die。
# 宿主机以固定 FlagPerf 源码运行 DCMI 全指标 watch，与锁定推理容器内同 UID 真实推理负载跨容器关联，并附容器内 DSMI 降级对照。
# 详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
