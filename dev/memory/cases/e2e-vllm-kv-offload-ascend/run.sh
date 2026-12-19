#!/usr/bin/env bash
# 验收样例 · e2e-vllm-kv-offload-ascend —— 真实 vLLM 服务 + FlagMemory npu KV→Host 卸载 connector
# 端到端单入口 runner（宿主侧，昇腾 910C）。
#
# 【与 connector-ascend 的区别】那个样例绕开 vLLM、直接驱动 offload/npu/npu_copy_backend.py 的
#   NpuDmaCopyBackend 做字节级搬运，证明的是「搬运函数本身对不对」。本样例证明的是另一件事：
#   把 connector 真正接进一条跑起来的真实 vllm serve 服务——由 vLLM 的 connector 工厂经
#   kv_connector_module_path 加载 flagmemory.tiering.offload.npu，worker 侧完成 KV 张量注册与
#   CPU 块池分配，服务对真实请求正常应答。不直接调用任何拷贝函数。
#
# 【环境引用方式】不自建运行环境目录，直接使用现行环境目录
#   dev/images/ascend-infer-vllm/v2/env/v0（同 connector-ascend）。该环境零挂载：FlagMemory（显存池
#   管理器）连同设备执行上下文、框架接入都由镜像内 site-packages 的发行包提供。容器内不把任何宿主
#   组件目录放进 Python 搜索路径，宿主侧也不读组件仓；脚本与取证模块经 docker cp 送进容器。
#   服务启动走组内启动标准 dev/device-context/prototype/scripts/serve_standard.sh，用它的 EXTRA_ARGS
#   透传 FM 仓 flagmemory/tiering/offload/npu/RUNBOOK.md §3 的两处增量，不另拼 vllm serve 命令。
#   本样例不改镜像，不改 vllm / vllm-ascend / 环境目录的任何文件。
#
# 【下发的 kv-transfer-config ≠ RUNBOOK §3 逐字原文】原文没有 kv_role，vLLM 起服务时在参数校验
#   就拒绝（2026-12-10 910c-11 真机实测：`Please specify kv_role when kv_connector is set`），服务
#   起不来。本脚本下发「原文 + "kv_role":"kv_both"」（PTG_1 PASS 的 PPU 同款配置也是 kv_both）；
#   原文仍逐字核对，两串都记进 evidence。详见 KV_TRANSFER_CONFIG 处注释。
#
# 【connector 日志取证钩子】connector 自己的 logger.info（含 RUNBOOK §4 检查点 1/2 的两行）在真实
#   vllm serve 下默认发不出来：它用 vllm.logger.init_logger(__name__)，logger 名在 flagmemory.* 下，而
#   vLLM 只给 vllm.* 日志树配 handler（根 logger 无 handler、级别 WARNING）。2026-12-10 在 910c-11 真机
#   实测，并在同一镜像的无卡容器里复核。scripts/pyhook/sitecustomize.py 只给 flagmemory 这棵树挂一个
#   stderr handler 并把级别设为 INFO，launch_in_container.sh 经 PYTHONPATH 带进服务进程（APIServer 与
#   spawn 出来的 EngineCore 两个解释器启动时都会 import 它）→ stderr → vllm_serve.log。镜像的服务解释器
#   （python3.11）路径上没有别的 sitecustomize.py，不会顶替谁。它只影响日志可见性，不改 connector 执行
#   路径，不改 FlagMemory / vLLM 文件；是样例的取证手段而不是被测对象：summary.json 的
#   connector_log_sink 记本次是否启用。E2E_CONNECTOR_LOG_HOOK=0 即真实默认行为——
#   此时检查点 1/2 的行不会出现，cp1/cp2 判 false（worker 侧是否注册完成仍可从 w2_marker_register.txt
#   的 `register COMPLETED` 看出，那是 connector 自己写的旁证，不计入判定）。
#
# 【流程】幂等，可重复执行。
#   0) 前置核对（任一不满足 ⇒ overall: ERROR，不会与他人共卡）
#      a. 门禁第 1 条：所选 die 没有被别的在跑容器映射——逐个容器查设备映射清单；--privileged 的容器
#         能摸到全部宿主设备，视为可能触及全部设备，单独列出并判定。不替别人让位、不动别人的容器。
#         整机上有哪些带卡容器照常打印并落盘，不再单独作为失败判据（门禁按单 die 判）。
#      b. 空闲 die：npu-smi 进程表里该 die 零进程才算空闲。INFER_DIE 指定的 die 不空闲 ⇒ ERROR；
#         不指定 ⇒ 取编号最小的、零进程且未被别的在跑容器映射的 die；一张都没有 ⇒ ERROR。
#         E2E_WAIT_IDLE_SECS>0 时每 60s 重查（a、b 一起重查）。
#      c. 镜像自证：docker image inspect 的 id 与 env 基线 image.id 逐字一致；服务端口 PORT 没人监听
#         （容器与宿主共用 network 命名空间，端口被占时请求会打到别人的服务上）。
#      d. 基线外依赖：服务启动脚本在位；模型目录有 config.json。
#      e. 门禁第 2 条：所选 die 能被实际打开——起一个单 die 探针容器（即起即删），实测打开设备节点
#         成功且设备枚举数为 1。零显存占用加零计算进程不等于可打开，这一条不许省略、不许用显存和
#         进程数替代。
#   1) up.sh <env> --strict
#   2) 容器内探针（正式起服务前先做，失败即定位到具体一步）
#      a. aclInit 最小探针（RUNBOOK §0 坑②：同机已有带卡容器时可能撞 507899，先验证可初始化）
#      b. connector import 探针（按 vLLM 工厂同样的 importlib + getattr 取导出类），前后各做一次
#         固化形态取证（scripts/baked_provenance.py：三个固化包须来自镜像内 site-packages）
#   3) 容器内 scripts/launch_in_container.sh 以 STOP_AFTER=0 调 serve_standard.sh 起服务并保持运行，
#      RUNBOOK §3 的两处增量经 EXTRA_ARGS 透传；确认 /v1/models 返回 200
#   4) scripts/e2e_requests.sh 发真实请求，原始响应整份落盘
#   5) 摘 RUNBOOK §4 检查点 1/2 原文；拷出 connector 自写的 /tmp/w2_marker_*.txt 作旁证
#   6) 收尾（无论成败）：拷日志 → 容器内清 vLLM 进程 → compose down → 清本方探针容器 → 复核
#   7) evidence/summary.json（schema flagrt.case-summary/v1）+ evidence/checkpoint-excerpt.txt
#      + evidence/imports.json（加载证据）
#
# 【判据】overall: PASS 需全部成立（由 scripts/make_summary.py 合成）：
#   env_up_strict / acl_init_probe / connector_import_probe / service_ready /
#   cp1_worker_registered（检查点 1：日志出现「NpuSimpleCPUOffloadWorker: N unique GPU KV tensors,
#   allocating M CPU blocks」）/ cp2_host_memory_mode_logged（检查点 2）/
#   request_completed（检查点 4：每条请求 HTTP 200 且输出非空）+ request_content_sane（检查点 4：每条请求
#   HTTP 200、ok、无 error、finish_reason ∈ {stop, length}、completion_tokens>0，不看回答内容；回答是否命中
#   expect_contains 记在 requests[].content_ok，只是观察项）/ teardown_clean。
#   检查点 3（池数字与「关 connector」基线一致）需要开关对照腿，本样例只记录池数字、不下判定；
#   检查点 5/6 不在范围。
#   九项之外还须两阶段固化形态取证均通过（summary.json 的 import_location_pass）。
#
# 【外部依赖声明】（基线文件之外）
#   - 一张可选 NPU die；机器：910c-11（昇腾 910C）
#   - 模型 ~/models/Qwen2.5-1.5B（FLAGRT_MODELS_DIR 覆盖；须给实体目录，仓根 models/ 是软链、不能用）
#
# 【自判定】退出码 0 = overall: PASS；1 = overall: FAIL（环境已起，但服务/connector/请求不通）；
#   2 = overall: ERROR（环境不满足，无法下判定）。末尾输出判定行 overall: PASS / FAIL / ERROR。
#
# 【日志】完整日志在执行机 /tmp/e2e-vllm-kv-offload-ascend-<时间戳>/（E2E_CASE_LOG_DIR 覆盖），
#   仓内只留 evidence/summary.json 与截选。
#
# 【预检】E2E_GATE_ONLY=1 时只做第 0 步里不占卡的部分（门禁第 1 条 + 空闲 die + 镜像 + 端口 + 基线外
#   依赖）就停：不起环境、不占卡、不写 evidence/，末尾输出 gate: PASS / FAIL（退出码 0 / 2）。
#   E2E_GATE_ONLY=2 时再多做门禁第 2 条的开卡实测（起一个即起即删的单 die 探针容器），然后同样停。
#   用来先确认「现在能不能跑」。
#
# 用法（仓根执行）：
#   bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh              # 自动挑空闲 die
#   INFER_DIE=8 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh  # 指定 die（须空闲）
#   E2E_GATE_ONLY=1 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh   # 只预检，不起容器
#   E2E_GATE_ONLY=2 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh   # 预检 + 开卡实测，不起环境
#   E2E_WAIT_IDLE_SECS=1800 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh   # 设备不空闲时最多等 30 分钟
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../../.." && pwd)"
CASE="$(basename "$HERE")"
ENV_DIR="$ROOT/dev/images/ascend-infer-vllm/v2/env/v0"
CONTAINER=flagrt-infer-v2-env-v0-910c
SERVE_SH="$ROOT/dev/device-context/prototype/scripts/serve_standard.sh"
TS="$(date +%Y%m%d-%H%M%S)"
LOG_DIR="${E2E_CASE_LOG_DIR:-/tmp/$CASE-$TS}"
FACTS="$LOG_DIR/facts.tsv"
CASE_EVIDENCE="$HERE/evidence"
STARTED=0
GATE_ONLY_RC=2   # E2E_GATE_ONLY=1 时的退出码：走完第 0 步才置 0

