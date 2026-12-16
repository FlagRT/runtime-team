#!/usr/bin/env bash
set -euo pipefail
cd /tmp/diag
echo T03 >stage
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4
python3 -m pip install --no-index --no-deps --no-build-isolation ./inference
python3 -m pip list --format=json > packages.json
python3 check_env.py "$1"
echo T04 >stage
python3 -B -m flagprof telemetry check --vendor ascend --devices "$1" --json > telemetry-check.json
python3 -B runner.py --device "$1" --out /tmp/diag/run
