#!/bin/bash
# 收尾批容器内执行体：判定线稳定性 + 补不变式 + C5/多流干净卡 A/B
# 环境注入用「追加」而非覆盖（brsw_set_env.sh 注入 SDK PYTHONPATH 必须保留）
# 不改判据、不改两仓；TAG=current|clean 区分容器坐标
set +e
source /usr/local/birensupa/br_container_tools/brsw_set_env.sh --not-set-env-if-already-set >/dev/null 2>&1
BASE_PP="$PYTHONPATH"
PP="/tmp/dc_proto_20261230/prototype:$BASE_PP"
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
P=/tmp/dc_proto_20261230/prototype
O=/tmp/dc_proto_20261230/out_closeout_20261230
TAG="${TAG:-unknown}"
mkdir -p "$O"
cd "$P" || exit 2
echo "=== closeout_in START=$(date '+%F %T %Z') TAG=$TAG ==="
echo "PYTHONPATH=$PP"
echo "--- 环境探针 ---"
env PYTHONPATH="$PP" python3 -u -c 'import sys, torch, torch_br, br_generator; print("PY", sys.version.split()[0]); print("SUPA_COUNT", torch.supa.device_count()); print("TORCH_BR", torch_br.__version__); print("BR_GENERATOR", getattr(br_generator, "__path__", "?"))' 2>&1 | tail -6

run_item () {
  name="$1"; lim="$2"; shift 2
  S=$(date +%s)
  echo "--- [$name] START=$(date '+%F %T %Z') LIM=${lim}s CMD=$*"
  timeout -k 5 "$lim" env PYTHONPATH="$PP" "$@" > "$O/$name.log" 2>&1
  rc=$?
  echo "--- [$name] RC=$rc ELAPSED=$(( $(date +%s) - S ))s"
  tail -5 "$O/$name.log"
}
run_item "${TAG}_conf6" 240 python3 -u runtime/conformance/runner.py --backend biren --cases infer_cases --out "$O/${TAG}_conf6.json"
run_item "${TAG}_coninvariants" 300 python3 -u runtime/conformance/runner.py --backend biren --cases contract_invariants --out "$O/${TAG}_coninvariants.json"
run_item "${TAG}_duty_audit" 700 python3 -u scripts/duty_response_audit.py --backend biren --out "$O/${TAG}_duty_audit.json"
run_item "${TAG}_c5_only" 200 python3 -u scripts/duty_response_audit.py --backend biren --only C5 --out "$O/${TAG}_c5_only.json"
run_item "${TAG}_stream_semantics" 700 env DC_BACKEND=biren DC_TAG=_biren DC_OUT_DIR="$O" python3 -u probes/probe_stream_semantics_full.py --rounds 5
cp "$O/stream_semantics_full_result_biren.json" "$O/${TAG}_stream_semantics.json" 2>/dev/null

echo "=== 判据行汇总 ==="
for f in "$O/${TAG}"_*.log; do echo "--- $(basename "$f")"; grep -aE "CONFORMANCE_PASS|CONFORMANCE_FAIL|CONTRACT_INVARIANTS|DUTY_RESPONSE|^\[FAIL\]|^\[OK\] C5|STREAM_SEMANTICS_|ErrorCode:" "$f" | tail -8; done
echo "=== 残留清理（手册坑 4） ==="
for p in $(ps -eo pid,cmd | grep -E "runner.py|duty_response_audit|probe_stream_semantics_full" | grep -v grep | awk '{print $1}'); do kill -9 "$p" 2>/dev/null; done
echo "=== closeout_in END=$(date '+%F %T %Z') ==="
echo "=== DONE ==="