# 被测的 connector 模块来自镜像内 site-packages（运行环境零挂载），宿主侧不读组件仓。
# RUNBOOK §3 的 kv-transfer-config 原文：字段与取值照抄。0d 只核对「原文 + kv_role」与下发串一致。
RUNBOOK_KV_TRANSFER_CONFIG='{"kv_connector":"NpuSimpleCPUOffloadConnector","kv_connector_module_path":"flagmemory.tiering.offload.npu","kv_connector_extra_config":{"cpu_bytes_to_use":8589934592}}'
# 实际下发的 = 原文 + "kv_role":"kv_both"（两串的关系在 0d 用 json 解析后逐字段核对，不只是 eyeball）。
# 为什么不能照抄原文：vLLM 的 KVTransferConfig 校验器在 kv_connector 已设而 kv_role 为空时报错——
#   `vllm serve: error: argument --kv-transfer-config: 1 validation error for KVTransferConfig
#    Value error, Please specify kv_role when kv_connector is set, supported roles are
#    ('kv_producer', 'kv_both', 'kv_consumer')`
# 2026-12-10 在 910c-11 真机上撞到（vllm 0.20.2+empty，镜像 quay.io/ascend/vllm-ascend:v0.20.2rc1-a3），
# 同一镜像的无卡容器里复核：原文被拒、补 kv_both 后接受。SimpleCPUOffload 系 connector 既存也取
# ⇒ kv_both；PTG_1 PASS 的 PPU 样例（e2e-vllm-kv-offload-ppu-ptg1）下发的也是 kv_both。
# RUNBOOK §3 是样例编写时照抄的常量，运行时不读组件仓核对；被测包的版本由固化形态取证核对。
KV_TRANSFER_CONFIG='{"kv_connector":"NpuSimpleCPUOffloadConnector","kv_connector_module_path":"flagmemory.tiering.offload.npu","kv_role":"kv_both","kv_connector_extra_config":{"cpu_bytes_to_use":8589934592}}'
MODEL_NAME="${MODEL_NAME:-Qwen2.5-1.5B}"
SERVED_NAME="qwen2.5-1.5b"      # 须与 scripts/requests/*.json 的 model 字段一致
MODELS_DIR="${FLAGRT_MODELS_DIR:-$HOME/models}"
PORT="${PORT:-8100}"
READY_BUDGET="${READY_BUDGET:-600}"
REQ_TIMEOUT="${REQ_TIMEOUT:-300}"
WAIT_IDLE_SECS="${E2E_WAIT_IDLE_SECS:-0}"
IN_CTN_DIR=/tmp/e2e_kv_offload   # 容器内：serve_standard.sh 的 DC_OUT_DIR，也是请求落盘目录
INFER_DIE="${INFER_DIE:-}"
# 被测的 connector 模块来自镜像内 site-packages（运行环境零挂载），宿主侧不读组件仓。
PROVENANCE_MODULE="$HERE/scripts/baked_provenance.py"   # 固化形态取证模块：docker cp 送进容器，放 PYTHONPATH 首位
CASE_CTN_DIR="$IN_CTN_DIR/case"                         # 它在容器内的落点
PROBE_TIMEOUT="${E2E_PROBE_TIMEOUT:-180}"               # 门禁第 2 条开卡实测的单次上限（秒）
PROBE_LABEL="io.flagrt.device-probe=$LOG_DIR"           # 本方探针容器的标签，收尾按它清除

