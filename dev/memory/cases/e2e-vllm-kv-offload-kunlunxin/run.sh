#!/usr/bin/env bash
# P800 宿主入口。依赖 Docker Compose、xpu-smi、Python 3 与 PyYAML、锁定镜像、洁净的
# FlagMemory 源树、已有 Qwen2.5-1.5B 模型目录，以及显存、利用率、计算进程均为零的卡。
# XPU_CARD 指定唯一 xpu-smi 索引。未指定时优先索引 5。入口按 PCI 地址匹配宿主设备节点。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/scripts/host.py"
