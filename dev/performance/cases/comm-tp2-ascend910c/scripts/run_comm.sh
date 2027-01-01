#!/usr/bin/env bash
set -euo pipefail
cd /tmp/comm
echo T03 >stage
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4
python3 -m pip install --no-index --no-deps --no-build-isolation ./accelerate-1.10.1-py3-none-any.whl ./inference
python3 -m pip list --format=json > packages.json
python3 check_env.py "$1" "$2"
echo T04 >stage
python3 -m flagprof run comm_tp2.yaml --check >check.log
python3 -m flagprof run comm_tp2.yaml --dry-run --json >dry-run.json
python3 -m flagprof run comm_tp2.yaml --out /tmp/comm/job --json --progress plain >workflow.json
python3 verify.py "$1" "$2"
