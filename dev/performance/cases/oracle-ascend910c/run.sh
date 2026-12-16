#!/usr/bin/env bash
# 需 910C 主机、Docker Compose v2、npu-smi、Git、Python 3.9+ 和 PyYAML。
# 预放团队镜像、基线仓、FlagPerf 和 Qwen3-Embedding-0.6B，训练基座（components 组）需两枚空闲 die
# 及华为昇腾官方 CANN PyPI 源（cann-shmem）与 FlagCX 子模块网络。安装仅发生于临时容器。详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