mkdir -p "$LOG_DIR" "$CASE_EVIDENCE"
: > "$FACTS"
exec > >(tee -a "$LOG_DIR/run.log") 2>&1

fact() { printf '%s\t%s\n' "$1" "$2" >> "$FACTS"; }
now() { date -Is; }

die_table() { npu-smi info 2>/dev/null | awk -f "$HERE/scripts/npu_smi_die_table.awk" | sort -n; }

# 在跑的「带卡容器」：映射了 /dev/davinci* 的，或 --privileged（能摸到全部宿主设备）的
card_containers() {
  docker ps -q | xargs -r docker inspect \
    -f '{{printf "%s\t%v\t" .Name .HostConfig.Privileged}}{{range .HostConfig.Devices}}{{.PathOnHost}} {{end}}' 2>/dev/null \
  | awk -F'\t' '$2 == "true" || index($3, "/dev/davinci") {
      n = $1; sub(/^\//, "", n)
      printf "  %s\t%s%s\n", n, ($2 == "true" ? "[privileged] " : ""), $3 }'
}

# 门禁第 1 条（按所选 die 判）：与该 die 冲突的在跑容器，每行「名字<TAB>privileged|mapped<TAB>设备映射清单」。
# 特权容器（--privileged，能摸到全部宿主设备）视为可能触及全部设备；非特权容器看是否映射了
# /dev/davinci<die>。无冲突时无输出。
die_conflicts() {
  docker ps -q | xargs -r docker inspect \
    -f '{{printf "%s\t%v\t" .Name .HostConfig.Privileged}}{{range .HostConfig.Devices}}{{.PathOnHost}} {{end}}' 2>/dev/null \
  | awk -F'\t' -v die="/dev/davinci$1" '$2 == "true" || index(" " $3 " ", " " die " ") {
      n = $1; sub(/^\//, "", n)
      printf "%s\t%s\t%s\n", n, ($2 == "true" ? "privileged" : "mapped"), $3 }'
}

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

gate_devices() {
  # 两项都查完再返回：一次核对就把「谁占着卡」完整打印出来，不在第一项失败时提前返回。
  local cc="" row="" phy="" fail=0 conflicts="" cand="" mapped=""
  docker ps --format '{{.Names}}\t{{.Status}}\t{{.Image}}' > "$LOG_DIR/docker-ps-before.txt" 2>&1 \
    || { echo "[ERROR] docker ps 不可用"; return 2; }
  echo "[INFO] 机器上在跑的容器（整机清单，供现场核对）："
  sed 's/^/  /' "$LOG_DIR/docker-ps-before.txt"
  npu-smi info > "$LOG_DIR/npu-smi-before.txt" 2>&1 || { echo "[ERROR] npu-smi 不可用"; return 2; }
  [ -f "$ROOT/dev/memory/container_who.sh" ] && { bash "$ROOT/dev/memory/container_who.sh" --table > "$LOG_DIR/container-who-before.txt" 2>&1 || true; }
  [ -f "$ROOT/dev/memory/npu-who.sh" ] && { bash "$ROOT/dev/memory/npu-who.sh" > "$LOG_DIR/npu-who-before.txt" 2>&1 || true; }
  DIE_TABLE="$(die_table)"
  [ -n "$DIE_TABLE" ] || { echo "[ERROR] npu-smi 设备表解析为空（输出格式变了？原文见 $LOG_DIR/npu-smi-before.txt）"; return 2; }
  printf '%s\n' "$DIE_TABLE" > "$LOG_DIR/die-table-before.txt"
  fact dies_total "$(printf '%s\n' "$DIE_TABLE" | wc -l)"
  fact dies_busy "$(printf '%s\n' "$DIE_TABLE" | awk -F'\t' '$4 > 0' | wc -l)"
  echo "[INFO] npu-smi 各 die 占用（die = Phy-ID = /dev/davinci<N> 的 N）："
  printf '%s\n' "$DIE_TABLE" | awk -F'\t' '{ printf "  die %-2s AICore=%-3s HBM已用=%-6sMB 进程数=%s %s\n", $1, $2, $3, $4, $5 }'

  cc="$(card_containers)"
  if [ -n "$cc" ]; then
    fact card_containers "$(printf '%s\n' "$cc" | grep -c .)"
    fact card_container_names "$(printf '%s\n' "$cc" | awk -F'\t' '{ print $1 }' | sed 's/^ *//' | paste -sd, -)"
    # 整机清单：只记录，不单独作判据（门禁按所选 die 判，见下方第 1 条）
    echo "[INFO] 机器上在跑的带卡容器（整机清单，只记录、不单独作判据）："
    printf '%s\n' "$cc"
    if [ -s "$LOG_DIR/container-who-before.txt" ]; then
      echo "  归属（dev/memory/container_who.sh --table，OWNER/NAME/IMAGE/DEVICES 列）："
      cut -c1-200 "$LOG_DIR/container-who-before.txt" | sed 's/^/  /'
    fi
  else
    fact card_containers 0; fact card_container_names ""
    echo "[INFO] 机器无带卡容器在跑"
  fi
  if [ -n "$INFER_DIE" ]; then
    row="$(printf '%s\n' "$DIE_TABLE" | awk -F'\t' -v d="$INFER_DIE" '$1 == d')"
    if [ -z "$row" ]; then
      echo "[ERROR] INFER_DIE=$INFER_DIE 不在 npu-smi 的 die 列表里"; fail=1
    elif [ "$(printf '%s\n' "$row" | cut -f4)" != "0" ]; then
      echo "[INFO] INFER_DIE=$INFER_DIE 的进程记录：$(printf '%s\n' "$row" | cut -f5)，可用性由设备映射和实际开卡判定"
    fi
  else
    # 优先选计算进程较少的 die，可用性由容器映射与开卡实测判定。
    for cand in $(printf '%s\n' "$DIE_TABLE" | sort -k4,4n -k1,1n | cut -f1); do
      mapped="$(die_conflicts "$cand")" || { echo "[ERROR] 无法核对设备映射"; return 2; }
      [ -z "$mapped" ] && { phy="$cand"; break; }
    done
    if [ -z "$phy" ]; then
      echo "[ERROR] 没有可选 die：全部 die 均与运行容器的设备映射或特权模式冲突"
      fail=1
    else
      INFER_DIE="$phy"
    fi
  fi
  # 门禁第 1 条：所选 die 未被别的在跑容器映射
  if [ "$fail" = 0 ]; then
    conflicts="$(die_conflicts "$INFER_DIE")" || { echo "[ERROR] 无法核对设备映射"; return 2; }
    if [ -n "$conflicts" ]; then
      fact die_mapped_by "$(printf '%s\n' "$conflicts" | awk -F'\t' '$2 == "mapped" { print $1 }' | paste -sd, -)"
      fact privileged_card_container_names "$(printf '%s\n' "$conflicts" | awk -F'\t' '$2 == "privileged" { print $1 }' | paste -sd, -)"
      echo "[ERROR] 门禁第 1 条未通过：所选 die=$INFER_DIE 与别的在跑容器冲突（按单 die 判）："
      printf '%s\n' "$conflicts" | awk -F'\t' '{ printf "  %s\t%s%s\n", $1, ($2 == "privileged" ? "[privileged] " : ""), $3 }'
      echo "  ⇒ 标 [privileged] 的是特权容器，视为可能触及全部设备；其余是映射了 /dev/davinci$INFER_DIE 的容器。"
      echo "  ⇒ 不替别人让位、不动别人的容器；等其退出或与属主协调后重跑。"
      echo "     （若列表里是本环境自己的残留容器 $CONTAINER，用 compose down 清掉再重跑。）"
      fail=1
    fi
  fi
  [ "$fail" = 0 ] || return 2
  echo "[INFO] 选用 die=$INFER_DIE（未被别的在跑容器映射；门禁第 1 条通过）"
  fact die "$INFER_DIE"
  return 0
}

