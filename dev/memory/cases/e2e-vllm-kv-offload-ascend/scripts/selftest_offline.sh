#!/usr/bin/env bash
# e2e-vllm-kv-offload-ascend 离线自测：不占卡、不起容器、不碰任何进程。
#
# 覆盖的是「不需要 die 也能验」的部分。第 1–6 步里真正要卡的环节（up.sh、aclInit、vLLM 启动、
# connector 在 worker 侧注册、收尾释放）不在这里，只能真跑 run.sh——本自测通过不等于样例通过。
#   A 门禁：PATH 垫片顶替 npu-smi / docker，以 E2E_GATE_ONLY=1 / 2 跑 run.sh 第 0 步的 16 个场景
#     （自动挑 die、die 被进程占用、die 被别人的容器映射、别人的特权容器、整机清单只记录、没有可选 die、
#     端口被占、镜像 id 不一致、开卡实测通过与三种失败）。垫片对未预期的 docker 调用一律报错（守卫）。
#   B 起服务参数链：PATH 垫片顶替 vllm / pkill / curl / npu-smi，跑 launch_in_container.sh → 真实
#     serve_standard.sh，截获它交给 `vllm serve` 的 argv，核对下发的 kv-transfer-config（RUNBOOK §3 原文
#     + kv_role）原样到达、PYTHONPATH 里没有任何宿主组件目录，并核对 run.sh 内置的「原文」「下发串」的关系
#   C 固化形态取证模块 scripts/baked_provenance.py：在临时 venv 里放假的三个固化包，核对通过路径与
#     四种不通过路径，并把阶段记录的字段与训练腿样例的 evidence/imports.json 逐键比对
#   D 请求腿 + 汇总：本机 mock 一个 OpenAI 接口跑 e2e_requests.sh，再用合成的日志目录跑 make_summary.py
#     的 PASS 路径与截选生成；检查点 4 逐条口径的正反向用例；缺检查点 1、缺加载证据、加载证据不通过
#     三种情况判 FAIL
# 用法（任意目录执行；不依赖宿主上的 FlagMemory 组件仓）：
#   bash dev/memory/cases/e2e-vllm-kv-offload-ascend/scripts/selftest_offline.sh
# 退出码 0 = 全部符合预期。所有产物只落 mktemp 目录、测完即删；这里的响应全是假的，不写 evidence/。
# 门禁场景在一个临时搭的仓根副本上跑（只含本样例、运行环境目录、镜像基线与服务启动脚本），这样
# 仓里别的宿主侧辅助脚本不会被带进预检路径，docker 垫片的守卫才是严格的。
set -uo pipefail

SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CASE="$(cd "$SCRIPTS/.." && pwd)"
ROOT="$(cd "$CASE/../../../.." && pwd)"
TRAINING_IMPORTS="$ROOT/dev/memory/cases/pool-ascend910c/evidence/imports.json"
ORIG_PATH="$PATH"
T="$(mktemp -d /tmp/e2e-selftest.XXXXXX)"
export SHIM_T="$T"      # docker 垫片的工作目录；垫片脚本里不展开变量，运行时自己取
PASS_N=0; FAIL_N=0

ok()   { PASS_N=$((PASS_N + 1)); echo "  [OK]   $*"; }
bad()  { FAIL_N=$((FAIL_N + 1)); echo "  [BAD]  $*"; }
check() { local want="$1" got="$2"; shift 2; [ "$got" = "$want" ] && ok "$*（$got）" || bad "$*：期望 $want，实际 $got"; }
free_port() { python3 -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])"; }

cleanup() {
  rm -rf "$T"
  if [ "$FAIL_N" = 0 ]; then echo "selftest: PASS（符合预期 $PASS_N 项）"; exit 0; fi
  echo "selftest: FAIL（符合预期 $PASS_N 项，不符 $FAIL_N 项）"; exit 1
}
trap cleanup EXIT

echo "== A 门禁（E2E_GATE_ONLY=1 / 2，npu-smi 与 docker 为垫片）"
EVIDENCE_BEFORE="$(ls -la --time-style=+%s "$CASE/evidence" 2>&1)"
# 临时仓根副本：本样例 + 运行环境目录 + 镜像基线 + 服务启动脚本 + 假模型目录
FAKE="$T/fakeroot"; FAKE_CASE="$FAKE/dev/memory/cases/$(basename "$CASE")"
mkdir -p "$FAKE/dev/images/ascend-infer-vllm/v2/env/v0" "$FAKE/dev/device-context/prototype/scripts" "$FAKE/dev/memory/cases"
cp -r "$CASE" "$FAKE_CASE"
cp "$ROOT/dev/images/ascend-infer-vllm/v2/image.baseline.yaml" "$FAKE/dev/images/ascend-infer-vllm/v2/"
cp "$ROOT/dev/images/ascend-infer-vllm/v2/env/v0/"{docker-compose.yml,env.baseline.yaml} "$FAKE/dev/images/ascend-infer-vllm/v2/env/v0/"
cp "$ROOT/dev/device-context/prototype/scripts/serve_standard.sh" "$FAKE/dev/device-context/prototype/scripts/"
mkdir -p "$T/models/Qwen2.5-1.5B"; echo '{}' > "$T/models/Qwen2.5-1.5B/config.json"
[ ! -e "$FAKE/dev/memory/container_who.sh" ] && ok "A/临时仓根里没有宿主侧辅助脚本（预检路径只跑 run.sh 自己的核对）" \
  || bad "A/临时仓根里不该有 container_who.sh"
