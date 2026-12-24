#!/bin/bash
# =============================================================================
# MLU590 · 2026-12-16 第 36 轮：B/C 五能力键补测落地 + 共享层/契约全量复跑（单入口）
#
# 背景：冻结文档 §六 第 1 件（「MLU590 内存句柄能力 = 确认不具备 还是 未验证」）须真机复测。
#       2026-12-16 MLU590 网络恢复 ⇒ 本轮做三件事并把证据一次取齐：
#         ① 能力矩阵探针 `probe_capability_matrix_cambricon.py`（厂商扫描 + 统一 API 面）
#         ② 决定并落地声明：`memory_alloc` / `memory_alloc_stat` / `record_stream` 已声明
#            （底座见 `runtime/backends/cambricon/backend.py`）；
#            `context_lifecycle` / `context_query` = **确认不具备**（三类扫描无可查）
#         ③ 同轮回归：B/C 契约探针 + 离线自检 + 对称性 + smoke + conformance 13+6 +
#            契约不变式 + 流语义（含 S8 record_stream）+ 图捕获 + 配额 + 职责审计
#
# ⚠️ 与 11-03 脚本的区别：不在旧 `dc_rerun_20261027` 目录上改（保留 11-03 归档的复现路径），
#    本轮代码副本在 `/srv/hliu553/dc_cap_20261216/dev/device-context/prototype`
#    （容器内 `/work/dc_cap_20261216/dev/device-context/prototype`）。
# ⚠️ 选卡：2026-12-16 17:45 实测 卡 0/1/2/3/4/5 有他人作业，**卡 6 / 7 空闲（0 MiB / 0%）**
#    ⇒ 默认 `DEV=6`（经 `MLU_VISIBLE_DEVICES=6` 映射为容器内设备 0）。
#    每次跑前仍须 `cnmon` 当次复核（见手册 §12）。
#
# 用法（宿主 Mlu-1 上跑，脚本自己 docker exec）：
#   bash run_mlu590_capability_fix_20261216.sh
#   RUNID=myrun DEV=7 bash run_mlu590_capability_fix_20261216.sh
# =============================================================================
set -u
C=dc-mlu590-hliu553
PY=/flagos/bin/python3
DEV=${DEV:-6}
RUNID=${RUNID:-$(date +%Y%m%d_%H%M%S)}
WB=/srv/hliu553/cap_recheck_20261216_out              # 宿主证据根
CB=/work/cap_recheck_20261216_out                     # 容器证据根
CP=/work/dc_cap_20261216                              # 代码副本根（容器视角）
P=$CP/dev/device-context/prototype                    # 代码副本（容器视角）
HO=$WB/run_$RUNID                                     # 宿主本次证据
O=$CB/run_$RUNID                                      # 容器本次证据
mkdir -p "$HO"
SUMMARY="$HO/summary.tsv"
printf "step\trc\tverdict\n" > "$SUMMARY"
echo "run-id: $RUNID"
echo "证据（宿主）: $HO"
echo "选卡 MLU_VISIBLE_DEVICES=$DEV"

want() { [ -z "${ONLY:-}" ] && return 0; case ",$ONLY," in *",$1,"*) return 0;; esac; return 1; }

step() {  # step <段名> <日志名> <容器内命令>
  local name=$1 log=$2 cmd=$3 rc v
  want "$name" || return 0
  echo "===== [$name] $(date '+%H:%M:%S') ====="
  docker exec -e MLU_VISIBLE_DEVICES=$DEV -e DC_BACKEND=cambricon -e DC_ROOT="$P" \
     -e DC_OUT_DIR="$O" -e PYTHONDONTWRITEBYTECODE=1 "$C" \
     bash -lc "cd $P && $cmd" > "$HO/$log.log" 2>&1
  rc=$?
  v=$(grep -aoE "MLU_CAPABILITY_MATRIX_(PASS|FAIL)[^:]*|CONFORMANCE_(PASS|FAIL)|CONTRACT_INVARIANTS_(PASS|FAIL)|GRAPH_CAPTURE_(PASS|FAIL)[^:]*|STREAM_QUOTA_(PASS|FAIL)[^:]*|STREAM_SEMANTICS_(PASS|FAIL|PARTIAL)[^:]*|DUTY_RESPONSE_(PASS|FAIL)|SMOKE_[A-Z_]*PASS|[0-9]+ 通过 / [0-9]+ 失败[^|]*|\"PASS\": (true|false)" "$HO/$log.log" 2>/dev/null | tail -1)
  printf "%s\t%s\t%s\n" "$name" "$rc" "${v:-(no-verdict)}" >> "$SUMMARY"
  echo "  rc=$rc  verdict=${v:-(no-verdict)}"
  grep -aE "PASS|FAIL" "$HO/$log.log" 2>/dev/null | tail -2 | sed 's/^/    /'
  echo
}

