#!/usr/bin/env bash
# P800 宿主入口。依赖 Docker Compose、xpu-smi、Python 3 与 PyYAML、锁定镜像、洁净的
# FlagMemory 源树、已有 Qwen2.5-1.5B 模型目录，以及无进程和容器映射的空闲卡。
# XPU_CARD 默认优先卡 5，其余卡仅在现场核对空闲后备选。完整日志保存在宿主 /tmp。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/scripts/host.py"