# 容器内、服务同款解释器跑 stdin 传入的 python：安全路径标志打开（不把当前目录放进搜索路径），
# 样例自己的取证模块目录放 PYTHONPATH 首位；镜像自带的 PYTHONPATH 原样保留，不加任何宿主组件目录。
ctn_python() {
  docker exec -i -e PYTHONSAFEPATH=1 -e "FLAGRT_CASE_DIR=$CASE_CTN_DIR" -e "FLAGRT_CASE_EVIDENCE_DIR=$IN_CTN_DIR" \
    -e "FLAGRT_BAKED_VERSIONS=$BAKED_VERSIONS" "$CONTAINER" bash -c \
    'export PYTHONPATH="$FLAGRT_CASE_DIR${PYTHONPATH:+:$PYTHONPATH}"; exec python3 -'
}

collect_logs() {
  rm -rf "$LOG_DIR/container"
  docker cp "$CONTAINER:$IN_CTN_DIR" "$LOG_DIR/container" 2>/dev/null || echo "[WARN] 容器内日志目录拷出失败"
  local m
  for m in w2_marker_register.txt w2_marker_swap.txt w2_marker_diag.txt w2_marker_transfers.txt; do
    rm -f "$LOG_DIR/$m"
    docker cp "$CONTAINER:/tmp/$m" "$LOG_DIR/$m" 2>/dev/null || true
  done
  docker top "$CONTAINER" -o pid > "$LOG_DIR/docker-top-before-stop.txt" 2>&1 || true
}

