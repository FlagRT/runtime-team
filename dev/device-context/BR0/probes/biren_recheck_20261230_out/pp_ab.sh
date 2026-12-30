#!/bin/bash
# 收尾 A/B：验证 PYTHONPATH 覆盖 vs 追加（保留 SDK 注入）对 C5 / stream8 的影响
# 不改判据、不改两仓、不动容器；每轮显式 env 前缀，A/B 交替
set +e
source /usr/local/birensupa/br_container_tools/brsw_set_env.sh --not-set-env-if-already-set >/dev/null 2>&1
BASE_PP="$PYTHONPATH"
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
P=/tmp/dc_proto_20261230/prototype
O=/tmp/dc_proto_20261230/out_closeout_20261230
mkdir -p "$O"
cd "$P" || exit 2
echo "=== PYTHONPATH A/B START=$(date '+%F %T %Z') ==="
echo "BASE_PP=$BASE_PP"
echo "OVERLAY_PP=$P"
echo "APPEND_PP=$P:$BASE_PP"
echo "=== 环境探针：br_generator 在两种模式下是否可导入 ==="
env PYTHONPATH="$P" python3 -u -c 'import br_generator; print("OVERLAY br_generator=", br_generator)' 2>&1 | tail -3
env PYTHONPATH="$P:$BASE_PP" python3 -u -c 'import br_generator; print("APPEND br_generator=", br_generator, br_generator.__path__)' 2>&1 | tail -3

run_item () {
  name="$1"; lim="$2"; pp="$3"; mode="$4"; shift 4
  S=$(date +%s)
  echo "--- [$name] START=$(date '+%F %T %Z') LIM=${lim}s PYTHONPATH_MODE=$mode CMD=$*"
  timeout -k 5 "$lim" env PYTHONPATH="$pp" "$@" > "$O/$name.log" 2>&1
  rc=$?
  echo "--- [$name] RC=$rc ELAPSED=$(( $(date +%s) - S ))s"
  tail -8 "$O/$name.log"
}

# C5 四轮交替：覆盖 / 追加 / 覆盖 / 追加
run_item c5_overlay1 180 "$P" OVERLAY python3 -u scripts/duty_response_audit.py --backend biren --only C5 --out "$O/c5_overlay1.json"
run_item c5_append1 180 "$P:$BASE_PP" APPEND python3 -u scripts/duty_response_audit.py --backend biren --only C5 --out "$O/c5_append1.json"
run_item c5_overlay2 180 "$P" OVERLAY python3 -u scripts/duty_response_audit.py --backend biren --only C5 --out "$O/c5_overlay2.json"
run_item c5_append2 180 "$P:$BASE_PP" APPEND python3 -u scripts/duty_response_audit.py --backend biren --only C5 --out "$O/c5_append2.json"

# stream8 两轮交替（同一判据、同一 rounds=5）
run_item stream8_overlay 600 "$P" OVERLAY env DC_BACKEND=biren DC_TAG=_biren DC_OUT_DIR="$O" python3 -u probes/probe_stream_semantics_full.py --rounds 5
run_item stream8_append 600 "$P:$BASE_PP" APPEND env DC_BACKEND=biren DC_TAG=_biren DC_OUT_DIR="$O" python3 -u probes/probe_stream_semantics_full.py --rounds 5

echo "=== 四轮 C5 JSON verdict ==="
for f in "$O"/c5_*.json; do echo "--- $f"; python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(json.dumps(d,ensure_ascii=False)[:1200])" "$f"; done
echo "=== stream8 两轮判据行 ==="
for f in "$O"/stream8_*.log; do echo "--- $f"; grep -aE "^\[S[0-9]+\]|^STREAM_SEMANTICS|ErrorCode:|PARTIAL|PASS=|FAIL=" "$f" | tail -16; done
echo "=== 残留清理（手册坑 4） ==="
for p in $(ps -eo pid,cmd | grep -E "duty_response_audit|probe_stream_semantics_full" | grep -v grep | awk '{print $1}'); do kill -9 "$p" 2>/dev/null; done
echo "=== PYTHONPATH A/B END=$(date '+%F %T %Z') ==="
echo "=== DONE ==="
