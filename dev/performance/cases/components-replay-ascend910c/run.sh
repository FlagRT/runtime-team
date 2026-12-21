#!/usr/bin/env bash
# 需 910C 主机、Docker Compose v2、npu-smi、Git、tar、Python 3.9+ 和 PyYAML。
# 预放团队现行训练基座镜像（ascend-train-comm/v4）、FlagCX@62fe6153、FlagPerf@039ed9a6、
# 本地 Qwen3-Embedding-0.6B 模型与 2 枚空闲 die（v4/env/v0 双 die 契约，单卡推理绑定 die A）。
# 详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