mkdir -p "$T/binA"
# 假 npu-smi，取真实 3 格版式：die 0、3 空闲；die 1 一个进程；die 2 两个进程
cat > "$T/npu.txt" <<'EOF'
+---------------------------+---------------+----------------------------------------------------------------------+
| NPU   Name                | Health        | Power(W)             Temp(C)                 Hugepages-Usage(page)   |
| Chip  Phy-ID              | Bus-Id        | AICore(%)            Memory-Usage(MB)        HBM-Usage(MB)           |
+===========================+===============+======================================================================+
| 0     Ascend910           | OK            | 199.4                33                      0    / 0                |
| 0     0                   | 0000:9D:00.0  | 0                    0    / 0                25000/ 65536            |
+------------------------------------------------------------------------------------------------------------------+
| 0     Ascend910           | OK            | -                    | 33                      0    / 0                |
| 1     1                   | 0000:9F:00.0  | 71                   0    / 0                25777/ 65536            |
+===========================+===============+======================================================================+
| 1     Ascend910           | OK            | 233.3                33                      0    / 0                |
| 0     2                   | 0000:99:00.0  | -                    0    / 0                26918/ 65536            |
+------------------------------------------------------------------------------------------------------------------+
| 1     Ascend910           | OK            | -                    | 32                      0    / 0                |
| 1     3                   | 0000:9B:00.0  | 44                   0    / 0                25000/ 65536            |
+===========================+===============+======================================================================+
+---------------------------+---------------+----------------------------------------------------------------------+
| NPU     Chip              | Process id    | Process name       | Process memory(MB)    | Process id in container |
+===========================+===============+======================================================================+
| 0       1                 | 1509170       | python             | 22939                 | NA                      |
| 1       0                 | 1509171       | python             | 23841                 | NA                      |
| 1       0                 | 1509400       | python             | 12                    | NA                      |
+===========================+===============+======================================================================+
EOF
cat > "$T/binA/npu-smi" <<EOF
#!/usr/bin/env bash
cat "$T/npu.txt"
EOF
# docker 垫片：只认预检路径会发出的调用；其余调用记进 docker-unexpected.log 并以 97 退出（守卫）
cat > "$T/binA/docker" <<'EOF'
#!/usr/bin/env bash
unexpected() { echo "$*" >> "$SHIM_T/docker-unexpected.log"; echo "[shim docker] 未预期的调用: $*" >&2; exit 97; }
case "$1" in
  ps)
    case "$*" in
      "ps -q") [ "${SHIM_HAS_CONTAINER:-0}" = 1 ] && echo deadbeef0000; : ;;
      "ps -aq --filter label="*) [ -f "$SHIM_T/probe-left" ] && { rm -f "$SHIM_T/probe-left"; echo deadbeef0001; } ;;
      "ps --format "*|"ps -a --format "*) : ;;
      *) unexpected "$*" ;;
    esac ;;
  inspect) [ "$#" = 4 ] || unexpected "$*"
            printf '/someone-else\t%s\t%s\n' "${SHIM_PRIVILEGED:-false}" "${SHIM_DEVICES:-/dev/davinci0 /dev/davinci1}" ;;
  image) case "$*" in
           "image inspect "*" --format {{.Id}}")
             if [ "${SHIM_IMAGE_MISMATCH:-0}" = 1 ]; then echo sha256:deadbeef; else cat "$SHIM_T/image.id"; fi ;;
           *) unexpected "$*" ;;
         esac ;;
  run) echo "$*" >> "$SHIM_T/docker-run.log"; node="${@: -1}"
       case "${SHIM_PROBE:-ok}" in
         ok) printf 'open %s: OK (O_RDWR)\ncan not use command: npu-smi info\ndevice_count=1\n' "$node" ;;
         count0) printf 'open %s: OK (O_RDWR)\ndevice_count=0\n' "$node"; exit 1 ;;
         ebusy) printf 'open %s: EBUSY (Device or resource busy)\n' "$node"; exit 52 ;;
         hangleak) touch "$SHIM_T/probe-left"; printf 'open %s: ...\n' "$node"; exit 124 ;;
         *) unexpected "$*" ;;
       esac ;;
  rm) [ "$#" = 3 ] && [ "$2" = -f ] || unexpected "$*" ;;
  *) unexpected "$*" ;;
esac
EOF
chmod +x "$T/binA/"*
# 镜像 id 取现行环境基线里的值（run.sh 读的就是它）
python3 - "$FAKE/dev/images/ascend-infer-vllm/v2/env/v0/env.baseline.yaml" "$T/image.id" <<'PY'
import sys
import yaml

open(sys.argv[2], "w").write(yaml.safe_load(open(sys.argv[1]))["image"]["id"] + "\n")
PY
PORT_A="$(free_port)"
gate() {  # $1=标签  $2=期望退出码  其余=传给 run.sh（及 docker 垫片）的 KEY=VAL；打印判定相关行并核对退出码
  local label="$1" want_rc="$2"; shift 2
  PATH="$T/binA:$ORIG_PATH" env E2E_GATE_ONLY="${GATE_ONLY:-1}" PORT="$PORT_A" FLAGRT_MODELS_DIR="$T/models" \
    E2E_CASE_LOG_DIR="$T/logA-$label" "$@" bash "$FAKE_CASE/run.sh" > "$T/outA.txt" 2>&1
  local rc=$?
  grep -E '^\[ERROR\]|选用 die|^gate:|门禁第 [12] 条|整机清单' "$T/outA.txt" | cut -c1-170 | sed 's/^/         /'
  check "$want_rc" "$rc" "A/$label"
}
fact_of() { awk -F'\t' -v k="$2" '$1 == k { print $2 }' "$T/logA-$1/facts.tsv"; }

echo "  -- A1 自动挑 die（期望 PASS：die 0 零进程但被别人的容器映射，跳过；选 die 3）"
gate a1 0 SHIM_HAS_CONTAINER=1
grep -q "选用 die=3" "$T/outA.txt" && ok "A/a1 选了 die 3" || bad "A/a1 没选 die 3"
echo "  -- A2 指定 die 有进程记录（记录现场，继续核对映射；正式运行还须通过开卡探针）"
gate a2 0 INFER_DIE=2
grep -q "INFER_DIE=2 的进程记录" "$T/outA.txt" && ok "A/a2 保留 die 2 的进程记录" || bad "A/a2 缺少 die 2 的进程记录"
check 2 "$(fact_of a2 die)" "A/a2 通过映射核对"
echo "  -- A3 指定空闲且未被映射的 die（期望 PASS、选 die 3）"
gate a3 0 SHIM_HAS_CONTAINER=1 INFER_DIE=3
grep -q "选用 die=3" "$T/outA.txt" && ok "A/a3 选了 die 3" || bad "A/a3 没选 die 3"
check "" "$(fact_of a3 die_mapped_by)" "A/a3 所选 die 没有被映射"
echo "  -- A4 指定的 die 不存在（期望 FAIL）"
gate a4 2 INFER_DIE=99
grep -q "INFER_DIE=99 不在 npu-smi 的 die 列表里" "$T/outA.txt" && ok "A/a4 报出 die 不在列表" || bad "A/a4 没报 die 不在列表"
echo "  -- A5 指定的 die 零进程但被别人的非特权容器映射（期望 FAIL：门禁第 1 条）"
gate a5 2 SHIM_HAS_CONTAINER=1 INFER_DIE=0
grep -q "门禁第 1 条未通过：所选 die=0 与别的在跑容器冲突" "$T/outA.txt" && ok "A/a5 报出 die 0 与别的容器冲突" || bad "A/a5 没报 die 0 的冲突"
grep -q "标 \[privileged\] 的是特权容器" "$T/outA.txt" && ok "A/a5 提示语说明了 [privileged] 的含义" || bad "A/a5 提示语没有说明 [privileged]"
check someone-else "$(fact_of a5 die_mapped_by)" "A/a5 记下映射所选 die 的容器"
grep -q "someone-else" "$T/outA.txt" && ok "A/a5 打印了冲突容器的设备映射" || bad "A/a5 没打印冲突容器"
echo "  -- A6 别人有特权容器（视为可能触及全部设备；期望 FAIL，单列并判定）"
gate a6 2 SHIM_HAS_CONTAINER=1 SHIM_PRIVILEGED=true INFER_DIE=3
grep -q "\[privileged\]" "$T/outA.txt" && ok "A/a6 把特权容器单列" || bad "A/a6 没有单列特权容器"
check someone-else "$(fact_of a6 privileged_card_container_names)" "A/a6 记下特权容器"
check "" "$(fact_of a6 die_mapped_by)" "A/a6 特权容器不算作「映射了该 die」"
echo "  -- A7 别人的非特权带卡容器在跑但不映射所选 die（期望 PASS；整机清单与各 die 占用照常打印）"
gate a7 0 SHIM_HAS_CONTAINER=1 SHIM_DEVICES=/dev/davinci9 INFER_DIE=3
grep -q "整机清单" "$T/outA.txt" && ok "A/a7 打印了整机清单（只记录）" || bad "A/a7 没打印整机清单"
grep -q "^  die 3 " "$T/outA.txt" && ok "A/a7 打印了各 die 占用" || bad "A/a7 没打印各 die 占用"
check 1 "$(fact_of a7 card_containers)" "A/a7 整机清单计数照记"
echo "  -- A8 所选 die 同时有进程记录和运行容器映射（映射冲突导致拒绝）"
gate a8 2 SHIM_HAS_CONTAINER=1 INFER_DIE=1
grep -q "INFER_DIE=1 的进程记录" "$T/outA.txt" && ok "A/a8 保留进程记录" || bad "A/a8 缺少进程记录"
check someone-else "$(fact_of a8 die_mapped_by)" "A/a8 映射冲突被记录"
echo "  -- A9 所有 die 都有进程记录，但没有运行容器映射（仅检查映射可过）"
cp "$T/npu.txt" "$T/npu-idle.txt"
printf '| 0       0                 | 1509999       | python             | 100                   | NA                      |\n| 1       1                 | 1509998       | python             | 100                   | NA                      |\n' >> "$T/npu.txt"
gate a9 0
check 4 "$(fact_of a9 dies_busy)" "A/a9 记录四张 die 的进程占用"
echo "  -- A10 自动选卡时全部 die 均与特权容器冲突"
gate a10 2 SHIM_HAS_CONTAINER=1 SHIM_PRIVILEGED=true
grep -q "没有可选 die：全部 die 均与运行容器的设备映射或特权模式冲突" "$T/outA.txt" \
  && ok "A/a10 报出无可选 die 的原因" || bad "A/a10 没报映射冲突"
