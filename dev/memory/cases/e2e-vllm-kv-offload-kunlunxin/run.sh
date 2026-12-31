#!/usr/bin/env bash
# P800 宿主入口。依赖 Docker Compose、xpu-smi、Python 3 与 PyYAML、锁定镜像、洁净的
# FlagMemory 源树、已有 Qwen2.5-1.5B 模型目录，以及显存、利用率、计算进程均为零的卡。
# XPU_CARD 指定唯一 xpu-smi 索引。未指定时优先索引 5。入口按 PCI 地址匹配宿主设备节点。
# 固化物口径（形态沿用寒武纪 MLU590/probes/run_acceptance_cambricon.sh 的 R=baked）：
#   R=baked CASE_EVIDENCE_DIR=<另存落点> XPU_CARD=<n> bash run.sh
# 此时改用 v2/env/v0 与镜像内固化包，不挂 FlagMemory 源树，PYTHONPATH 置空、
# PYTHONSAFEPATH=1，并在容器内实读目标解释器的 purelib 断言加载位置。不带 R 时行为不变。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/scripts/host.py"
