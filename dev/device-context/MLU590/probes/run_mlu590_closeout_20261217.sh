#!/bin/bash
# =============================================================================
# MLU590 · 2026-12-17 第 37 轮：把 12-16 报告 §6 列的「未做 / 边界」三项收口
#
# 来源（12-16 报告 `docs/MLU590_CAPABILITY_FIX_20261216.md` §6）：
#   ① 训练腿 50 步 + 推理腿 13/13 —— 12-16 只改 `cambricon` 后端内存句柄面、未重跑两腿
#   ② 多卡 S13 流绑定 —— 12-16 只放开一张卡（`MLU_VISIBLE_DEVICES=6`）⇒ S13 判「不适用」
#   ③ 服务化 —— 12-16 未重跑；当时 vLLM 应用容器 `dc-mlu590-vllm-hliu553` 已 Exited(137)
#
# 本轮同时补一条驱动脚本缺陷（`prototype/scripts/run_legparity_dcmodel.sh`）：
#   推理腿两处写死 `$VIS_VAR=0` ⇒ 选卡不是 0 起（如 `DEVS=6,7`）时**静默落到卡 0**、
#   与训练腿不是同一批卡；改为 `DEVS` 首项（`INFER_DEV`，默认 `0,1` ⇒ `0` 逐字不变）。
#
# 代码副本 = 12-16 同一份 `/work/dc_cap_20261216/dev/device-context/prototype`
#   （宿主 `/srv/hliu553/dc_cap_20261216/...`；本轮开跑前用当前仓库树覆盖并记 md5 自证）
# 选卡：2026-12-17 08:43 / 08:50 `cnmon` 实测 —— 卡 2/3 有他人作业（100% util、6220 MiB），
#   **卡 0/1/4/5/6/7 空闲（0 MiB / 0%）** ⇒ 本轮只动 **卡 6,7**（两腿 / 双卡流语义）与 **卡 6**（服务化）；
#   ⚠️ 不碰卡 0/1（别人的作业随时可能落上去；前两轮 10-27 / 11-03 两腿默认跑的就是 0/1）。
#
# 段（`ONLY=...` 可只跑某几段，逗号分隔：k0,s07b,l1,sv1,sv2）：
#   k0    版本自证（8 个文件的 md5，与仓库 HEAD 逐字对照）
#   s07b  流语义双可见卡（`MLU_VISIBLE_DEVICES=6,7`）⇒ S13 多设备流绑定**首次真跑**
#   l1    两腿 DC_MODEL 口径（核心脚本 `run_legparity_dcmodel.sh`，DEVS=6,7、MAX_STEPS=50）
#   sv1   服务标品 `SERVE_STANDARD_PASS (ready=1 smoke=1)`（默认 gmu 0.4 · TP=1 · EAGER=1 · 卡 6）
#   sv2   消费方腿 `SERVE_LEG_PASS 10/10`（预热 + 计时各 5 轮；消费方 `MLU_VISIBLE_DEVICES=6` 同卡）
#
# 用法（宿主 Mlu-1 上跑，脚本自己 docker exec）：
#   bash run_mlu590_closeout_20261217.sh
#   RUNID=myrun bash run_mlu590_closeout_20261217.sh
# =============================================================================
set -u

C=dc-mlu590-hliu553              # 运行时容器（torch 2.7.1+cpu / torch_mlu 1.29.2）
CV=dc-mlu590-vllm-hliu553        # 服务化容器（vLLM 0.20.2 app 镜像；本轮开头 Exited）
PY=/flagos/bin/python3
DEV2=${DEV2:-6,7}                # 两腿 / 双卡流语义：容器内逻辑 0,1
DEV=${DEV:-6}                    # 服务化单卡：容器内逻辑 0
PORT=${PORT:-8105}
RUNID=${RUNID:-$(date +%Y%m%d_%H%M%S)}

