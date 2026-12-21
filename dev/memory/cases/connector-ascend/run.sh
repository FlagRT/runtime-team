#!/usr/bin/env bash
# 验收样例 · connector-ascend —— FlagMemory npu KV connector 真卡「字节级搬运」单入口 runner（宿主侧）。
#
# 【环境引用方式】不自建运行环境目录，直接使用现行环境目录
#   dev/images/ascend-infer-vllm/v2/env/v0
# （ENV-SPEC §3.2：直接引用最简）。该环境零挂载：FlagMemory（显存池管理器）连同设备执行上下文、
#   框架接入都由镜像内 site-packages 的发行包提供，容器内不把任何宿主组件目录放进 Python 搜索路径。
#   探针脚本与取证模块经 docker cp 送进容器（/tmp/flagrt-case），不改环境目录任何文件。
#
# 【与 connector-kunlunxin 的差异（2026-11-24 定）】那个样例测的其实是新 manager 的芯片接线/
#   端到端真卡用例（tests/tiering/ 三件），对 offload connector 本身只验证了"能不能 import"。
#   本样例直接驱动 offload/npu/npu_copy_backend.py 的 NpuDmaCopyBackend，做 npu/RUNBOOK.md
#   「六判据」里此前只有一次性手工记录、没有可重复脚本的那三条：③D2H 字节级逐字一致 /
#   ④H2D 换入后新旧块号分叉在场 / ⑥destroy 双形态。①工厂懒加载②锁页实测仍由既有
#   test_offload_realcard.py -k npu 覆盖，不在本样例重复。
#
# 【单入口】幂等，可重复执行。流程 =
#   0) 前置核对：两条并列判定，都针对所选 die（npu-smi 读数与整机容器清单照常打印并落盘，
#      不单独作为失败判据）：
#      a. 所选 die 没有被别的在跑容器映射（逐个容器查设备映射；特权容器视为可能触及全部设备，
#         单独列出并判定）；
#      b. 所选 die 能被实际打开（单 die 探针容器：打开设备节点成功且设备枚举数为 1）。
#      零显存占用加零计算进程不等于可打开，b 不许省略、不许用显存和进程数替代。
#   1) 镜像自证：docker image inspect 的 id 与 env 基线 image.id 逐字一致，不一致退出 2
#   2) up.sh <env> --strict（镜像 id 核对），等容器 healthy
#   3) 容器内跑 scripts/npu_offload_byte_probe.py（独立进程，直接驱动 copy backend，不经
#      vLLM 服务、不受调度策略影响）。判据执行前做固化形态取证（scripts/baked_provenance.py）：
#      三个固化包须来自镜像内 site-packages，不通过即不执行判据、结果 FAIL
#   4) 产出机器可判结果 evidence/summary.json 与加载证据 evidence/imports.json
#      （scripts/make_summary.py）
#   5) 收尾（无论成败）：环境容器 down、本方探针容器清除、复核无残留、npu-smi 收尾读数
#
# 【外部依赖声明】（基线文件之外）
#   - 一张可选 die（INFER_DIE 必填，无缺省）。本样例与模型文件无关，不需要 FLAGRT_MODELS_DIR；
#     运行环境必填的模型目录挂载点用本样例的 evidence 目录只读占位
#   - 机器：910c-11（昇腾 910C）
#
# 【自判定】退出码 0 = 全部通过；1 = 有失败（判据未过、固化形态取证未过或收尾有残留）；
#   2 = 环境不满足。末尾输出判定行 overall: PASS / FAIL。
#
# 用法（仓根执行）：
#   INFER_DIE=<die> bash dev/memory/cases/connector-ascend/run.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../../.." && pwd)"
ENV_DIR="$ROOT/dev/images/ascend-infer-vllm/v2/env/v0"
CONTAINER=flagrt-infer-v2-env-v0-910c
TS="$(date +%Y%m%d-%H%M%S)"
LOG_DIR="${CONNECTOR_CASE_LOG_DIR:-/tmp/connector-ascend-$TS}"
CASE_EVIDENCE="$HERE/evidence"
CASE_CTN_DIR=/tmp/flagrt-case              # 容器内：探针与取证模块的落点（docker cp 送入）
EVID_CTN_DIR=/tmp/flagrt-case-evidence     # 容器内：加载证据 imports.json 的落点
PROBE_TIMEOUT="${CONNECTOR_PROBE_TIMEOUT:-180}"
PROBE_LABEL="io.flagrt.device-probe=$LOG_DIR"
RC_ENV=0; RC_PROBE=0; RC_SUMMARY=0; STARTED=0
# 门禁第 2 条的探针（与训练腿样例 lib/ascend_preflight.py 同一段）：打开设备节点，再数设备。
DEVICE_PROBE='
import errno
import os
import sys

