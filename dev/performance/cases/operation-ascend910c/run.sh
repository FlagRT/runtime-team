#!/usr/bin/env bash
# 需 910C 主机、Docker Compose v2、npu-smi、Git、tar、Python 3.9+ 和 PyYAML。
# 预放团队现行训练/通信基座镜像（ascend-train-comm/v4）、FlagCX@62fe6153、FlagPerf@840971be 及 2 枚空闲 die。
# 默认运行 8 代表算子 × both + timeline profiling + 封存 report/离线 diagnose/reference-check + blocked 负例诊断（约 10~11 分钟）；
# 传入 --full-matrix 可额外执行全量 52 算子 × 适用 dtype × both × smoke（308 适用项，约 60 分钟）矩阵。
# 详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