CODE=/work/dc_cap_20261216/dev/device-context/prototype          # 容器视角
HCODE=/srv/hliu553/dc_cap_20261216/dev/device-context/prototype # 宿主视角（宿主路径必须分开给）
WB=/srv/hliu553/dc_closeout_20261217_out   # 宿主证据根
CB=/work/dc_closeout_20261217_out          # 容器证据根
WK=/work/dc_closeout_20261217              # 容器工作区（两腿合成缓存 / 普通目录软链）
HWK=/srv/hliu553/dc_closeout_20261217      # 宿主视角同一目录（两腿脚本的标记文件双向校验）
HO=$WB/run_$RUNID
O=$CB/run_$RUNID
MODEL=/hf_cache/hub/models--Qwen--Qwen3-Embedding-0.6B/snapshots/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3

mkdir -p "$HO" "$HWK"
SUMMARY="$HO/summary.tsv"; printf "step\trc\tverdict\n" > "$SUMMARY"
echo "run-id: $RUNID"
echo "证据（宿主）: $HO"
echo "选卡：两腿/流语义 MLU_VISIBLE_DEVICES=$DEV2；服务化 DEV=$DEV（PORT=$PORT）"

want() { [ -z "${ONLY:-}" ] && return 0; case ",$ONLY," in *",$1,"*) return 0;; esac; return 1; }
rec() { printf "%s\t%s\t%s\n" "$1" "$2" "$3" >> "$SUMMARY"; }

# ── k0 版本自证 ──────────────────────────────────────────────────────────────
if want k0; then
  echo "=== [k0] 版本自证（容器内 md5；与仓库 HEAD 对照）==="
  docker exec "$C" bash -lc "cd $CODE && md5sum \
    runtime/backends/cambricon/backend.py \
    scripts/run_legparity_dcmodel.sh \
    scripts/serve_standard.sh \
    probes/probe_stream_semantics_full.py \
    probes/probe_capability_matrix_cambricon.py \
    runtime/proto/model_path.py \
    runtime/proto/proto_infer_leg.py \
    runtime/proto/proto_train_leg.py" > "$HO/k0_md5.txt" 2>&1
  sed 's/^/  /' "$HO/k0_md5.txt"
  echo
fi

# ── s07b 双卡流语义（S13 首次真跑）─────────────────────────────────────────
if want s07b; then
  echo "=== [s07b] 流语义（双可见卡 $DEV2）$(date '+%H:%M:%S') ==="
  mkdir -p "$HO/s07b"
  docker exec -e MLU_VISIBLE_DEVICES=$DEV2 -e DC_BACKEND=cambricon -e DC_ROOT=$CODE \
    -e DC_OUT_DIR=$O/s07b -e PYTHONDONTWRITEBYTECODE=1 "$C" \
    bash -lc "cd $CODE && $PY -u probes/probe_stream_semantics_full.py" \
    > "$HO/s07b_stream_semantics_2card.log" 2>&1
  rc=$?
  v=$(grep -aoE "STREAM_SEMANTICS_(PASS|PARTIAL|FAIL)" "$HO/s07b_stream_semantics_2card.log" | tail -1)
  rec s07b "$rc" "${v:-(no-verdict)}"
  echo "  rc=$rc verdict=${v:-(no-verdict)}"
  grep -aE "^\[S13\]|S13_multidevice" "$HO/s07b_stream_semantics_2card.log" | head -3 | sed 's/^/    /'
  echo
fi

# ── l1 两腿（核心脚本 `run_legparity_dcmodel.sh`）────────────────────────────
if want l1; then
  echo "=== [l1] 两腿 DC_MODEL 口径（DEVS=$DEV2 · MAX_STEPS=50）$(date '+%H:%M:%S') ==="
  HOSTCORE=$HCODE/scripts/run_legparity_dcmodel.sh
  C=$C PY=$PY PROTO=$CODE WORK=$WK HOST_WORK=$HWK MODEL=$MODEL \
    VIS_VAR=MLU_VISIBLE_DEVICES DC_BACKEND=cambricon DC_DIST_BT=cncl \
    DEVS=$DEV2 MAX_STEPS=50 RUNID="leg_$RUNID" \
    bash "$HOSTCORE" > "$HO/l1_legparity.log" 2>&1
  rc=$?
  v=$(grep -aoE "VERDICT: LEGPARITY_(PASS|FAIL)|[0-9]+ 通过 / [0-9]+ 失败" "$HO/l1_legparity.log" | tail -1)
  rec l1 "$rc" "${v:-(no-verdict)}"
  echo "  rc=$rc verdict=${v:-(no-verdict)}"
  grep -aE "INFER_LEG|TRAIN_LEG|\[PASS\]|\[FAIL\]|Δloss" "$HO/l1_legparity.log" | tail -14 | sed 's/^/    /'
  # 把两腿原始产物并入本轮证据目录（宿主 cp；容器侧同一目录）
  [ -d "$HWK/legparity_out/leg_$RUNID" ] && cp -r "$HWK/legparity_out/leg_$RUNID" "$HO/l1_legparity_run"
  echo