node = sys.argv[1]
try:
    os.close(os.open(node, os.O_RDWR))
except OSError as exc:
    sys.exit(f"open {node}: {errno.errorcode.get(exc.errno, exc.errno)} ({exc.strerror})")
print(f"open {node}: OK (O_RDWR)", flush=True)
import torch_npu
count = torch_npu.npu.device_count()
print(f"device_count={count}")
sys.exit(0 if count == 1 else 1)
'

die_usage() { echo "usage: INFER_DIE=<die> bash $HERE/run.sh" >&2; exit 2; }
[ -n "${INFER_DIE:-}" ] || die_usage
cd "$ROOT"
mkdir -p "$LOG_DIR" "$CASE_EVIDENCE"
exec > >(tee -a "$LOG_DIR/run.log") 2>&1
echo "== connector-ascend $(date -Is) die=${INFER_DIE} log=$LOG_DIR"

# 门禁第 1 条的查法：与所选 die 冲突的在跑容器，每行「名字<TAB>privileged|mapped<TAB>设备映射清单」。
# 特权容器视为可能触及全部设备；非特权容器看是否映射了 /dev/davinci<die>。无冲突时无输出。
die_conflicts() {
  docker ps -q | xargs -r docker inspect \
    -f '{{printf "%s\t%v\t" .Name .HostConfig.Privileged}}{{range .HostConfig.Devices}}{{.PathOnHost}} {{end}}' 2>/dev/null \
  | awk -F'\t' -v die="/dev/davinci$1" '$2 == "true" || index(" " $3 " ", " " die " ") {
      n = $1; sub(/^\//, "", n)
      printf "%s\t%s\t%s\n", n, ($2 == "true" ? "privileged" : "mapped"), $3 }'
}

