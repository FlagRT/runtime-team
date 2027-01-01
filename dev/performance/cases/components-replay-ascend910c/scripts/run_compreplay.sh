#!/usr/bin/env bash
set -euo pipefail
cd /tmp/compreplay
echo T03 >stage
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4 GEMS_VENDOR=ascend ASCEND_RT_VISIBLE_DEVICES=0
python3 -m pip install --no-index --no-deps --no-build-isolation ./inference
python3 -m pip list --format=json > packages.json
python3 check_env.py "$1"

echo T04 >stage
python3 -m flagprof run compare_perf.yaml --check >check-perf.log
python3 -m flagprof run compare_perf.yaml --dry-run --json >dry-run-perf.json
python3 -m flagprof run compare_perf.yaml --out /tmp/compreplay/job-perf --json --progress plain >workflow-perf.json

python3 -m flagprof run compare_accuracy.yaml --check >check-accuracy.log
python3 -m flagprof run compare_accuracy.yaml --dry-run --json >dry-run-accuracy.json
python3 -m flagprof run compare_accuracy.yaml --out /tmp/compreplay/job-accuracy --json --progress plain >workflow-accuracy.json

python3 verify.py "$1"
