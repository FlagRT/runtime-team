#!/usr/bin/env bash
# 需 910C 主机、MindCluster ToolBox >= 26.1.0、宿主机 CANN（含 hccl_test）、mpich-3.2.1、npu-smi、Docker、Git、tar、Python 3.9+ 和 PyYAML。
# 遵循团队基座发版说明“宿主诊断留宿”原则，在宿主机非特权直接针对 2 枚通过单 die 门禁的空闲 die 执行官方 evidence_runner.py。
# 详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