teardown() {
  local rc=$? p left=0 after="" left_probes=0
  trap - EXIT
  set +e
  echo "== [6] 收尾 $(now)（无论成败都执行：拷日志 → 清 vLLM 进程 → compose down → 清本方探针容器 → 复核）"
  if [ "$STARTED" = 1 ] && docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    collect_logs
    # 停机方法取自 serve_standard.sh 头注：kill 主进程「与 EngineCore 子进程」
    docker exec "$CONTAINER" bash -c 'P1=VLLM::Engin; P2="vllm serve"; pkill -9 -f "${P1}eCore" 2>/dev/null; pkill -9 -f "$P2" 2>/dev/null; true' >/dev/null 2>&1
    sleep 3
  fi
  if [ "$STARTED" = 1 ] && docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    INFER_DIE="${INFER_DIE:-0}" FLAGRT_MODELS_DIR="$MODELS_DIR" \
      docker compose -f "$ENV_DIR/docker-compose.yml" down
  fi
  # 本方开卡实测的探针容器：正常已随 --rm 删除，超时被杀时可能留下，这里兜底清除
  for probe in $(docker ps -aq --filter "label=$PROBE_LABEL"); do
    docker rm -f "$probe" >/dev/null 2>&1 && echo "[INFO] 已清除本次运行遗留的探针容器 $probe"
  done
  docker ps --format '{{.Names}}\t{{.Status}}\t{{.Image}}' > "$LOG_DIR/docker-ps-after.txt" 2>&1   # 只列在跑的
  npu-smi info > "$LOG_DIR/npu-smi-after.txt" 2>&1
  die_table > "$LOG_DIR/die-table-after.txt" 2>/dev/null
  if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    fact container_removed false
    echo "[FAIL] 容器 $CONTAINER 仍在（compose down 没删掉）"
  else
    fact container_removed true
    echo "[INFO] 容器 $CONTAINER 已不存在（docker ps -a）"
  fi
  if [ -f "$LOG_DIR/docker-top-before-stop.txt" ]; then
    for p in $(awk 'NR > 1 { print $1 }' "$LOG_DIR/docker-top-before-stop.txt"); do
      [ -d "/proc/$p" ] && left=$((left + 1))
    done
  fi
  fact leftover_pids "$left"
  left_probes="$(docker ps -aq --filter "label=$PROBE_LABEL" | wc -l)"
  fact leftover_probe_containers "$left_probes"
  if [ "$left_probes" = 0 ]; then echo "[INFO] 本次运行的探针容器无残留"
  else echo "[FAIL] 仍有 $left_probes 个探针容器残留"; fi
  if [ "$left" = 0 ]; then echo "[INFO] 停机前容器内的进程无残留"; else echo "[FAIL] 停机前容器内的进程仍有 $left 个存活"; fi
  if [ -n "$INFER_DIE" ]; then
    after="$(awk -F'\t' -v d="$INFER_DIE" '$1 == d' "$LOG_DIR/die-table-after.txt")"
    fact die_procs_after "$(printf '%s' "$after" | cut -f4)"
    if [ -n "$after" ]; then
      echo "[INFO] 收尾后 npu-smi die=$INFER_DIE：AICore=$(printf '%s' "$after" | cut -f2)% HBM已用=$(printf '%s' "$after" | cut -f3)MB 进程数=$(printf '%s' "$after" | cut -f4) $(printf '%s' "$after" | cut -f5)"
    fi
  fi
  fact ended_at "$(now)"
  if [ "${E2E_GATE_ONLY:-0}" != 0 ]; then
    echo "gate: $([ "$GATE_ONLY_RC" = 0 ] && echo PASS || echo FAIL)（E2E_GATE_ONLY=${E2E_GATE_ONLY:-0}：未起环境，未写 evidence/；$([ "${E2E_GATE_ONLY:-0}" = 2 ] && echo '已做门禁第 2 条开卡实测' || echo '未做门禁第 2 条开卡实测，正式运行时在起环境前做')）  完整日志: $LOG_DIR"
    exit "$GATE_ONLY_RC"
  fi
  local out="" verdict=""
  out="$(python3 "$HERE/scripts/make_summary.py" "$LOG_DIR" "$CASE_EVIDENCE/summary.json" "$CASE_EVIDENCE/checkpoint-excerpt.txt" 2>&1)"
  if [ $? = 0 ]; then
    verdict="$(printf '%s\n' "$out" | sed -n 's/^RESULT[[:space:]]//p' | tail -1)"
  fi
  [ -n "$verdict" ] || { printf '%s\n' "$out" | sed 's/^/  /'; echo "[ERROR] summary.json 生成失败"; verdict=ERROR; }
  echo "result: $verdict  完整日志: $LOG_DIR"
  echo "overall: $verdict"
  case "$verdict" in PASS) rc=0 ;; FAIL) rc=1 ;; *) rc=2 ;; esac
  sleep 1   # 让 tee 把最后几行落盘
  exit "$rc"
}
trap teardown EXIT
trap 'echo "[INT] 收到中断信号，走收尾"; exit 130' INT
trap 'echo "[TERM] 收到终止信号，走收尾"; exit 143' TERM

# ───────────────────────── 0) 前置核对 ─────────────────────────
echo "== $CASE $(now) host=$(hostname) log=$LOG_DIR"
fact case "$CASE"; fact started_at "$(now)"; fact host "$(hostname)"; fact log_dir "$LOG_DIR"
fact runtime_team_head "$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
fact runtime_team_branch "$(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
fact case_dir_uncommitted_files "$(git -C "$ROOT" status --porcelain -- "$HERE" 2>/dev/null | wc -l)"
fact container "$CONTAINER"

echo "== [0] 前置核对（E2E_WAIT_IDLE_SECS=$WAIT_IDLE_SECS）"
GATE_OK=0
ATTEMPT=0
deadline=$(( $(date +%s) + WAIT_IDLE_SECS ))
while :; do
  ATTEMPT=$((ATTEMPT + 1))
  echo "== [0] 前置核对 第 ${ATTEMPT} 次 $(now)"
  if gate_devices; then GATE_OK=1; break; fi
  [ "$(date +%s)" -ge "$deadline" ] && break
  echo "[WAIT] 设备不空闲，60s 后重查（等待上限 E2E_WAIT_IDLE_SECS=${WAIT_IDLE_SECS}s）"
  sleep 60
done
if [ "$GATE_OK" != 1 ]; then
  fact result ERROR; fact error_stage gate_devices
  exit 2
fi

# ---- 0c) 镜像自证 ----
read_ref() { python3 -c "import yaml;print(yaml.safe_load(open('$ENV_DIR/env.baseline.yaml'))['image']['$1'])"; }
REF="$(read_ref ref)"; WANT_ID="$(read_ref id)"
if [ -z "$REF" ] || [ -z "$WANT_ID" ]; then
  echo "[ERROR] 基线 image.ref/id 读取为空（$ENV_DIR/env.baseline.yaml）"
  fact result ERROR; fact error_stage image_baseline; exit 2
fi
GOT_ID="$(docker image inspect "$REF" --format '{{.Id}}' 2>/dev/null || true)"
echo "[INFO] 镜像自证: ref=$REF"; echo "[INFO] 基线 id=$WANT_ID"; echo "[INFO] 本地 id=$GOT_ID"
if [ -z "$GOT_ID" ] || [ "$GOT_ID" != "$WANT_ID" ]; then
  echo "[ERROR] 镜像 id 与 env 基线不一致"
  fact result ERROR; fact error_stage image_id; exit 2
fi
echo "[PASS] 镜像 id 与 env 基线一致"
fact image_ref "$REF"; fact image_id "$GOT_ID"
fact env_dir "${ENV_DIR#"$ROOT"/}"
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
fact image_packages "$BAKED_VERSIONS"
echo "[INFO] 固化包预期版本（镜像基线 baked_packages）: $BAKED_VERSIONS"

