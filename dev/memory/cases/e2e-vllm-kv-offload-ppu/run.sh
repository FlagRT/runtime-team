#!/usr/bin/env bash
# PTG_0 单入口。使用 RUNBOOK 定档镜像的 ID 与 digest 做严格核对。
# 依赖本机 Docker、ppu-smi、Python 3、固定 FlagMemory 提交、现有模型和合规空闲卡。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(git -C "$HERE" rev-parse --show-toplevel)"
SCRIPTS="$HERE/scripts"
REQUESTED="${PPU_CARD:-auto}"
FM="${FLAGMEMORY_DIR:-$HOME/runtime-team/FlagMemory}"
FM_SHA=3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6
MODEL="${MODEL_DIR:-/bmcp_lvm_fs/$USER/models/Qwen2.5-0.5B-Instruct}"
IMAGE=harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540
DIGEST=sha256:399937f1d77a0565ffcfae386d6abc0b9f4f16b1546e9ae46f49d7d75355bb03
IMAGE_ID=sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527
DISK=/bmcp_lvm_fs
OWNER_DISK="$DISK/$USER"
if [[ "$(findmnt -n -o TARGET -T "$OWNER_DISK")" != "$DISK" || ! -w "$OWNER_DISK" ]]; then
  echo "证据盘不可用: $OWNER_DISK" >&2
  echo 'overall: ERROR'
  exit 2
fi
LOG="$(mktemp -d "$OWNER_DISK/e2e-vllm-kv-offload-ppu-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
RUN_ID="${LOG##*/}"
LABEL="flagrt.ppu.run=$RUN_ID"
CARD=
STAGE=preflight
RESULT=ERROR
DETAIL='前置核对异常退出'
TOUCHED_CARD=0
PROBE=
SERVICE=

record() {
  printf '%s\t%s\n' "$1" "$2" >> "$LOG/checks.tsv"
}

finish() {
  trap - EXIT
  trap '' INT TERM HUP
  set +e

  if [[ -n "$SERVICE" ]]; then
    timeout 20s docker stop -t 10 "$SERVICE" >> "$LOG/cleanup.log" 2>&1
  fi
  local ids cleanup=PASS
  if ids="$(timeout 20s docker ps -aq --filter "label=$LABEL" 2>> "$LOG/cleanup.log")"; then
    if [[ -n "$ids" ]]; then
      while IFS= read -r id; do
        timeout 20s docker rm -f "$id" >> "$LOG/cleanup.log" 2>&1 || cleanup=ERROR
      done <<< "$ids"
    fi
    if ! timeout 20s docker ps -aq --filter "label=$LABEL" > "$LOG/remaining-containers.txt" 2>> "$LOG/cleanup.log" \
      || [[ -s "$LOG/remaining-containers.txt" ]]; then
      cleanup=ERROR
    fi
  else
    cleanup=ERROR
  fi
  if ! python3 "$SCRIPTS/inventory.py" snapshot "$LOG" after >> "$LOG/cleanup.log" 2>&1; then
    cleanup=ERROR
  elif [[ "$TOUCHED_CARD" == 1 ]]; then
    for attempt in 1 2 3 4 5; do
      if python3 "$SCRIPTS/inventory.py" select "$LOG/after.inventory.json" "$CARD" >> "$LOG/cleanup.log" 2>&1; then
        break
      fi
      if [[ "$attempt" == 5 ]]; then
        cleanup=ERROR
      else
        sleep 2
        python3 "$SCRIPTS/inventory.py" snapshot "$LOG" after >> "$LOG/cleanup.log" 2>&1 || cleanup=ERROR
      fi
    done
  fi
  record cleanup "$cleanup"
  if [[ "$cleanup" == ERROR && "$RESULT" == PASS ]]; then
    RESULT=ERROR
    STAGE=cleanup
    DETAIL='收尾容器或卡状态未通过复核'
  fi
  local rc=2 summary_tmp
  [[ "$RESULT" == FAIL ]] && rc=1
  [[ "$RESULT" == PASS ]] && rc=0
  if python3 "$SCRIPTS/summary.py" "$LOG" "$RESULT" "$STAGE" "$DETAIL" "$REQUESTED" "$CARD" \
      "$IMAGE:$IMAGE_TAG" "$IMAGE_ID" "$DIGEST" "$FM_SHA" "$MODEL" "$PROBE" "$SERVICE" \
    && summary_tmp="$(mktemp "$HERE/evidence/.summary-XXXXXX")" \
    && cp "$LOG/summary.json" "$summary_tmp" \
    && chmod 644 "$summary_tmp" \
    && mv "$summary_tmp" "$HERE/evidence/summary.json"; then
    printf 'overall: %s\n' "$RESULT"
  else
    echo 'overall: ERROR'
    rc=2
  fi
  printf '完整证据: %s\n' "$LOG"
  exit "$rc"
}

fail_at() {
  RESULT="$1"
  DETAIL="$2"
  record "$STAGE" "$RESULT"
  printf '%s\n' "$DETAIL" >&2
  exit 2
}

IMAGE_TAG=1012
# 保存运行时实际 worktree HEAD，供证据回看。
git -C "$ROOT" rev-parse HEAD > "$LOG/runtime-team-head.txt"
trap finish EXIT
trap 'DETAIL=收到中断信号; exit 2' INT TERM HUP