cp "$T/npu-idle.txt" "$T/npu.txt"
echo "  -- A11 端口上已有服务（期望 FAIL）"
python3 - "$T/port.txt" > /dev/null 2>&1 <<'PY' &
import socket, sys, time
s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1)
open(sys.argv[1], "w").write(str(s.getsockname()[1])); time.sleep(30)
PY
LISTENER_PID=$!
for _ in $(seq 1 50); do [ -s "$T/port.txt" ] && break; sleep 0.2; done
PATH="$T/binA:$ORIG_PATH" env E2E_GATE_ONLY=1 PORT="$(cat "$T/port.txt")" FLAGRT_MODELS_DIR="$T/models" \
  E2E_CASE_LOG_DIR="$T/logA-a11" bash "$FAKE_CASE/run.sh" > "$T/outA.txt" 2>&1
check 2 "$?" "A/a11"
grep -q "已有服务在监听" "$T/outA.txt" && ok "A/a11 报出端口被占" || bad "A/a11 没报端口被占"
kill "$LISTENER_PID" 2>/dev/null; wait "$LISTENER_PID" 2>/dev/null
check port_in_use "$(fact_of a11 error_stage)" "A/a11 中止阶段"
echo "  -- A12 镜像 id 与基线不一致（期望 FAIL）"
gate a12 2 SHIM_IMAGE_MISMATCH=1
check image_id "$(fact_of a12 error_stage)" "A/a12 中止阶段"
grep -q "镜像 id 与 env 基线不一致" "$T/outA.txt" && ok "A/a12 报出镜像 id 不一致" || bad "A/a12 没报镜像 id 不一致"
[ ! -e "$T/docker-run.log" ] && ok "A/E2E_GATE_ONLY=1 的全部场景都没有起探针容器（docker run 一次都没发生）" \
  || bad "A/E2E_GATE_ONLY=1 的场景里出现了 docker run：$(cat "$T/docker-run.log")"
rm -f "$T/docker-run.log"
echo "  -- A13 预检 + 开卡实测：探针通过（期望 gate: PASS）"
GATE_ONLY=2 gate a13 0 SHIM_HAS_CONTAINER=1 INFER_DIE=3; GATE_ONLY=1
grep -q "门禁第 2 条通过" "$T/outA.txt" && ok "A/a13 报出门禁第 2 条通过" || bad "A/a13 没报门禁第 2 条"
check true "$(fact_of a13 die_open_probe)" "A/a13 记下开卡实测通过"
check 0 "$(fact_of a13 die_open_probe_rc)" "A/a13 记下探针退出码"
grep -q "^gate: PASS（E2E_GATE_ONLY=2" "$T/outA.txt" && grep -q "已做门禁第 2 条开卡实测" "$T/outA.txt" \
  && ok "A/a13 判定行注明已做开卡实测" || bad "A/a13 判定行不对：$(grep '^gate:' "$T/outA.txt")"
[ "$(grep -c '^run --rm ' "$T/docker-run.log")" = 1 ] && ok "A/a13 只起了一个探针容器" || bad "A/a13 探针容器数不是 1"
grep -q -- "--device /dev/davinci3 --device /dev/davinci_manager --device /dev/devmm_svm --device /dev/hisi_hdc" "$T/docker-run.log" \
  && ok "A/a13 探针容器只映射所选 die 与三个控制节点" || bad "A/a13 探针容器的设备映射不对"
grep -q -- "--volume /usr/local/Ascend/driver:/usr/local/Ascend/driver:ro" "$T/docker-run.log" \
  && ok "A/a13 探针容器的驱动目录只读挂载" || bad "A/a13 驱动挂载不是只读"
rm -f "$T/docker-run.log"
echo "  -- A14 开卡实测：设备枚举数不是 1（期望 gate: FAIL）"
GATE_ONLY=2 gate a14 2 SHIM_PROBE=count0; GATE_ONLY=1
check die_open_probe "$(fact_of a14 error_stage)" "A/a14 中止阶段"
check false "$(fact_of a14 die_open_probe)" "A/a14 记下开卡实测未通过"
echo "  -- A15 开卡实测：设备节点打不开（期望 gate: FAIL）"
GATE_ONLY=2 gate a15 2 SHIM_PROBE=ebusy; GATE_ONLY=1
check die_open_probe "$(fact_of a15 error_stage)" "A/a15 中止阶段"
grep -q "EBUSY" "$T/outA.txt" && ok "A/a15 原样打印探针输出" || bad "A/a15 没有打印探针输出"
echo "  -- A16 开卡实测被杀且留下探针容器（期望 gate: FAIL；收尾清掉残留并复核）"
GATE_ONLY=2 gate a16 2 SHIM_PROBE=hangleak; GATE_ONLY=1
check die_open_probe "$(fact_of a16 error_stage)" "A/a16 中止阶段"
grep -q "已清除本次运行遗留的探针容器 deadbeef0001" "$T/outA.txt" && ok "A/a16 收尾清掉了残留的探针容器" \
  || bad "A/a16 没清残留探针容器"
check 0 "$(fact_of a16 leftover_probe_containers)" "A/a16 复核探针容器无残留"
check true "$(fact_of a16 container_removed)" "A/a16 没起过环境，环境容器不存在"
[ ! -s "$T/docker-unexpected.log" ] && ok "A/守卫：预检路径没有发出未预期的 docker 调用" \
  || { bad "A/预检路径发出了未预期的 docker 调用"; cat "$T/docker-unexpected.log"; }
[ "$EVIDENCE_BEFORE" = "$(ls -la --time-style=+%s "$CASE/evidence" 2>&1)" ] \
  && ok "A 预检模式没有改动 evidence/" || bad "A 预检模式改动了 evidence/"