fi

# ── sv1 服务标品（STOP_AFTER=1）───────────────────────────────────────────────
if want sv1; then
  echo "=== [sv1] 服务标品（STOP_AFTER=1 · 卡 $DEV · PORT=$PORT）$(date '+%H:%M:%S') ==="
  docker ps -a --filter "name=^${CV}$" --format "  容器 前："'{{.Names}} {{.Status}}'
  docker start "$CV" >/dev/null 2>&1 && echo "  docker start $CV OK"
  sleep 4
  docker exec "$CV" bash -lc "test -f '$MODEL/config.json' && echo '  容器内模型目录 ✓' || echo '  ✗ 容器内模型不存在：$MODEL'"
  mkdir -p "$HO/sv1"
  docker exec -e DC_BACKEND=cambricon -e DEV=$DEV -e STOP_AFTER=1 -e PORT=$PORT \
    -e READY_BUDGET=900 -e SMOKE_TIMEOUT=600 -e MODEL=$MODEL -e DC_OUT_DIR=$O/sv1 \
    "$CV" bash -lc "cd $CODE && bash scripts/serve_standard.sh"
  rc=$?
  v=$(grep -aoE "SERVE_STANDARD_(PASS|FAIL) \(ready=[01] smoke=[01]\)" "$HO/sv1/serve_standard.log" | tail -1)
  rec sv1 "$rc" "${v:-(no-verdict)}"
  echo "  rc=$rc verdict=${v:-(no-verdict)}"
  grep -aE "就绪|维度=|冒烟|verdict|用卡后|MiB/" "$HO/sv1/serve_standard.log" | tail -8 | sed 's/^/    /'
  echo
fi