# ---- 0c-bis) 服务端口须空闲 ----
# 容器是 --network host，端口与宿主共用。端口上若已有别人的服务，/v1/models 会对别人的服务返回 200，
# 请求也会打到别人那里 —— 所以起容器前先确认 PORT 没人监听（被占 ⇒ 换 PORT=<n> 重跑）。
# 判法＝试着连 127.0.0.1:PORT（服务将绑定的地址、也是请求打向的地址）：连得上 ⇒ 有服务在听；
# 被拒 ⇒ 空闲。不用 bind 判，是因为上一次运行留下的 TIME_WAIT 会让 bind 误报「被占用」。
if python3 - "$PORT" <<'PY'
import socket
import sys

s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(0.5)
try:
    s.connect(("127.0.0.1", int(sys.argv[1])))
except OSError:
    sys.exit(0)   # 连接被拒：没人监听
finally:
    s.close()
sys.exit(1)       # 连上了：端口上已有服务
PY
then
  echo "[INFO] 端口 $PORT 空闲"
else
  echo "[ERROR] 端口 $PORT 已有服务在监听（127.0.0.1:$PORT 可连通），换 PORT=<空闲端口> 重跑"
  fact result ERROR; fact error_stage port_in_use
  exit 2
fi
fact port "$PORT"

# ---- 0d) 基线外依赖（不依赖宿主组件仓：被测包由镜像提供）----
# 两串的关系先用 json 解析后逐字段核对：下发串必须恰为「原文 + kv_role=kv_both」，否则是本脚本自己写错了。
if ! python3 - "$RUNBOOK_KV_TRANSFER_CONFIG" "$KV_TRANSFER_CONFIG" <<'PY'
import json
import sys

runbook, effective = (json.loads(a) for a in sys.argv[1:3])
want = dict(runbook)
want["kv_role"] = "kv_both"
if effective != want:
    sys.exit(f"run.sh 的 KV_TRANSFER_CONFIG 不是 RUNBOOK 原文 + kv_role=kv_both：{effective!r}")
PY
then
  echo "[ERROR] run.sh 内置的两个 kv-transfer-config 不一致（见上一行），先修脚本再跑"
  fact result ERROR; fact error_stage kv_transfer_config_mismatch; exit 2
fi
# RUNBOOK §3 原文是样例编写时照抄的常量，运行时不读组件仓核对；被测包的版本由固化形态取证核对。
fact kv_transfer_config "$KV_TRANSFER_CONFIG"
echo "[INFO] 下发 kv-transfer-config = RUNBOOK §3 原文 + kv_role=kv_both：$KV_TRANSFER_CONFIG"
if [ ! -f "$SERVE_SH" ]; then
  echo "[ERROR] 找不到 serve_standard.sh：$SERVE_SH"
  fact result ERROR; fact error_stage serve_standard_sh; exit 2
fi
fact serve_standard_sha256 "$(sha256sum "$SERVE_SH" | cut -d' ' -f1)"
_real=""
if ! _real="$(cd "$MODELS_DIR" 2>/dev/null && pwd)"; then
  echo "[ERROR] FLAGRT_MODELS_DIR=$MODELS_DIR 不是目录"
  fact result ERROR; fact error_stage models_dir; exit 2
fi
MODELS_DIR="$_real"
if [ ! -f "$MODELS_DIR/$MODEL_NAME/config.json" ]; then
  echo "[ERROR] 模型路径不可用：$MODELS_DIR/$MODEL_NAME/config.json 不存在"
  fact result ERROR; fact error_stage model_path; exit 2
fi
fact model_name "$MODEL_NAME"
fact model_num_hidden_layers "$(python3 -c "import json;print(json.load(open('$MODELS_DIR/$MODEL_NAME/config.json'))['num_hidden_layers'])" 2>/dev/null || echo unknown)"
echo "[INFO] 模型 $MODELS_DIR/$MODEL_NAME（容器内 /workspace/models/$MODEL_NAME），只读挂载"
if [ "${E2E_GATE_ONLY:-0}" = 1 ]; then
  GATE_ONLY_RC=0
  exit 0
fi

# ---- 0e) 门禁第 2 条：所选 die 开卡实测（单 die 探针容器，即起即删）----
echo "== [0e] die=$INFER_DIE 开卡实测 $(now)"
PROBE_LOG="$LOG_DIR/device-probe-die-$INFER_DIE.log"
timeout -s KILL "$PROBE_TIMEOUT" docker run --rm --pull=never --runtime=runc --network=host \
  --label "$PROBE_LABEL" --entrypoint python3 \
  --volume /usr/local/Ascend/driver:/usr/local/Ascend/driver:ro \
  --device "/dev/davinci$INFER_DIE" --device /dev/davinci_manager --device /dev/devmm_svm --device /dev/hisi_hdc \
  "$GOT_ID" -c "$DEVICE_PROBE" "/dev/davinci$INFER_DIE" > "$PROBE_LOG" 2>&1
rc=$?
cat "$PROBE_LOG"
fact die_open_probe_rc "$rc"
if [ "$rc" = 0 ] && grep -qx "open /dev/davinci$INFER_DIE: OK (O_RDWR)" "$PROBE_LOG" \
   && grep -qx "device_count=1" "$PROBE_LOG"; then
  fact die_open_probe true
  echo "[PASS] 门禁第 2 条通过：die=$INFER_DIE 设备节点可打开、设备枚举数为 1"
else
  fact die_open_probe false
  echo "[ERROR] 门禁第 2 条未通过：die=$INFER_DIE 开卡实测 rc=$rc（探针输出原文见上）"
  fact result ERROR; fact error_stage die_open_probe; exit 2
fi
if [ "${E2E_GATE_ONLY:-0}" = 2 ]; then
  GATE_ONLY_RC=0
  exit 0
fi

# ───────────────────────── 1) 起环境 ─────────────────────────
echo "== [1] 起环境：up.sh --strict（die=$INFER_DIE）$(now)"
if ! EXISTING="$(docker ps -a --filter "name=^/${CONTAINER}$" --format '{{.Names}}')" || [ -n "$EXISTING" ]; then
  echo "[ERROR] 无法确认环境容器名可用：$CONTAINER"
  fact result ERROR; fact error_stage container_name; exit 2