finish() {
  local rc=$? probe left
  trap - EXIT
  set +e
  echo "== 收尾 $(date -Is)（无论成败：环境容器 down → 探针容器清除 → 复核 → npu-smi 收尾读数）"
  if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    if [ "$STARTED" = 1 ]; then
      INFER_DIE="$INFER_DIE" FLAGRT_MODELS_DIR="$MODELS_DIR" docker compose -f "$ENV_DIR/docker-compose.yml" down
    else
      echo "[INFO] 容器 $CONTAINER 不是本次运行创建的，不动它"
    fi
  fi
  for probe in $(docker ps -aq --filter "label=$PROBE_LABEL"); do
    docker rm -f "$probe" >/dev/null 2>&1 && echo "[INFO] 已清除本次运行遗留的探针容器 $probe"
  done
  if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    echo "[FAIL] 容器 $CONTAINER 仍在（compose down 没删掉）"; [ "$rc" = 0 ] && rc=1
  else
    echo "[INFO] 容器 $CONTAINER 已不存在（docker ps -a）"
  fi
  left="$(docker ps -aq --filter "label=$PROBE_LABEL" | wc -l)"
  if [ "$left" = 0 ]; then echo "[INFO] 本次运行的探针容器无残留"
  else echo "[FAIL] 仍有 $left 个探针容器残留"; [ "$rc" = 0 ] && rc=1; fi
  npu-smi info > "$LOG_DIR/npu-smi-after.txt" 2>&1
  awk -v d="$INFER_DIE" '
    $1 == "|" && $3 == d && $4 == "|" && $5 ~ /:/ { print "  收尾后 die " d " 读数：" $0 }
    /Process id/ { p = 1 }
    p && /^\| +[0-9]+ +[0-9]+ +\| +[0-9]+ +\|/ { print "  收尾后设备进程表：" $0; r = 1 }
    END { if (!r) print "  收尾后设备进程表：无条目" }' "$LOG_DIR/npu-smi-after.txt"
  echo "rc: exit=$rc env=$RC_ENV probe=$RC_PROBE summary=$RC_SUMMARY  完整日志: $LOG_DIR"
  if [ "$rc" = 0 ]; then echo "overall: PASS"; else echo "overall: FAIL"; fi
  sleep 1   # 让 tee 把最后几行落盘
  exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# ---- 0) 前置核对 ----
npu-smi info > "$LOG_DIR/npu-smi-before.txt" 2>&1 || { echo "[FAIL] npu-smi 不可用"; exit 2; }
echo "[INFO] npu-smi 各 die 占用（设备门禁以映射和实际开卡为准）："
cat "$LOG_DIR/npu-smi-before.txt"
docker ps --format '{{.Names}}\t{{.Status}}\t{{.Image}}' > "$LOG_DIR/docker-ps-before.txt" 2>&1 || true
if [ -s "$LOG_DIR/docker-ps-before.txt" ]; then
  echo "[INFO] 机器上在跑的容器（整机清单，只记录、不单独作判据；设备映射见 container-device-map-before.txt）："
  sed 's/^/  /' "$LOG_DIR/docker-ps-before.txt"
else
  echo "[INFO] 机器上没有在跑的容器"
fi
docker ps -q | xargs -r docker inspect \
  -f '{{printf "%s\t%v\t" .Name .HostConfig.Privileged}}{{range .HostConfig.Devices}}{{.PathOnHost}} {{end}}' \
  > "$LOG_DIR/container-device-map-before.txt" 2>&1 || true

# 0a) 门禁第 1 条：所选 die 未被别的在跑容器映射（只看带卡容器；不带卡的容器不拦）
CONFLICTS="$(die_conflicts "$INFER_DIE")" || { echo "[FAIL] 无法核对设备映射"; exit 2; }
if [ -n "$CONFLICTS" ]; then
  echo "[FAIL] 门禁第 1 条未通过：所选 die=${INFER_DIE} 与别的在跑容器冲突（按单 die 判）："
  printf '%s\n' "$CONFLICTS" | awk -F'\t' '{ printf "  %s\t%s\t%s\n", $1, ($2 == "privileged" ? "[privileged]" : "mapped"), $3 }'
  echo "  ⇒ 标 [privileged] 的是特权容器，视为可能触及全部设备；其余是映射了 /dev/davinci${INFER_DIE} 的容器。不替别人让位。"
  echo "     （若列表里是本环境自己的残留容器 $CONTAINER，用 compose down 清掉再重跑。）"
  exit 2
fi
echo "[INFO] 门禁第 1 条通过：die=${INFER_DIE} 未被别的在跑容器映射"

# ---- 1) 镜像自证 ----
read_ref() { python3 -c "import yaml;print(yaml.safe_load(open('$ENV_DIR/env.baseline.yaml'))['image']['$1'])"; }
REF="$(read_ref ref)"; WANT_ID="$(read_ref id)"
if [ -z "$REF" ] || [ -z "$WANT_ID" ]; then echo "[FAIL] 基线 image.ref/id 读取为空"; exit 2; fi
GOT_ID="$(docker image inspect "$REF" --format '{{.Id}}' 2>/dev/null || true)"
echo "[INFO] 镜像自证: ref=$REF"; echo "[INFO] 基线 id=$WANT_ID"; echo "[INFO] 本地 id=$GOT_ID"
if [ -z "$GOT_ID" ] || [ "$GOT_ID" != "$WANT_ID" ]; then echo "[FAIL] 镜像 id 与 env 基线不一致"; exit 2; fi
echo "[PASS] 镜像 id 与 env 基线一致"
# 固化包预期版本：取镜像基线 baked_packages，交给容器内取证模块核对
BAKED_VERSIONS="$(python3 - "$ENV_DIR" <<'PY'
import json
from pathlib import Path
import sys
import yaml

env_dir = Path(sys.argv[1])
env = yaml.safe_load((env_dir / "env.baseline.yaml").read_text())
image = yaml.safe_load((env_dir / env["image"]["baseline"]).read_text())
print(json.dumps({pkg["name"]: pkg["version"] for pkg in image["baked_packages"]}))
PY
)"

# ---- 0b) 门禁第 2 条：所选 die 开卡实测（单 die 探针容器，即起即删）----
PROBE_LOG="$LOG_DIR/device-probe-die-${INFER_DIE}.log"
timeout -s KILL "$PROBE_TIMEOUT" docker run --rm --pull=never --runtime=runc --network=host \
  --label "$PROBE_LABEL" --entrypoint python3 \
  --volume /usr/local/Ascend/driver:/usr/local/Ascend/driver:ro \
  --device "/dev/davinci${INFER_DIE}" --device /dev/davinci_manager --device /dev/devmm_svm --device /dev/hisi_hdc \
  "$GOT_ID" -c "$DEVICE_PROBE" "/dev/davinci${INFER_DIE}" > "$PROBE_LOG" 2>&1
RC_OPEN=$?
cat "$PROBE_LOG"
if [ "$RC_OPEN" = 0 ] && grep -qx "open /dev/davinci${INFER_DIE}: OK (O_RDWR)" "$PROBE_LOG" \
   && grep -qx "device_count=1" "$PROBE_LOG"; then
  echo "[PASS] 门禁第 2 条通过：die=${INFER_DIE} 设备节点可打开、设备枚举数为 1"