echo "############################################################"
echo "# MLU590 能力键补测 + 回归（2026-12-16）  $(date '+%F %T')"
echo "# 容器=$C ｜ 解释器=$PY ｜ MLU_VISIBLE_DEVICES=$DEV ｜ RUNID=$RUNID"
echo "# 证据（宿主）=$HO ｜ 证据（容器）=$O"
echo "############################################################"
docker ps --format '{{.Names}}|{{.Status}}' | grep "$C" || true
docker exec "$C" bash -lc "$PY -c \"import torch, torch_mlu; print('torch', torch.__version__, 'torch_mlu', torch_mlu.__version__)\""

if want c01; then
  echo "===== [c01] 能力矩阵探针（五键取数） ====="
  docker exec -e MLU_VISIBLE_DEVICES=$DEV -e DC_BACKEND=cambricon -e DC_ROOT="$P" \
    -e DC_OUT_DIR="$O" -e PYTHONDONTWRITEBYTECODE=1 "$C" \
    bash -lc "cd $P && $PY -u probes/probe_capability_matrix_cambricon.py" \
    > "$HO/c01_capability_matrix.log" 2>&1
  rc=$?
  v=$(grep -aoE "MLU_CAPABILITY_MATRIX_(PASS|FAIL)[^:]*" "$HO/c01_capability_matrix.log" | tail -1)
  printf "c01\t%s\t%s\n" "$rc" "${v:-(no-verdict)}" >> "$SUMMARY"
  echo "  rc=$rc  verdict=${v:-(no-verdict)}"
  echo
fi

step c02 bc_contract   "$PY -u probes/probe_bc_contract.py --backend cambricon --out $O/c02_bc_contract.json"
step s01 offline       "$PY scripts/backend_offline_check.py --backend cambricon"
step s02 symmetry      "$PY scripts/backend_offline_check.py --all"
step s03 smoke         "$PY -u runtime/smoke_runtime.py --backend cambricon"
step s04 conf13        "$PY -u runtime/conformance/runner.py --backend cambricon --out $O/s04_conf13.json"
step s05 confinfer6    "$PY -u runtime/conformance/runner.py --backend cambricon --cases infer_cases --out $O/s05_confinfer6.json"
step s06 invariants    "$PY -u runtime/conformance/runner.py --backend cambricon --cases contract_invariants --out $O/s06_invariants.json"
step s07 stream_sem    "$PY -u probes/probe_stream_semantics_full.py"
step s11 graphcap      "$PY -u probes/probe_graph_capture_stream_v2.py"
step s12 quota         "$PY -u probes/probe_stream_quota.py"
step s13 duty          "$PY scripts/duty_response_audit.py --backend cambricon --out $O/s13_duty.json"

echo "=========== 汇总（$SUMMARY）==========="
column -t -s $'\t' "$SUMMARY" 2>/dev/null || cat "$SUMMARY"
echo
n_fail=$(awk -F'\t' 'NR>1 && ($2!=0 || $3 ~ /FAIL/)' "$SUMMARY" | wc -l)
n_all=$(( $(wc -l < "$SUMMARY") - 1 ))
if [ "$n_fail" -eq 0 ]; then echo "overall: PASS（$n_all 段 rc=0 且 verdict 无 FAIL）"; exit 0
else echo "overall: FAIL（$n_fail/$n_all 段 rc≠0 或 verdict 含 FAIL）"; awk -F'\t' 'NR>1 && ($2!=0 || $3 ~ /FAIL/)' "$SUMMARY" | sed 's/^/  /'; exit 1; fi