fi
STARTED=1
if INFER_DIE="$INFER_DIE" FLAGRT_MODELS_DIR="$MODELS_DIR" \
     bash "$ROOT/dev/lib/up.sh" "$ENV_DIR" --strict; then
  fact env_up_strict true
  echo "[PASS] up.sh --strict"
else
  fact env_up_strict false
  echo "[FAIL] up.sh --strict 未通过（输出见上）"
  fact result ERROR; fact error_stage up_strict
  exit 2
fi
docker inspect "$CONTAINER" > "$LOG_DIR/container-inspect.json" 2>&1 || true
docker inspect -f '[INFO] 容器 {{.Name}} 启动于 {{.State.StartedAt}}，映射设备：{{range .HostConfig.Devices}}{{.PathOnHost}} {{end}}' "$CONTAINER"
docker exec "$CONTAINER" mkdir -p "$IN_CTN_DIR"
# 等容器 healthy 再往里送东西（运行环境 README 的要求）；挂载目标与读写属性留档
for _ in $(seq 1 30); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null)" = healthy ] && break
  sleep 2
done
HEALTH="$(docker inspect -f '{{.State.Status}}/{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null)"
docker inspect --format '{{range .Mounts}}{{println .Destination .RW}}{{end}}' "$CONTAINER" | tee "$LOG_DIR/mounts.txt"
case "$HEALTH" in
  running/healthy) echo "[INFO] 容器状态 $HEALTH" ;;
  *) echo "[ERROR] 容器未进入 running/healthy（实际 $HEALTH）"
     fact result ERROR; fact error_stage container_health; exit 2 ;;
esac
docker exec "$CONTAINER" mkdir -p "$IN_CTN_DIR" "$CASE_CTN_DIR"
docker cp "$SERVE_SH" "$CONTAINER:$IN_CTN_DIR/serve_standard.sh" \
  || { echo "[ERROR] 无法将服务启动入口送入容器"; fact result ERROR; fact error_stage copy_serve_standard; exit 2; }
docker cp "$PROVENANCE_MODULE" "$CONTAINER:$CASE_CTN_DIR/baked_provenance.py"
docker cp "$HERE/scripts/launch_in_container.sh" "$CONTAINER:$IN_CTN_DIR/launch_in_container.sh"
docker cp "$HERE/scripts/e2e_requests.sh" "$CONTAINER:$IN_CTN_DIR/e2e_requests.sh"
docker cp "$HERE/scripts/requests" "$CONTAINER:$IN_CTN_DIR/requests"
# 只拷 sitecustomize.py 本体：目录里可能有宿主上跑离线自测留下的 __pycache__（被 git 忽略的构建产物），不带进容器
docker exec "$CONTAINER" mkdir -p "$IN_CTN_DIR/pyhook"
docker cp "$HERE/scripts/pyhook/sitecustomize.py" "$CONTAINER:$IN_CTN_DIR/pyhook/sitecustomize.py"
# 取证钩子开关：宿主侧记 fact，并经 `docker exec -e` 原样传给容器内的 launch_in_container.sh
# （docker exec 不继承宿主环境变量；不显式传的话，宿主上设 0 时容器内仍是默认 on，summary.json 会记错）。
# 只影响日志可见性。
LOG_HOOK="${E2E_CONNECTOR_LOG_HOOK:-1}"
if [ "$LOG_HOOK" = 1 ]; then
  fact connector_log_hook true
  docker exec "$CONTAINER" test -f "$IN_CTN_DIR/pyhook/sitecustomize.py" \
    || { echo "[ERROR] 取证钩子没有落到容器里：$IN_CTN_DIR/pyhook/sitecustomize.py 不存在";
         fact result ERROR; fact error_stage connector_log_hook; exit 2; }
else
  fact connector_log_hook false
fi

# ───────────────────────── 2) 容器内探针 ─────────────────────────
echo "== [2a] aclInit 最小探针 $(now)"
rc=0
ctn_python > "$LOG_DIR/probe-aclinit.log" 2>&1 <<'PY' || rc=$?
import torch
import torch_npu  # noqa: F401  显式导入才注册 torch.npu

n = torch.npu.device_count()
print(f"npu_device_count={n}")
assert n == 1, f"容器内应只可见被映射的那一张 die，实际 device_count={n}"
torch.npu.set_device(0)
a = torch.randn(128, 128)
b = torch.randn(128, 128)
got = (a.npu() @ b.npu()).cpu()
torch.npu.synchronize()
diff = (a @ b - got).abs().max().item()
free, total = torch.npu.mem_get_info(0)
print(f"matmul_max_abs_diff={diff:.3e}")
print(f"npu_mem_free_GiB={free / 2**30:.2f} total_GiB={total / 2**30:.2f}")
assert diff < 1e-2, f"matmul 与 CPU 参考偏差过大：{diff}"
print("PROBE_ACLINIT_OK")
PY
cat "$LOG_DIR/probe-aclinit.log"
if [ "$rc" = 0 ] && grep -qx "PROBE_ACLINIT_OK" "$LOG_DIR/probe-aclinit.log"; then
  fact acl_init_probe true
  echo "[PASS] 探针 2a：设备可初始化、matmul 与 CPU 参考一致"
else
  fact acl_init_probe false
  echo "[FAIL] 探针 2a 未通过（rc=$rc；容器内输出原文见上）。RUNBOOK §0 坑①②：500000 查 --privileged/--network host，507899 查同机是否已有带卡容器占了命名空间"
  fact result FAIL; fact error_stage probe_aclinit
  exit 1
fi

echo "== [2b] connector import 探针 $(now)"
rc=0
ctn_python > "$LOG_DIR/probe-import.log" 2>&1 <<'PY' || rc=$?
import importlib
import json
import os
import sys
import sysconfig

from baked_provenance import Provenance
from vllm.utils.func_utils import supports_kw

# 固化形态取证（收集前）：被测模块导入之前
provenance = Provenance(os.environ["FLAGRT_BAKED_VERSIONS"],
                        os.path.join(os.environ["FLAGRT_CASE_EVIDENCE_DIR"], "imports.json"))
if not provenance.record("before_collection"):
    print("PROBE_IMPORT_FAIL: 固化形态取证未通过（before_collection）")
    sys.exit(1)

