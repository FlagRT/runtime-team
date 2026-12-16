#!/usr/bin/env bash
# 需 910C 主机、Docker Compose v2、npu-smi、Git、Python 3.9+ 和 PyYAML。
# 预放华为昇腾官方推理镜像、基线仓和 FlagPerf。不依赖模型权重，需 1 枚空闲 die。
# 安装仅发生于临时容器。详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