# ── sv2 消费方腿（STOP_AFTER=0 + 预热/计时各 5 轮 + 清理）────────────────────
if want sv2; then
  echo "=== [sv2] 消费方腿（服务 STOP_AFTER=0 · 消费方同卡 $DEV）$(date '+%H:%M:%S') ==="
  docker start "$CV" >/dev/null 2>&1 && echo "  docker start $CV OK"
  sleep 2
  mkdir -p "$HO/sv2"
  docker exec -d -e DC_BACKEND=cambricon -e DEV=$DEV -e STOP_AFTER=0 -e PORT=$PORT \
    -e READY_BUDGET=900 -e SMOKE_TIMEOUT=600 -e MODEL=$MODEL -e DC_OUT_DIR=$O/sv2 \
    "$CV" bash -lc "cd $CODE && bash scripts/serve_standard.sh"
  ready=0
  for i in $(seq 1 90); do
    sleep 10
    code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 "http://127.0.0.1:$PORT/v1/models" 2>/dev/null || echo 000)
    if [ "$code" = "200" ]; then ready=1; echo "  就绪：第 $((i*10)) s（http $code）"; break; fi
  done
  echo "  ready=$ready"
  if [ "$ready" = "1" ]; then
    # 预热（丢弃）→ 计时：同 11-03 `gmu_ab` 两轮口径（区分度/吞吐可比）
    docker exec -e DC_BACKEND=cambricon -e SERVE_PORT=$PORT -e MLU_VISIBLE_DEVICES=$DEV \
      -e SERVE_REQ_TIMEOUT=600 "$CV" bash -lc \
      "cd $CODE && python3 -u runtime/proto/proto_infer_serve.py --rounds 5 --out $O/sv2/consumer_warm.json" \
      > "$HO/sv2_consumer_warm.log" 2>&1
    echo "  预热轮 rc=$? $(grep -aoE 'SERVE_LEG_(PASS|FAIL) \| [0-9]+/[0-9]+' "$HO/sv2_consumer_warm.log" | tail -1)"
    docker exec -e DC_BACKEND=cambricon -e SERVE_PORT=$PORT -e MLU_VISIBLE_DEVICES=$DEV \
      -e SERVE_REQ_TIMEOUT=600 "$CV" bash -lc \
      "cd $CODE && python3 -u runtime/proto/proto_infer_serve.py --rounds 5 --out $O/sv2/consumer_measured.json" \
      > "$HO/sv2_consumer.log" 2>&1
    rc=$?
    v=$(grep -aoE "SERVE_LEG_(PASS|FAIL) \| [0-9]+/[0-9]+" "$HO/sv2_consumer.log" | tail -1)
    rec sv2 "$rc" "${v:-(no-verdict)}"
    echo "  计时轮 rc=$rc verdict=${v:-(no-verdict)}"
    grep -aE "^\[[0-9b]+\]|吞吐|区分度|SERVE_LEG_" "$HO/sv2_consumer.log" | tail -12 | sed 's/^/    /'
  else
    rec sv2 1 "(not-ready)"
    echo "  !! 未在预算内就绪 —— vllm_serve.log 尾："
    tail -10 "$HO/sv2/vllm_serve.log" 2>/dev/null | sed 's/^/    /'
  fi
  # 停机（大小写都要清：TP>1 时 vLLM 子进程名是大写 `VLLM::`；单卡同样清一遍）
  docker exec "$CV" bash -lc 'pkill -f "[s]erve_standard.sh" 2>/dev/null; sleep 1;
      pkill -9 -f "[v]llm serve" 2>/dev/null; pkill -9 -f "VLLM::" 2>/dev/null' || true
  left=99
  for _ in $(seq 1 18); do
    sleep 5
    left=$(docker exec "$CV" bash -lc 'ps -eo pid,stat,cmd | grep -aiE "[v]llm|[s]erve_standard" | grep -v defunct | wc -l' 2>/dev/null || echo 99)
    [ "$left" = "0" ] && break
  done
  echo "  清理后残留进程数=$left"
  echo
fi

# ── 收尾：容器与卡状态回读（恢复服务容器到 Exited：与进场前一致）───────────────
if want sv1 || want sv2; then
  docker stop "$CV" >/dev/null 2>&1 && echo "docker stop $CV OK（恢复进场前的 Exited 状态）"
fi
if want s07b || want l1 || want sv1 || want sv2; then
  echo "=== [cli] 收尾复核（卡 $DEV2 的显存回读）==="
  docker exec -e MLU_VISIBLE_DEVICES=$DEV2 "$C" bash -lc "python3 -c \"
import torch
for i in range(torch.mlu.device_count()):
    f, t = torch.mlu.mem_get_info(i)
    print('    dev%d free=%.2f GiB / total=%.2f GiB' % (i, f/2**30, t/2**30))
\"" 2>&1 | tail -3
  cnmon 2>&1 | sed -n '/^| Card  MI/,$p' | head -6 | sed 's/^/  cnmon /'
fi

echo "=========== 汇总（$SUMMARY）==========="
column -t -s $'\t' "$SUMMARY" 2>/dev/null || cat "$SUMMARY"
echo
n_all=$(( $(wc -l < "$SUMMARY") - 1 ))
n_fail=$(awk -F'\t' 'NR>1 && ($2!=0 || $3 !~ /PASS/ || $3 ~ /FAIL|PARTIAL|no-verdict|not-ready/)' "$SUMMARY" | wc -l)
if [ "$n_fail" -eq 0 ]; then
  echo "overall: PASS（$n_all 段 rc=0 且 verdict 均为 PASS）"; exit 0
else
  echo "overall: FAIL（$n_fail/$n_all 段）"; awk -F'\t' 'NR>1 && ($2!=0 || $3 !~ /PASS/ || $3 ~ /FAIL|PARTIAL|no-verdict|not-ready/)' "$SUMMARY" | sed 's/^/  /'; exit 1
fi
