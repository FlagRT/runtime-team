#!/usr/bin/env bash
set -euo pipefail
cd /tmp/profile
echo T03 >stage
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4
python3 -m pip install --no-index --no-deps --no-build-isolation ./inference
python3 -m pip list --format=json > packages.json
if [[ $1 == components ]]; then
    export GEMS_VENDOR=ascend
    rc=0
    TORCH_DEVICE_BACKEND_AUTOLOAD=0 FLAGOS_USE_FLAGGEMS=1 python3 check_components.py torch-fl >torch-fl.log 2>&1 || rc=$?
    if [[ $rc != 42 ]]; then cat torch-fl.log; exit 1; fi
fi
python3 check_components.py "$1" "$2"
echo T04 >stage
python3 -m flagprof run "$1.yaml" --check >check.log
python3 -m flagprof run "$1.yaml" --out /tmp/profile/job --json --progress plain >workflow.json
python3 verify.py "$1"