echo "== B 起服务参数链（launch_in_container.sh → 真实 serve_standard.sh，vllm 为垫片）"
mkdir -p "$T/binB" "$T/outB"
cat > "$T/binB/vllm" <<EOF
#!/usr/bin/env bash
python3 -c 'import json,sys; print(json.dumps(sys.argv[1:], ensure_ascii=False))' "\$@" > "$T/argv.json"
EOF
printf '#!/usr/bin/env bash\nexit 0\n' > "$T/binB/pkill"      # serve_standard.sh 的 cleanup() 不许真杀任何进程
printf '#!/usr/bin/env bash\nprintf 000\n' > "$T/binB/curl"    # 就绪探测永远不 200，垫片 vllm 退出后脚本即结束
printf '#!/usr/bin/env bash\nexit 0\n' > "$T/binB/npu-smi"
chmod +x "$T/binB/"*
# run.sh 内置的两串：原文（RUNBOOK §3 照抄，无 kv_role）与下发串（原文 + kv_role=kv_both）
RUNBOOK_KV="$(sed -n "s/^RUNBOOK_KV_TRANSFER_CONFIG='\(.*\)'$/\1/p" "$CASE/run.sh")"
EFFECTIVE_KV="$(sed -n "s/^KV_TRANSFER_CONFIG='\(.*\)'$/\1/p" "$CASE/run.sh")"
python3 - "$RUNBOOK_KV" "$EFFECTIVE_KV" <<'PY' && ok "B/run.sh 内置的「原文」「下发串」关系正确（下发串 = 原文 + kv_role=kv_both，原文无 kv_role）" \
  || bad "B/run.sh 内置的 RUNBOOK_KV_TRANSFER_CONFIG / KV_TRANSFER_CONFIG 关系不对（或 sed 没取到）"
import json
import sys

runbook, effective = (json.loads(a) for a in sys.argv[1:3])
want = dict(runbook)
want["kv_role"] = "kv_both"
assert "kv_role" not in runbook and effective == want, (runbook, effective)
PY
KV="$EFFECTIVE_KV"
PATH="$T/binB:$ORIG_PATH" E2E_MODELS_CONTAINER_ROOT="$T/models" \
  bash "$SCRIPTS/launch_in_container.sh" "$ROOT/dev/device-context/prototype/scripts/serve_standard.sh" \
  Qwen2.5-1.5B qwen2.5-1.5b 18123 5 "$KV" "$T/outB" > "$T/outB.txt" 2>&1
check 0 "$?" "B/launch 退出码"
python3 - "$T/argv.json" "$KV" <<'PY' && echo "rc=0" > "$T/b.rc" || echo "rc=1" > "$T/b.rc"
import json
import sys

argv = json.load(open(sys.argv[1]))
want_text = sys.argv[2]
want = json.loads(want_text)
i = argv.index("--kv-transfer-config")
assert argv[0] == "serve", argv
assert argv[i + 1] == want_text and json.loads(argv[i + 1]) == want, argv[i + 1]
assert argv[i - 1] == "--enable-prefix-caching", argv
assert "--enforce-eager" in argv and "--tensor-parallel-size" in argv, argv
assert argv[1].endswith("/Qwen2.5-1.5B") and argv[argv.index("--served-model-name") + 1] == "qwen2.5-1.5b", argv
PY
[ "$(cat "$T/b.rc")" = "rc=0" ] && ok "B/vllm serve 收到的 --kv-transfer-config 与 run.sh 下发串（RUNBOOK §3 原文 + kv_role）的 JSON 逐字相等（单个 argv 元素）" \
  || { bad "B/argv 不符：$(cat "$T/argv.json" 2>/dev/null)"; cat "$T/outB.txt"; }
pp="$(sed -n 's/^\[launch\] PYTHONPATH=//p' "$T/outB.txt")"
case "$pp" in *FlagMemory*|*/workspace*) bad "B/PYTHONPATH 里有宿主组件目录：$pp" ;;
  *) ok "B/PYTHONPATH 里没有宿主组件目录（唯一新增项是取证钩子目录）" ;; esac
[ "${pp##*:}" = "$SCRIPTS/pyhook" ] && ok "B/取证钩子目录追加在 PYTHONPATH 末尾" || bad "B/PYTHONPATH 末项不是取证钩子目录：$pp"
grep -q "\[launch\] 取证钩子=on" "$T/outB.txt" && ok "B/取证钩子默认 on" || bad "B/取证钩子默认没有打开"
PATH="$T/binB:$ORIG_PATH" env -u PYTHONPATH E2E_CONNECTOR_LOG_HOOK=0 E2E_MODELS_CONTAINER_ROOT="$T/models" \
  bash "$SCRIPTS/launch_in_container.sh" "$ROOT/dev/device-context/prototype/scripts/serve_standard.sh" \
  Qwen2.5-1.5B qwen2.5-1.5b 18124 5 "$KV" "$T/outB-off" > "$T/outB-off.txt" 2>&1
check 0 "$?" "B/取证钩子 off 时 launch 退出码"
grep -q "\[launch\] 取证钩子=off" "$T/outB-off.txt" && ok "B/E2E_CONNECTOR_LOG_HOOK=0 时取证钩子 off" || bad "B/关不掉取证钩子"
check "（未设）" "$(sed -n 's/^\[launch\] PYTHONPATH=//p' "$T/outB-off.txt")" "B/钩子 off 且调用环境没有 PYTHONPATH 时 launch 不设 PYTHONPATH（没有前置任何目录）"
# 宿主侧的开关必须显式传进容器（docker exec 不继承宿主环境变量），否则宿主上设 0 时容器内仍是 on、
# summary.json 却记 connector_log_hook=false。第 1 步之后要占卡，离线自测到不了，这里做静态核对。
grep -q 'docker exec -e PYTHONSAFEPATH=1 -e E2E_CONNECTOR_LOG_HOOK="\$LOG_HOOK" ' "$CASE/run.sh" \
  && ok "B/run.sh 把 E2E_CONNECTOR_LOG_HOOK 显式传给容器内的 launch" \
  || bad "B/run.sh 没有把 E2E_CONNECTOR_LOG_HOOK 传进容器"
grep -n '/workspace/FlagMemory' "$CASE/run.sh" "$SCRIPTS/launch_in_container.sh" "$SCRIPTS/pyhook/sitecustomize.py" > "$T/fm-path-hits.txt" 2>&1 \
  && { bad "B/脚本里还出现宿主组件仓路径 /workspace/FlagMemory："; cat "$T/fm-path-hits.txt"; } \
  || ok "B/run.sh、launch_in_container.sh、sitecustomize.py 里都不再出现宿主组件仓路径 /workspace/FlagMemory"
python3 - "$SCRIPTS/pyhook" <<'PY' && ok "B/sitecustomize 只给 flagmemory logger 挂 handler（vllm.*、根 logger、其他第三方 logger 都不动）" \
  || bad "B/sitecustomize 副作用超出 flagmemory 这棵树"
import logging
import sys

sys.path.insert(0, sys.argv[1])
root, vllm, other = logging.getLogger(), logging.getLogger("vllm"), logging.getLogger("transformers")
before = (list(root.handlers), root.level, list(vllm.handlers), vllm.level, vllm.propagate, list(other.handlers))
import sitecustomize

fm = logging.getLogger("flagmemory.tiering.offload.npu.npu_worker")
assert len(logging.getLogger("flagmemory").handlers) == 1 and logging.getLogger("flagmemory").level == logging.INFO
assert (list(root.handlers), root.level, list(vllm.handlers), vllm.level, vllm.propagate, list(other.handlers)) == before
PY
PATH="$T/binB:$ORIG_PATH" bash "$SCRIPTS/launch_in_container.sh" x m s 1 1 '{"kv_connector": "X"}' "$T/outB" > /dev/null 2>&1
check 2 "$?" "B/JSON 含空白时拒绝启动"
PATH="$T/binB:$ORIG_PATH" bash "$SCRIPTS/launch_in_container.sh" x > /dev/null 2>&1
check 2 "$?" "B/参数个数不对时拒绝启动"

