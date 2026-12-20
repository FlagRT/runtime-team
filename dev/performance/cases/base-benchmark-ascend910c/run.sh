#!/usr/bin/env bash
# 需 910C 主机、Docker Compose v2、npu-smi、Git、tar、Python 3.9+ 和 PyYAML。
# 预放团队现行训练/通信基座镜像（ascend-train-comm/v4）、FlagCX@62fe6153、FlagPerf@840971be 及 2 枚空闲 die。
# 详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
