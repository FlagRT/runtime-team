#!/usr/bin/env bash
# Foreground supervisor. Keep signal delivery and the image's CANN environment.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
exec .venv/bin/python -u scripts/runtime/ascend/supervisor.py