grep -Fq 'docker cp "$SERVE_SH" "$CONTAINER:$IN_CTN_DIR/serve_standard.sh"' "$CASE/run.sh" \
  && ok "B/零仓挂载环境通过 docker cp 送入标准服务启动入口" || bad "B/缺少标准服务启动入口的复制"

echo "== C 固化形态取证模块（临时 venv 里放假的三个固化包；不起容器、不占卡）"
W="$T/work"; L="$T/logdir"; mkdir -p "$W" "$L/container"
if python3 -m venv --without-pip "$T/venv" > "$T/venv.log" 2>&1; then
  VPY="$T/venv/bin/python3"
  SP="$("$VPY" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')"
  ok "C/临时 venv 就绪（site-packages 在临时目录里）"
else
  VPY=""; bad "C/建临时 venv 失败，C 节无法进行：$(cat "$T/venv.log")"
fi
if [ -n "$VPY" ]; then
  # 假的三个固化包：包目录 + dist-info（METADATA、RECORD），装进 venv 的 site-packages
  mkdir -p "$SP/flagmemory" "$SP/runtime" "$SP/flagrt_adapter"
  printf '__version__ = "0.3.0"\n' > "$SP/flagmemory/__init__.py"
  printf '__version__ = "0.1.0"\n__component_version__ = "0.4.0"\n' > "$SP/runtime/__init__.py"
  : > "$SP/flagrt_adapter/__init__.py"
  fake_dist() {  # $1=dist-info 目录名  $2=Name  $3=Version  其余=RECORD 里的相对路径
    local d="$SP/$1" name="$2" ver="$3" p; shift 3
    mkdir -p "$d"
    printf 'Metadata-Version: 2.1\nName: %s\nVersion: %s\n' "$name" "$ver" > "$d/METADATA"
    : > "$d/RECORD"
    for p in "$@"; do printf '%s,,\n' "$p" >> "$d/RECORD"; done
  }
  fake_dist flagmemory-0.3.0.dist-info flagmemory 0.3.0 flagmemory/__init__.py
  fake_dist flagos_device_context-0.4.0.dist-info flagos-device-context 0.4.0 runtime/__init__.py
  fake_dist flagrt_framework_adapter-0.4.0.dist-info flagrt-framework-adapter 0.4.0 flagrt_adapter/__init__.py
  EXPECTED='{"flagos-device-context": "0.4.0", "flagmemory": "0.3.0", "flagrt-framework-adapter": "0.4.0"}'
  # 以给定条件跑取证模块的两阶段记录，写到 $1 所在目录的 imports.json；末行打印 STAGES <阶段1> <阶段2> <整体>
  run_prov() {  # $1=输出目录  $2=预期版本 JSON  $3=额外 PYTHONPATH（可空）；SAFE 环境变量控制安全路径标志（1 / 0 / zero）
    local safe=(PYTHONSAFEPATH=1)
    [ "${SAFE:-1}" = 0 ] && safe=(-u PYTHONSAFEPATH)   # 关闭必须「不设」：该变量非空即开，写 0 也算开
    [ "${SAFE:-1}" = zero ] && safe=(PYTHONSAFEPATH=0)
    env "${safe[@]}" PYTHONPATH="$SCRIPTS${3:+:$3}" FLAGRT_BAKED_VERSIONS="$2" OUT="$1" \
      "${PROV_PY:-$VPY}" -c '
import os
from baked_provenance import Provenance
p = Provenance(os.environ["FLAGRT_BAKED_VERSIONS"], os.path.join(os.environ["OUT"], "imports.json"))
a = p.record("before_collection")
import flagmemory, runtime, flagrt_adapter   # 收集：导入被测包的顶层模块
b = p.record("before_tests")
print(f"STAGES {a} {b} {p.passed()}")' 2>/dev/null | tail -1
  }
  out="$(run_prov "$L/container" "$EXPECTED")"
  check "STAGES True True True" "$out" "C/通过路径：三个包都在 site-packages、版本与基线一致、无遮蔽、安全路径打开"
  cp "$L/container/imports.json" "$T/imports-positive.json"
  python3 - "$T/imports-positive.json" "$TRAINING_IMPORTS" "$SP" "$VPY" <<'PY' \
    && ok "C/阶段记录的字段与训练腿样例的加载证据逐键一致（只多一个 interpreter），键顺序也一致" \
    || bad "C/阶段记录的字段与训练腿样例的加载证据不一致"
import json
import sys

mine = json.load(open(sys.argv[1]))
ref = json.load(open(sys.argv[2]))
site, vpy = sys.argv[3], sys.argv[4]
MODULES = {"flagos-device-context": "runtime", "flagmemory": "flagmemory", "flagrt-framework-adapter": "flagrt_adapter"}
STAGES = {"before_collection", "before_tests"}
assert set(mine) == STAGES and set(ref) >= STAGES, (sorted(mine), sorted(ref))   # 训练腿另有训练环境特有的 shmem_after_tests
for stage, m in mine.items():
    r = ref[stage]
    assert set(m) - {"interpreter"} == set(r), (stage, sorted(set(m) ^ set(r)))
    assert list(m) == ["cwd", "interpreter"] + [k for k in r if k != "cwd"], list(m)
    assert set(m["packages"]) == set(MODULES), sorted(m["packages"])
    for name, module in MODULES.items():
        mine_keys, ref_keys = set(m["packages"][name]), set(r["packages"][name])
        assert mine_keys == ref_keys, (stage, name, sorted(mine_keys ^ ref_keys))
        check = m["packages"][name]
        assert check["module"] == module and check["expected_version"] == r["packages"][name]["expected_version"]
        assert check["__file__"] == site + "/" + module + "/__init__.py" and check["in_site_packages"] is True
        assert check["owned_by_distribution"] is True and check["version_match"] is True and check["pass"] is True
    assert m["safe_path"] is True and m["shadow_paths"] == [] and m["pass"] is True
    assert m["interpreter"] == vpy
print("C-FORMAT-OK")
PY
  echo "  -- 不通过路径"
  out="$(run_prov "$L/container" '{"flagos-device-context": "0.4.0", "flagmemory": "9.9.9", "flagrt-framework-adapter": "0.4.0"}')"
  check "STAGES False False False" "$out" "C/版本与镜像基线不一致（flagmemory 预期 9.9.9）⇒ 两阶段都不通过"
  grep -q '"version_match": false' "$L/container/imports.json" && ok "C/版本不符时记下 version_match=false" \
    || bad "C/版本不符时没有记下 version_match=false"
  mkdir -p "$T/shadow/flagmemory"; : > "$T/shadow/flagmemory/__init__.py"
  out="$(run_prov "$L/container" "$EXPECTED" "$T/shadow")"
  check "STAGES False False False" "$out" "C/搜索路径上有一个能遮蔽 flagmemory 的目录 ⇒ 两阶段都不通过"
  python3 - "$L/container/imports.json" "$T/shadow" <<'PY' && ok "C/遮蔽目录被如实列进 shadow_paths" || bad "C/shadow_paths 没有列出遮蔽目录"