printf '日志目录: %s\n' "$LOG"
: > "$LOG/checks.tsv"
df -h / "$DISK" /data > "$LOG/disk.txt"
python3 "$SCRIPTS/inventory.py" snapshot "$LOG" before
STAGE=card_selection
DETAIL='选卡校验异常退出'
CARD="$(python3 "$SCRIPTS/inventory.py" select "$LOG/before.inventory.json" "$REQUESTED")" \
  || fail_at ERROR '当前没有同时满足零显存、零利用率、无进程和无容器映射的可用卡'
record card_selection PASS

STAGE=environment
DETAIL='镜像、仓库或模型核对失败'
docker image inspect "$IMAGE:$IMAGE_TAG" --format '{{.Id}}{{range .RepoDigests}}{{println}}{{.}}{{end}}' \
  > "$LOG/image.txt"
test "$(head -n 1 "$LOG/image.txt")" = "$IMAGE_ID"
grep -Fxq "$IMAGE@$DIGEST" "$LOG/image.txt"
docker_root="$(docker info --format '{{.DockerRootDir}}')"
[[ "$(findmnt -n -o TARGET -T "$docker_root")" == "$DISK" ]]
test "$(git -C "$FM" rev-parse HEAD)" = "$FM_SHA"
test -z "$(GIT_OPTIONAL_LOCKS=0 git -C "$FM" status --porcelain)"
for file in config.json tokenizer.json model.safetensors; do
  test -s "$MODEL/$file"
done
record environment PASS

common=(--network none --init --label "$LABEL" --pull never
  --device /dev/alixpu --device /dev/alixpu_ctl --device "/dev/alixpu_ppu$CARD"
  --mount "type=bind,src=$SCRIPTS,dst=/case-scripts,readonly"
  -e CUDA_VISIBLE_DEVICES=0 -e NCCL_SOCKET_IFNAME=lo
  --entrypoint /bin/bash)
verify_mapping() {
  local id="$1" phase="$2" mapped
  mapped="$(docker inspect --format '{{if .HostConfig.Privileged}}privileged{{else}}{{range .HostConfig.Devices}}{{println .PathOnHost .PathInContainer .CgroupPermissions}}{{end}}{{end}}' "$id")"
  printf '%s\n' "$mapped" > "$LOG/$phase.devices.txt"
  [[ "$mapped" == "$(printf '/dev/alixpu /dev/alixpu rwm\n/dev/alixpu_ctl /dev/alixpu_ctl rwm\n/dev/alixpu_ppu%s /dev/alixpu_ppu%s rwm' "$CARD" "$CARD")" ]]
}
recheck_card() {
  python3 "$SCRIPTS/inventory.py" snapshot "$LOG" "$1"
  python3 "$SCRIPTS/inventory.py" select "$LOG/$1.inventory.json" "$CARD" > /dev/null
}

STAGE=device_probe
DETAIL='最小 PyTorch 探针启动或同步失败'
PROBE="$(docker create --name "$RUN_ID-probe" "${common[@]}" "$IMAGE_ID" /case-scripts/container.sh probe)"
verify_mapping "$PROBE" probe
recheck_card pre-probe
TOUCHED_CARD=1
probe_rc=0
timeout --kill-after=3s 70s docker start -a "$PROBE" > "$LOG/probe.log" 2>&1 || probe_rc=$?
printf '%s\n' "$probe_rc" > "$LOG/probe-exit-code.txt"
[[ "$probe_rc" == 0 && "$(docker inspect --format '{{.State.ExitCode}}' "$PROBE")" == 0 ]] \
  && grep -q '^PPU_PROBE_PASS ' "$LOG/probe.log" || fail_at ERROR "$DETAIL"
timeout 20s docker rm "$PROBE" >> "$LOG/cleanup.log" 2>&1
record device_probe PASS

STAGE=service_start
DETAIL='vLLM 服务未就绪'
mkdir -p "$LOG"/{tmp,cache}
SERVICE="$(docker create --name "$RUN_ID-serve" "${common[@]}" --shm-size 2g \
  --mount "type=bind,src=$(realpath "$FM"),dst=/flagmemory,readonly" \
  --mount "type=bind,src=$(realpath "$MODEL"),dst=/model,readonly" \
  --mount "type=bind,src=$LOG,dst=/case-out" -e TMPDIR=/case-out/tmp \
  -e XDG_CACHE_HOME=/case-out/cache -e HF_HOME=/case-out/cache/huggingface \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONUNBUFFERED=1 \
  "$IMAGE_ID" /case-scripts/container.sh serve)"
verify_mapping "$SERVICE" service
recheck_card pre-serve
docker start "$SERVICE"
timeout --kill-after=3s 915s docker exec "$SERVICE" python -u /case-scripts/request.py ready \
  > "$LOG/ready.log" 2>&1
record service_start PASS

STAGE=inference
DETAIL='生成请求未返回正常 completion'
timeout --kill-after=3s 130s docker exec "$SERVICE" python -u /case-scripts/request.py infer \
  > "$LOG/inference.log" 2>&1 || fail_at FAIL "$DETAIL"
record inference PASS

STAGE=connector
DETAIL='生成响应成功，但缺少本次请求的调度或正块数换出检查点'
timeout --kill-after=3s 40s docker exec "$SERVICE" python -u /case-scripts/request.py connector \
  > "$LOG/connector.log" 2>&1 || fail_at FAIL "$DETAIL"
record connector PASS

STAGE=complete
RESULT=PASS
DETAIL='生成响应正常，且观察到请求期调度与 KV 换出'