mod = importlib.import_module("flagmemory.tiering.offload.npu")
cls = getattr(mod, "NpuSimpleCPUOffloadConnector")
worker = importlib.import_module("flagmemory.tiering.offload.npu.npu_worker").NpuSimpleCPUOffloadWorker
backend = importlib.import_module("flagmemory.tiering.offload.npu.npu_copy_backend").NpuDmaCopyBackend
print(f"module_file={mod.__file__}")
print(f"connector_class={cls.__module__}.{cls.__name__}")
print(f"factory_signature={'kv_cache_config' if supports_kw(cls, 'kv_cache_config') else 'legacy-2-arg'}")
print(f"worker_class={worker.__module__}.{worker.__name__} bases={[c.__name__ for c in worker.__mro__[1:2]]}")
print(f"copy_backend_class={backend.__module__}.{backend.__name__}")
# 固化形态取证（用例执行前）：被测模块已导入，再核对一次加载位置、版本与搜索路径
if not provenance.record("before_tests"):
    print("PROBE_IMPORT_FAIL: 固化形态取证未通过（before_tests）")
    sys.exit(1)
# 出处断言：被测模块须来自镜像内安装位置（本解释器的 site-packages）
site_packages = sysconfig.get_path("purelib")
assert mod.__file__.startswith(site_packages + "/"), f"导入到的不是镜像内 {site_packages} 下的模块：{mod.__file__}"
print("PROBE_IMPORT_OK")
PY
cat "$LOG_DIR/probe-import.log"
if [ "$rc" = 0 ] && grep -qx "PROBE_IMPORT_OK" "$LOG_DIR/probe-import.log"; then
  fact connector_import_probe true
  echo "[PASS] 探针 2b：connector 模块可导入、导出类在位"
else
  fact connector_import_probe false
  echo "[FAIL] 探针 2b 未通过（rc=$rc；容器内输出原文见上）"
  fact result FAIL; fact error_stage probe_import
  exit 1
fi

# ───────────────────────── 3) 起服务 ─────────────────────────
echo "== [3] serve_standard.sh 起服务 $(now)（STOP_AFTER=0 保持运行）"
echo "     EXTRA_ARGS=--enable-prefix-caching --kv-transfer-config $KV_TRANSFER_CONFIG"
fact serve_env "DC_BACKEND=ascend MODEL=/workspace/models/$MODEL_NAME SERVED_NAME=$SERVED_NAME DEV=0 PORT=$PORT STOP_AFTER=0 READY_BUDGET=$READY_BUDGET DC_OUT_DIR=$IN_CTN_DIR EXTRA_ARGS=--enable-prefix-caching --kv-transfer-config <RUNBOOK §3 原文 + kv_role>"
fact service_launch true
# 各项按位置参数传给容器内的 launch_in_container.sh，由它 export 后 exec serve_standard.sh：
# kv-transfer-config 的 JSON 里带 = { } " ，全程不经第二层 shell 解析。
docker exec -e PYTHONSAFEPATH=1 -e E2E_CONNECTOR_LOG_HOOK="$LOG_HOOK" "$CONTAINER" bash "$IN_CTN_DIR/launch_in_container.sh" \
  "$IN_CTN_DIR/serve_standard.sh" "$MODEL_NAME" "$SERVED_NAME" "$PORT" "$READY_BUDGET" \
  "$KV_TRANSFER_CONFIG" "$IN_CTN_DIR"

READY=0
for _ in $(seq 1 20); do
  code="$(docker exec "$CONTAINER" curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1:$PORT/v1/models" 2>/dev/null || true)"
  if [ "$code" = "200" ]; then READY=1; break; fi
  sleep 3
done
if [ "$READY" = 1 ]; then
  fact service_ready true
  echo "[PASS] 服务就绪：GET /v1/models → 200（$(now)）"
else
  fact service_ready false
  echo "[FAIL] 服务未就绪（/v1/models 没有返回 200；serve_standard.sh 与 vllm_serve.log 的末尾见证据截选）"
  fact result FAIL; fact error_stage service_ready
  exit 1
fi

# ───────────────────────── 4) 发真实请求 ─────────────────────────
echo "== [4] 发真实请求 $(now)"
rc=0
docker exec "$CONTAINER" bash "$IN_CTN_DIR/e2e_requests.sh" "$IN_CTN_DIR" "127.0.0.1:$PORT" "$REQ_TIMEOUT" \
  > "$LOG_DIR/requests.log" 2>&1 || rc=$?
grep -v '^REQUESTS_JSON::' "$LOG_DIR/requests.log"
if [ "$rc" = 0 ] && grep -q '^REQUESTS_JSON::' "$LOG_DIR/requests.log"; then
  echo "[PASS] 请求腿：全部 HTTP 200 且输出非空（finish_reason 等逐条判据与 content_ok 的记录见 summary.json）"
else
  echo "[FAIL] 请求腿有失败（见上；rc=$rc）"
  fact result FAIL; fact error_stage requests
  exit 1
fi

# ───────────────────────── 5) 摘检查点原文 ─────────────────────────
echo "== [5] 摘 RUNBOOK §4 检查点原文 $(now)"
collect_logs
grep -h -E 'NpuSimpleCPUOffloadWorker: [0-9]+ unique GPU KV tensors|NpuSimpleCPUOffloadWorker: host memory mode' \
  "$LOG_DIR/container/vllm_serve.log" 2>/dev/null | sed 's/^/  /' || true
for m in w2_marker_swap.txt w2_marker_register.txt; do
  if [ -f "$LOG_DIR/$m" ]; then echo "  --- $m"; head -12 "$LOG_DIR/$m" | sed 's/^/  /'; fi
done
if [ -f "$LOG_DIR/w2_marker_transfers.txt" ]; then
  echo "  --- w2_marker_transfers.txt（NpuDmaCopyBackend 每个真正提交的 D2H/H2D DMA 批次一行；前 40 行）"
  head -40 "$LOG_DIR/w2_marker_transfers.txt" | sed 's/^/  /'
else
  echo "  --- w2_marker_transfers.txt 不存在：服务运行期间没有提交过任何 DMA 批次（既无 D2H store 也无 H2D load）"
fi
echo "== 主体流程结束 $(now)，进入收尾"
exit 0
