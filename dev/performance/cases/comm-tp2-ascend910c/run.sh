#!/usr/bin/env bash
# 需 910C 主机、Docker Compose v2、npu-smi、Git、tar、Python 3.9+ 和 PyYAML。
# 预放团队现行训练基座镜像（ascend-train-comm/v4）、FlagCX@62fe6153、FlagPerf@039ed9a6、
# 本地 Qwen3-Embedding-0.6B 模型、2 枚空闲 die 及纯 Python 运行器依赖 accelerate==1.10.1（--no-deps，仅装于临时容器）。
# 详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