else
  echo "[FAIL] 门禁第 2 条未通过：die=${INFER_DIE} 开卡实测 rc=$RC_OPEN（探针输出原文见上）"
  exit 2
fi

# ---- 2) 起环境（本样例不需要模型，给个占位目录即可满足 FLAGRT_MODELS_DIR 挂载点）----
MODELS_DIR="${FLAGRT_MODELS_DIR:-$ROOT/dev/memory/cases/connector-ascend/evidence}"
if ! EXISTING="$(docker ps -a --filter "name=^/${CONTAINER}$" --format '{{.Names}}')" || [ -n "$EXISTING" ]; then
  echo "[FAIL] 无法确认环境容器名可用：$CONTAINER"
  exit 2
fi
STARTED=1
if ! INFER_DIE="$INFER_DIE" FLAGRT_MODELS_DIR="$MODELS_DIR" bash "$ROOT/dev/lib/up.sh" "$ENV_DIR" --strict; then
  echo "[FAIL] up.sh --strict 未通过"
  RC_ENV=2
fi

if [ "$RC_ENV" = 0 ]; then
  for _ in $(seq 1 30); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null)" = healthy ] && break
    sleep 2
  done
  HEALTH="$(docker inspect -f '{{.State.Status}}/{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null)"
  docker inspect "$CONTAINER" > "$LOG_DIR/container-inspect.json" 2>&1 || true
  docker inspect --format '{{range .Mounts}}{{println .Destination .RW}}{{end}}' "$CONTAINER" 2>/dev/null | tee "$LOG_DIR/mounts.txt"
  docker inspect -f '[INFO] 容器 {{.Name}} 启动于 {{.State.StartedAt}}，映射设备：{{range .HostConfig.Devices}}{{.PathOnHost}} {{end}}' "$CONTAINER"
  case "$HEALTH" in
    running/healthy) echo "[INFO] 容器状态 $HEALTH" ;;
    *) echo "[FAIL] 容器未进入 running/healthy（实际 $HEALTH）"; RC_ENV=2 ;;
  esac
fi

if [ "$RC_ENV" = 0 ]; then
  # ---- 3) 容器内跑字节级探针（脚本与取证模块 docker cp 送入；取证模块目录放 PYTHONPATH 首位）----
  docker exec "$CONTAINER" mkdir -p "$CASE_CTN_DIR"
  docker cp "$HERE/scripts/npu_offload_byte_probe.py" "$CONTAINER:$CASE_CTN_DIR/npu_offload_byte_probe.py"
  docker cp "$HERE/scripts/baked_provenance.py" "$CONTAINER:$CASE_CTN_DIR/baked_provenance.py"
  if docker exec -e PYTHONSAFEPATH=1 -e "FLAGRT_CASE_DIR=$CASE_CTN_DIR" -e "FLAGRT_CASE_EVIDENCE_DIR=$EVID_CTN_DIR" \
       -e "FLAGRT_BAKED_VERSIONS=$BAKED_VERSIONS" "$CONTAINER" bash -c \
       'export PYTHONPATH="$FLAGRT_CASE_DIR${PYTHONPATH:+:$PYTHONPATH}"; exec python3 "$FLAGRT_CASE_DIR/npu_offload_byte_probe.py"' \
       > "$LOG_DIR/probe.log" 2>&1; then
    RC_PROBE=0
  else
    RC_PROBE=1
  fi
  cat "$LOG_DIR/probe.log"

  docker cp "$CONTAINER:$EVID_CTN_DIR/imports.json" "$LOG_DIR/imports.json" 2>/dev/null \
    || echo "[WARN] 容器内没有加载证据 imports.json（探针在取证阶段之前即退出，或拷出失败）"

  # ---- 4) summary.json（从探针末行的 SUMMARY_JSON 取判据，并入加载证据、镜像与运行环境）----
  if python3 "$HERE/scripts/make_summary.py" "$LOG_DIR" "$ENV_DIR" "$INFER_DIE" "$CASE_EVIDENCE/summary.json"; then
    RC_SUMMARY=0
  else
    RC_SUMMARY=1
  fi
fi

# ---- 5) 收尾由 EXIT trap 的 finish 执行（环境容器 down、探针容器清除、复核）----
if [ "$RC_ENV" != 0 ]; then exit "$RC_ENV"; fi
[ "$RC_PROBE" = 0 ] && [ "$RC_SUMMARY" = 0 ]
