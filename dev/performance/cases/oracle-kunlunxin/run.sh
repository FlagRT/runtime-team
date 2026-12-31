#!/usr/bin/env bash
# P800 · Python 3.11+ / PyYAML 6 / Docker Compose v2 / xpu-smi / Git.
# 先按 env/README.md 准备团队环境、冻结源码、离线包、模型和设备使用窗口。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B ../_kunlunxin/host.py "$PWD" "$@"