import json
import os
import sys

d = json.load(open(sys.argv[1]))
want = os.path.realpath(sys.argv[2])
assert all(d[s]["shadow_paths"] == [want] for s in d), d
print("C-SHADOW-OK")
PY
  out="$(SAFE=0 run_prov "$L/container" "$EXPECTED")"
  check "STAGES False False False" "$out" "C/安全路径标志没打开（不设 PYTHONSAFEPATH）⇒ 两阶段都不通过"
  grep -q '"safe_path": false' "$L/container/imports.json" && ok "C/安全路径标志如实记为 false" || bad "C/safe_path 没有如实记 false"
  out="$(SAFE=zero run_prov "$L/container" "$EXPECTED")"
  check "STAGES True True True" "$out" "C/PYTHONSAFEPATH 写成 0 仍然是打开（该变量非空即开；正式脚本写的是 1）"
  mkdir -p "$T/n4"
  out="$(PROV_PY=python3 run_prov "$T/n4" "$EXPECTED")"
  grep -q '"error": "PackageNotFoundError' "$T/n4/imports.json" \
    && ok "C/三个包都没装（宿主 python）⇒ 记下 PackageNotFoundError、整体不通过（$out）" \
    || bad "C/没装包的情况没有按预期记录：$out；$(head -c 400 "$T/n4/imports.json")"
  cp "$T/imports-positive.json" "$L/container/imports.json"   # D 节用通过的那份
fi

echo "== D 请求腿 + 汇总（mock OpenAI 接口；响应是假的）"
W="$T/work"; L="$T/logdir"; mkdir -p "$W" "$L/container"
cp -r "$SCRIPTS/requests" "$W/requests"
rm -f "$T/portC.txt" "$T/mock-paths.txt"
# mock 只认 /v1/completions 与 /v1/chat/completions，其余路径照真实 vLLM 回 404（2026-12-10 真机首跑时
# chat 被拼成 /v1/chat 而 404，旧 mock 对任意路径都应答，没拦住）；命中的路径逐条记进 mock-paths.txt
python3 - "$T/portC.txt" "$T/mock-paths.txt" > "$T/mock.log" 2>&1 <<'PY' &
import json, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

