#!/usr/bin/env bash
set -euo pipefail
cd /tmp/oracle
echo T03 >stage
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4
python3 -m pip install --no-index --no-deps --no-build-isolation ./inference
python3 -m pip list --format=json > packages.json
if [[ $1 == components ]]; then
    export GEMS_VENDOR=ascend
fi
python3 check_env.py "$1" "$2"
echo T04 >stage
python3 -m flagprof run "$1.yaml" --check >check.log
python3 -m flagprof run "$1.yaml" --dry-run --json >dry-run.json
python3 -m flagprof run "$1.yaml" --out /tmp/oracle/job --json --progress plain >workflow.json
python3 verify.py "$1"