free = socket.socket(); free.bind(("127.0.0.1", 0)); port = free.getsockname()[1]; free.close()
open(sys.argv[1], "w").write(str(port))

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _reply(self, code, out):
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_POST(self):
        with open(sys.argv[2], "a") as f:
            f.write(self.path + "\n")
        n = int(self.headers["Content-Length"])
        body = json.loads(self.rfile.read(n)) if n else {}
        if self.path == "/v1/completions":
            text = " Paris, the capital of France." if "France" in body["prompt"] else "The passage is about the history of telescopes."
            choice = {"text": text, "finish_reason": "stop", "index": 0}
            n_in = max(1, len(body["prompt"]) // 4)
        elif self.path == "/v1/chat/completions":
            q = body["messages"][-1]["content"]
            choice = {"message": {"role": "assistant", "content": "Tokyo" if "Japan" in q else "5"},
                      "finish_reason": "stop", "index": 0}
            n_in = 20
        else:
            self._reply(404, b'{"detail":"Not Found"}'); return
        out = json.dumps({"id": "mock", "object": "chat.completion", "model": body["model"], "choices": [choice],
                          "usage": {"prompt_tokens": n_in, "completion_tokens": 7, "total_tokens": n_in + 7}}).encode()
        self._reply(200, out)

srv = HTTPServer(("127.0.0.1", port), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(60)
PY
MOCK_PID=$!
for _ in $(seq 1 50); do [ -s "$T/portC.txt" ] && break; sleep 0.2; done
bash "$SCRIPTS/e2e_requests.sh" "$W" "127.0.0.1:$(cat "$T/portC.txt")" 30 > "$L/requests.log" 2>&1
check 0 "$?" "D/e2e_requests.sh 对 mock 全部 200"
[ "$(ls "$W/responses" | wc -l)" = 7 ] && ok "D/7 份原始响应落盘" || bad "D/响应文件数不是 7"
check "$(printf '/v1/chat/completions\n/v1/chat/completions\n/v1/completions\n/v1/completions\n/v1/completions\n/v1/completions\n/v1/completions')" \
  "$(sort "$T/mock-paths.txt")" "D/mock 实际被调用的路径（chat 必须是 /v1/chat/completions，不能是 /v1/chat）"
check "$(cd "$W/requests" && ls *.json | grep -v '^expectations.json$' | sed 's/$/.response.json/' | sort)" \
  "$(ls "$W/responses" | sort)" "D/响应文件名 = 请求体文件名.response.json"
kill "$MOCK_PID" 2>/dev/null; wait "$MOCK_PID" 2>/dev/null
mv "$W/responses" "$L/container/responses"
cat > "$L/container/vllm_serve.log" <<'EOF'
INFO 12-08 09:00:01 [llm_engine.py:000] non-default args: {'kv_transfer_config': KVTransferConfig(kv_connector='NpuSimpleCPUOffloadConnector', kv_role='kv_both', kv_connector_module_path='flagmemory.tiering.offload.npu', kv_connector_extra_config={'cpu_bytes_to_use': 8589934592}), 'enable_prefix_caching': True}
INFO 12-08 09:00:02 [factory.py:64] Creating v1 connector with name: NpuSimpleCPUOffloadConnector and engine_id: abc-0
INFO 12-08 09:00:02 [simple_cpu_offload_connector.py:89] SimpleCPUOffloadConnector: role=SCHEDULER, per_rank=8.00 GB, world_size=1, mode=eager
INFO 12-08 09:00:10 [gpu_model_runner.py:000] Available KV cache memory: 52.10 GiB
(EP0_PID123) INFO 12-08 09:00:11 [factory.py:64] Creating v1 connector with name: NpuSimpleCPUOffloadConnector and engine_id: abc-0
(EP0_PID123) INFO 12-08 09:00:12 [npu_worker.py:161] NpuSimpleCPUOffloadWorker: 56 unique GPU KV tensors, allocating 18724 CPU blocks (7.99 GB), per-layer page 0.44 MiB
(EP0_PID123) INFO 12-08 09:00:12 [npu_worker.py:179] NpuSimpleCPUOffloadWorker: host memory mode: pinned
EOF
printf '=========== 统一推理服务启动 开始 X ===========\n  ✅ 服务就绪 t=30s\n' > "$L/container/serve_standard.log"
printf 'swap done pid=123 handler=NpuSimpleCPUOffloadWorker\n' > "$L/w2_marker_swap.txt"
printf 'register entered pid=124 n_entries=28\ndedup done n_unique=56 total_bpb=458752 cpu_blocks=18724\nbackend init done pin_modes=[pinned]\nregister COMPLETED\n' > "$L/w2_marker_register.txt"
printf 'cpu_lookup req=a gpu_hit=0 req_hashes=40 -> ext=0 async=False\nmeta store_ev=0 n_store=3 (sampled)\nworker_meta received completed_store={0: 1}\ncpu_lookup req=b gpu_hit=512 req_hashes=4 -> ext=0 async=False\n' > "$L/w2_marker_diag.txt"
printf '1700000000.000 store n_blocks=4 event=0\n1700000001.500 store n_blocks=1 event=1\n1700000002.500 load n_blocks=2 event=2\n' > "$L/w2_marker_transfers.txt"
printf 'someone\tUp 15 hours\timg\n' > "$L/docker-ps-after.txt"
printf '8\t0\t2500\t0\t\n' > "$L/die-table-after.txt"
cp "$T/outA.txt" "$L/run.log"
IMAGE_REF="$(python3 -c 'import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))["image"]["ref"])' "$FAKE/dev/images/ascend-infer-vllm/v2/env/v0/env.baseline.yaml")"
IMAGE_ID="$(cat "$T/image.id")"
IMAGE_PACKAGES='{"flagos-device-context": "0.4.0", "flagmemory": "0.3.0", "flagrt-framework-adapter": "0.4.0"}'
printf '%s\t%s\n' case x started_at "2026-12-08T09:00:00+08:00" host fake log_dir "$L" \
  runtime_team_head 0000000000000000000000000000000000000000 runtime_team_branch x/y case_dir_uncommitted_files 1 \
  container flagrt-infer-v2-env-v0-910c die 8 image_ref "$IMAGE_REF" image_id "$IMAGE_ID" \
  env_dir dev/images/ascend-infer-vllm/v2/env/v0 image_packages "$IMAGE_PACKAGES" \
  dies_total 16 dies_busy 0 card_containers 1 card_container_names someone \
  die_mapped_by "" privileged_card_container_names "" die_open_probe true die_open_probe_rc 0 \
  kv_transfer_config "$KV" connector_log_hook true \
  serve_standard_sha256 deadbeef model_name Qwen2.5-1.5B model_num_hidden_layers 28 \
  env_up_strict true acl_init_probe true connector_import_probe true service_launch true service_ready true \
  container_removed true leftover_pids 0 leftover_probe_containers 0 die_procs_after 0 \
  ended_at "2026-12-08T09:05:00+08:00" > "$L/facts.tsv"
python3 "$SCRIPTS/make_summary.py" "$L" "$T/summary.json" "$T/excerpt.txt" > "$T/ms.out" 2>&1
check 0 "$?" "D/make_summary.py 退出码"
grep -qx $'RESULT\tPASS' "$T/ms.out" && ok "D/合成的全通过日志目录 ⇒ RESULT PASS" || { bad "D/RESULT 不是 PASS"; cat "$T/ms.out"; }
cmp -s "$L/container/imports.json" "$T/imports.json" && ok "D/加载证据被原样放到 summary.json 旁边（evidence/imports.json）" \
  || bad "D/summary.json 旁边没有原样复制 imports.json"
python3 - "$T/summary.json" "$L" "$IMAGE_REF" "$IMAGE_ID" <<'PY'
import json
import os
import sys

d = json.load(open(sys.argv[1]))
c = d["criteria"]
assert list(c) == ["env_up_strict", "acl_init_probe", "connector_import_probe", "service_ready", "cp1_worker_registered",
                   "cp2_host_memory_mode_logged", "request_completed", "request_content_sane", "teardown_clean"], list(c)
assert all(v is True for v in c.values()), c
assert d["import_location_pass"] is True and set(d["import_provenance"]) == {"before_collection", "before_tests"}
assert d["gate"]["die_open_probe"] is True and d["gate"]["die_open_probe_rc"] == 0 and d["gate"]["die_mapped_by"] == []
assert d["gate"]["privileged_card_container_names"] == [] and d["gate"]["card_container_names"] == ["someone"]
assert d["image"] == {"ref": sys.argv[3], "id": sys.argv[4]}, d["image"]
assert d["env"] == {"dir": "dev/images/ascend-infer-vllm/v2/env/v0", "container": "flagrt-infer-v2-env-v0-910c"}, d["env"]
assert json.loads(d["kv_transfer_config"])["kv_role"] == "kv_both"
assert d["image_packages"] == {"flagos-device-context": "0.4.0", "flagmemory": "0.3.0", "flagrt-framework-adapter": "0.4.0"}
assert d["flagmemory"] == {"connector_module": "flagmemory.tiering.offload.npu", "distribution_version": "0.3.0",
                           "module_file": d["import_provenance"]["before_tests"]["packages"]["flagmemory"]["__file__"]}, d["flagmemory"]
assert "commit" not in d["flagmemory"] and "kv_transfer_config_runbook" not in d and "runbook_kv_transfer_config_form" not in d
assert d["teardown"]["leftover_probe_containers"] == 0
cp = d["checkpoints"]
assert cp["cp1_unique_gpu_kv_tensors"] == 56 and cp["cp1_cpu_blocks"] == 18724 and cp["cp2_host_memory_mode"] == "pinned", cp
assert cp["factory_create_line_count"] == 2 and len(d["requests"]) == 7, (cp, len(d["requests"]))
assert cp["server_args_kv_transfer"] == {"kv_connector": "NpuSimpleCPUOffloadConnector", "kv_role": "kv_both",
                                         "kv_connector_module_path": "flagmemory.tiering.offload.npu"}, cp["server_args_kv_transfer"]
assert all(r["ok"] and r["content_ok"] is not False for r in d["requests"])
m = d["observational_connector_markers"]
assert isinstance(m["swap_marker"], str)
assert m["dma_store"] == {"batches": 2, "blocks_total": 5, "blocks_per_batch_max": 4,
                          "first_line": "1700000000.000 store n_blocks=4 event=0"}, m["dma_store"]
assert m["dma_load"]["batches"] == 1 and m["dma_load"]["blocks_total"] == 2, m["dma_load"]
assert m["worker_meta_completed_store_blocks_total"] == 1 and m["diag_cpu_lookup_gpu_hit_max"] == 512, m
assert d["connector_log_sink"] == "harness-sitecustomize-hook", d["connector_log_sink"]
assert sorted(r["endpoint"] for r in d["requests"]) == ["/v1/chat/completions"] * 2 + ["/v1/completions"] * 5
assert all(r["response_file"] == f"container/responses/{r['request_file']}.response.json" for r in d["requests"])
assert all(os.path.isfile(os.path.join(sys.argv[2], r["response_file"])) for r in d["requests"])
print("D-SUMMARY-OK")
PY
[ "$?" = 0 ] && ok "D/summary.json 判据九项全 true、固化形态取证并入、检查点与请求解析正确" || bad "D/summary.json 内容不符：$(cat "$T/ms.out")"
grep -q "NpuSimpleCPUOffloadWorker: 56 unique GPU KV tensors" "$T/excerpt.txt" && grep -q "## 收尾后机器状态" "$T/excerpt.txt" \
  && grep -q "## 下发的 kv-transfer-config" "$T/excerpt.txt" && grep -q "## 固化形态取证" "$T/excerpt.txt" \
  && grep -q "^- import_location_pass: true" "$T/excerpt.txt" \
  && ok "D/checkpoint-excerpt.txt 含检查点 1 原文、下发串、固化形态取证、收尾状态" || bad "D/excerpt 内容不符"
grep -q "RUNBOOK 形态" "$T/excerpt.txt" && bad "D/excerpt 还在输出「RUNBOOK 形态」（运行时已不读组件仓）" \
  || ok "D/excerpt 不再输出 RUNBOOK 形态"
# 缺加载证据 ⇒ FAIL：九项判据仍全 true，但结果不能是 PASS
mv "$L/container/imports.json" "$T/imports.keep"
python3 "$SCRIPTS/make_summary.py" "$L" "$T/sum-noimp.json" "$T/ex-noimp.txt" > "$T/ms-noimp.out" 2>&1
grep -qx $'RESULT\tFAIL' "$T/ms-noimp.out" && python3 -c "
import json, sys
d = json.load(open(sys.argv[1]))
assert all(v is True for v in d['criteria'].values()) and d['import_location_pass'] is False and d['result'] == 'FAIL', d
" "$T/sum-noimp.json" && ok "D/缺加载证据 ⇒ RESULT FAIL（九项判据仍全 true，import_location_pass=false）" \
  || { bad "D/缺加载证据时没有判 FAIL"; cat "$T/ms-noimp.out"; }
# 加载证据里用例执行前那一阶段不通过 ⇒ FAIL
python3 - "$T/imports.keep" "$L/container/imports.json" <<'PY'
import json
import sys

d = json.load(open(sys.argv[1]))
d["before_tests"]["pass"] = False
json.dump(d, open(sys.argv[2], "w"))
PY
python3 "$SCRIPTS/make_summary.py" "$L" "$T/sum-badimp.json" "$T/ex-badimp.txt" > "$T/ms-badimp.out" 2>&1
grep -qx $'RESULT\tFAIL' "$T/ms-badimp.out" && ok "D/加载证据有用例执行前那一阶段不通过 ⇒ RESULT FAIL" \
  || { bad "D/加载证据不通过时没有判 FAIL"; cat "$T/ms-badimp.out"; }
cp "$T/imports.keep" "$L/container/imports.json"
# 检查点 4 的逐条口径（make_summary.py 的 request_sane）：content_ok=false（回答没命中 expect_contains）只记录、
# 不判 FAIL；finish_reason 不合法 / HTTP 非 200 / completion_tokens=0 才判 FAIL。每个用例从原始 requests.log
# 出发改写末条 REQUESTS_JSON，再跑 make_summary.py，核对 result、两条请求判据与逐条 content_ok 的记录值。
cp "$L/requests.log" "$T/requests.log.orig"
read -r REQ_N FALSES < <(python3 - "$T/requests.log.orig" <<'PY'   # 末条 REQUESTS_JSON 里的请求条数；全部 content_ok=false 时的记录值
import json
import sys

lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
i = max(i for i, ln in enumerate(lines) if ln.startswith("REQUESTS_JSON::"))
n = len(json.loads(lines[i][len("REQUESTS_JSON::"):]))
print(n, json.dumps([False] * n))
PY
)
req_case() {  # $1=标签  $2=说明  $3=期望（JSON：result / criteria 里要核对的项 / content_ok 逐条记录值）  其余=改写步骤
  local label="$1" desc="$2" want="$3" mut_rc rc; shift 3
  python3 - "$T/requests.log.orig" "$L/requests.log" "$@" <<'PY'
import json
import sys

src, dst, steps = sys.argv[1], sys.argv[2], sys.argv[3:]
lines = open(src, encoding="utf-8").read().splitlines()
i = max(i for i, ln in enumerate(lines) if ln.startswith("REQUESTS_JSON::"))
reqs = json.loads(lines[i][len("REQUESTS_JSON::"):])
for step in steps:   # <all|条数N>:<字段>=<JSON 值>：按顺序套到全部（或前 N 条）请求上
    head, _, assign = step.partition(":")
    key, _, value = assign.partition("=")
    for r in (reqs if head == "all" else reqs[:int(head)]):
        r[key] = json.loads(value)
lines[i] = "REQUESTS_JSON::" + json.dumps(reqs, ensure_ascii=False)
open(dst, "w", encoding="utf-8").write("\n".join(lines) + "\n")
PY
  mut_rc=$?
  python3 "$SCRIPTS/make_summary.py" "$L" "$T/sumD-$label.json" "$T/exD-$label.txt" > "$T/msD-$label.out" 2>&1
  python3 - "$T/sumD-$label.json" "$want" <<'PY'
import json
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
want = json.loads(sys.argv[2])
assert d["result"] == want["result"], (d["result"], d["criteria"])
for key, val in want["criteria"].items():
    assert d["criteria"][key] is val, (key, d["criteria"][key], val)
got = [r["content_ok"] for r in d["requests"]]
assert got == want["content_ok"], got
PY
  rc=$?
  [ "$mut_rc:$rc" = 0:0 ] && ok "D/$label：$desc" || { bad "D/$label 不符（改写 rc=$mut_rc，核对 rc=$rc）：$desc"; cat "$T/msD-$label.out"; }
}
req_case content-miss "$REQ_N 条 content_ok 全为 false ⇒ RESULT 仍 PASS，两条请求判据都 true，content_ok 照实记 false" \
  "{\"result\": \"PASS\", \"criteria\": {\"request_completed\": true, \"request_content_sane\": true}, \"content_ok\": $FALSES}" \
  'all:content_ok=false'
[ "$(grep -c 'content_ok=False' "$T/exD-content-miss.txt")" = "$REQ_N" ] \
  && ok "D/content-miss 的截选在请求摘要里逐条照实写 content_ok=False（$REQ_N 条）" || bad "D/content-miss 的截选没有照实写 content_ok=False"
req_case finish-abort "1 条 finish_reason=abort ⇒ request_content_sane=false、RESULT FAIL（request_completed 仍 true）" \
  "{\"result\": \"FAIL\", \"criteria\": {\"request_completed\": true, \"request_content_sane\": false}, \"content_ok\": $FALSES}" \
  'all:content_ok=false' '1:finish_reason="abort"'
req_case http-500 "1 条 HTTP 500（ok=false、error 非空）⇒ 两条请求判据都 false、RESULT FAIL" \
  "{\"result\": \"FAIL\", \"criteria\": {\"request_completed\": false, \"request_content_sane\": false}, \"content_ok\": $FALSES}" \
  'all:content_ok=false' '1:http_code=500' '1:ok=false' '1:error="HTTPError 500"'
req_case tokens-zero "1 条 completion_tokens=0（ok=false）⇒ 两条请求判据都 false、RESULT FAIL" \
  "{\"result\": \"FAIL\", \"criteria\": {\"request_completed\": false, \"request_content_sane\": false}, \"content_ok\": $FALSES}" \
  'all:content_ok=false' '1:completion_tokens=0' '1:ok=false'
cp "$T/requests.log.orig" "$L/requests.log"   # 还原，后面的用例从原始请求记录出发
# 反向：缺检查点 1 的日志 ⇒ FAIL，而不是 PASS
sed -i "/unique GPU KV tensors/d" "$L/container/vllm_serve.log"
python3 "$SCRIPTS/make_summary.py" "$L" "$T/summary2.json" "$T/excerpt2.txt" > "$T/ms2.out" 2>&1
grep -qx $'RESULT\tFAIL' "$T/ms2.out" && ok "D/日志里没有检查点 1 那一行 ⇒ RESULT FAIL" || { bad "D/缺检查点 1 时没有判 FAIL"; cat "$T/ms2.out"; }
grep -q "⚠ 检查点 1/2 的日志行缺失，但 connector marker 显示 worker 侧注册已完成" "$T/excerpt2.txt" \
  && ok "D/缺日志行而 marker 显示注册完成时，截选里给出原因说明" || bad "D/excerpt2 缺少日志行缺失的说明"
[ "$EVIDENCE_BEFORE" = "$(ls -la --time-style=+%s "$CASE/evidence" 2>&1)" ] \
  && ok "自测全程没有改动 evidence/" || bad "自测改动了 evidence/"
