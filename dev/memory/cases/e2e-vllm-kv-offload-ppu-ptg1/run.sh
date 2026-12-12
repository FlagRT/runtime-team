#!/usr/bin/env bash
# PTG_1 single-card reproduction. The FlagMemory RUNBOOK pins the vLLM 0.24
# image and startup path. The common 0.19 image does not support this connector.
# Optional: PPU_CARD, MODEL_DIR, PPU_MEMORY_UTILIZATION, PPU_SERVE_IMAGE_ID.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(cd -- "$here/../../../.." && pwd)
work=/tmp/xliu969-ppu-ptg1-e2e-20261208
image_repo=harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540
image_ref="$image_repo@sha256:399937f1d77a0565ffcfae386d6abc0b9f4f16b1546e9ae46f49d7d75355bb03"
expected_id=sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527
probe_image_ref=flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-x86_64
expected_fm=3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6
local_serve_image_id=${PPU_SERVE_IMAGE_ID:-}
requested_card=${PPU_CARD:-auto}
model=${MODEL_DIR:-}
memory_util=${PPU_MEMORY_UTILIZATION:-0.40}
fm="$root/FlagMemory"

[[ -d $work && -O $work && $(findmnt -n -o TARGET -T "$work") == /tmp ]] || {
    echo 'PTG_1 的任务目录及独立 /tmp 挂载不可用' >&2
    exit 2
}
exec 9>"$work/.ppu-e2e.lock"
flock -n 9 || { echo '同一 checkout 已有运行中的 PPU case' >&2; exit 2; }
out=$(mktemp -d "$work/run-$(date +%Y%m%d-%H%M%S)-XXXXXX")
name="xliu969-ptg1-kv-$(basename "$out")"
label="org.flagrt.ptg1-run=$name"
exec > >(tee "$out/run.log") 2>&1
printf '日志目录 %s\n' "$out"

stage=card_preflight
reason='选卡前置检查未完成'
result=ERROR
probe_rc=
card= bus= node= image_id= probe_image_id= attempted=0
checks="$out/checks.txt"
: > "$checks"
mark() { printf '%s %s\n' "$1" PASS >> "$checks"; }

finish() {
    trap - EXIT
    set +e
    local cleanup=PASS after=PASS remaining kind owned
    if [[ $attempted == 1 ]]; then
        for kind in serve probe; do
            owned=$(docker inspect --type container --format '{{index .Config.Labels "org.flagrt.ptg1-run"}}' "$name-$kind" 2>/dev/null)
            if [[ $owned == "$name" ]]; then
                docker logs "$name-$kind" > "$out/$kind-container.log" 2>&1
                docker stop -t 10 "$name-$kind" >> "$out/cleanup.log" 2>&1
                docker rm -f -v "$name-$kind" >> "$out/cleanup.log" 2>&1 || cleanup=ERROR
            fi
        done
    fi
    remaining=$(docker ps -a --filter "label=$label" --format '{{.ID}} {{.Names}}') || cleanup=ERROR
    printf '%s' "$remaining" > "$out/own-containers-after.txt"
    [[ -z $remaining ]] || cleanup=ERROR
    if [[ -n $card ]]; then
        local usage
        for _ in $(seq 1 12); do
            usage=$(ppu-smi --query-ppu=memory.used,utilization.ppu \
                --format=csv,noheader,nounits -i "$bus" 2>/dev/null)
            [[ $usage == "2, 0" || $usage == "0, 0" ]] && break
            sleep 2
        done
    fi
    python3 "$here/scripts/snapshot.py" "$out/after" || after=ERROR
    if [[ -n $card && $after == PASS ]]; then
        python3 - "$out/after/cards.json" "$card" "$bus" <<'PY' || cleanup=ERROR
import json
import sys

cards = json.load(open(sys.argv[1]))
card = next(item for item in cards if str(item["index"]) == sys.argv[2])
assert card["bus_id"] == sys.argv[3]
assert card["used_mib"] <= 2 and card["utilization_percent"] == 0 and not card["has_process"], card
PY
    fi
    if [[ $cleanup != PASS || $after != PASS ]]; then
        result=ERROR
        reason="$reason；清理或收尾快照复核有异常"
    fi
    python3 - "$out" "$here/evidence" "$result" "$stage" "$reason" "$requested_card" \
        "$card" "$bus" "$node" "$image_ref" "$image_id" "$probe_rc" "$cleanup" "$after" \
        "$attempted" "$model" "$probe_image_id" "$local_serve_image_id" "$(git -C "$root" rev-parse HEAD)" "$(git -C "$fm" rev-parse HEAD)" <<'PY'
from datetime import datetime
import json
from pathlib import Path
import sys

(out, evidence, result, stage, reason, requested, card, bus, node, image_ref,
 image_id, probe_rc, cleanup, after, attempted, model, probe_image_id, local_serve_image_id, head, fm) = sys.argv[1:]
out, evidence = Path(out), Path(evidence)
checks = dict(line.split() for line in (out / "checks.txt").read_text().splitlines())
before = out / "before" / "cards.json"
cards = json.loads(before.read_text()) if before.exists() else []
summary = {
    "schema": "flagrt.case-summary/v1", "case": "e2e-vllm-kv-offload-ppu-ptg1",
    "result": result, "stage": stage, "reason": reason, "target": "PTG_1",
    "recorded_at": datetime.now().astimezone().isoformat(), "log_dir": str(out),
    "runtime_team_head_at_run": head, "flagmemory_head": fm,
    "image": {
        "runbook_digest_ref": image_ref, "used_id": image_id or None,
        "local_override_id": local_serve_image_id or None,
    },
    "probe_image_id": probe_image_id or None,
    "model": model or None,
    "requested_card": requested, "selected_card": int(card) if card else None,
    "bus_id": bus or None, "device": node or None,
    "idle_indices_before": [c["index"] for c in cards if c["used_mib"] <= 2
                            and c["utilization_percent"] == 0 and not c["has_process"]],
    "containers_with_explicit_device_mapping": sorted({
        name for c in cards for name in c["containers_with_explicit_mapping"]
    }),
    "probe_exit_code": int(probe_rc) if probe_rc else None,
    "container_launch_attempted": attempted == "1",
    "checks": {name: checks.get(name, "NOT_RUN") for name in (
        "card_preflight", "image_check", "device_probe", "environment",
        "service_ready", "inference", "scheduler_log", "dma_store_log"
    )},
    "cleanup": cleanup, "after_snapshot": after,
}
if stage in summary["checks"] and result != "PASS":
    if summary["checks"][stage] != "PASS":
        summary["checks"][stage] = result
formatted = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
(out / "summary.json").write_text(formatted)
temporary = evidence / ("summary.json." + out.name)
temporary.write_text(formatted)
temporary.replace(evidence / "summary.json")
PY
    if [[ $? != 0 ]]; then result=ERROR; fi
    echo "overall: $result"
    case "$result" in PASS) exit 0 ;; FAIL) exit 1 ;; *) exit 2 ;; esac
}
trap finish EXIT
trap 'exit 2' HUP INT TERM

reason='现场快照采集失败'
if ! selected=$(python3 "$here/scripts/snapshot.py" "$out/before" "$requested_card"); then
    if [[ -s $out/before/cards.json ]]; then
        reason='没有同时满足空闲基线及无其他容器显式映射条件的 PPU'
    fi
    exit 2
fi
read -r card bus node <<< "$selected"
mark card_preflight

stage=device_probe
reason='Docker 数据目录或本地探针镜像不可用'
docker_root=$(docker info --format '{{.DockerRootDir}}')
case "$(findmnt -n -o TARGET -T "$docker_root")" in
    /tmp|/bmcp_lvm_fs) ;;
    *) echo "Docker 数据目录不在获准的数据盘：$docker_root"; exit 2 ;;
esac
probe_image_id=$(docker image inspect --format '{{.Id}}' "$probe_image_ref")
printf '%s %s\n' "$probe_image_ref" "$probe_image_id" > "$out/probe-image.txt"

common=(
    --label "$label" --network none --entrypoint /bin/bash --shm-size 2g
    --device=/dev/alixpu --device=/dev/alixpu_ctl "--device=$node"
    --env CUDA_VISIBLE_DEVICES=0 --env "PPU_MEMORY_UTILIZATION=$memory_util"
    --mount "type=bind,src=$out,dst=/tmp"
    --mount "type=bind,src=$here/scripts,dst=/case,readonly"
)

stage=device_probe
reason='纯 PyTorch 设备探针失败或超时'
[[ $(python3 "$here/scripts/snapshot.py" "$out/pre-probe" "$card") == "$selected" ]]
attempted=1
timeout --kill-after=5s 75s docker run --rm --pull never --name "$name-probe" "${common[@]}" \
    "$probe_image_id" /case/in_container.sh probe > "$out/device-probe.log" 2>&1 \
    && probe_rc=0 || probe_rc=$?
cat "$out/device-probe.log"
[[ $probe_rc == 0 ]]
grep -Fxq PYTORCH_PPU_PROBE_PASS "$out/device-probe.log"
mark device_probe

stage=image_check
reason='FlagMemory checkout 或服务镜像检查未通过'
[[ $(git -C "$fm" rev-parse HEAD) == "$expected_fm" && -z $(git -C "$fm" status --porcelain) ]]
if [[ -n $local_serve_image_id ]]; then
    [[ $local_serve_image_id =~ ^sha256:[0-9a-f]{64}$ ]]
    image_id=$(docker image inspect --format '{{.Id}}' "$local_serve_image_id")
    [[ $image_id == "$local_serve_image_id" ]]
    printf 'local image override %s\n' "$image_id" > "$out/image.txt"
else
    if ! docker image inspect "$image_ref" >/dev/null 2>&1; then
        if ! timeout --kill-after=15s 900s docker pull "$image_ref" > "$out/image-pull.log" 2>&1; then
            cat "$out/image-pull.log"
            exit 2
        fi
    fi
    image_id=$(docker image inspect --format '{{.Id}}' "$image_ref")
    printf '%s %s\n' "$image_ref" "$image_id" > "$out/image.txt"
    [[ $image_id == "$expected_id" ]]
fi
mark image_check

stage=environment
reason='模型路径、探针后卡状态或服务容器启动检查未通过'
[[ -n $model ]] || { echo '请用 MODEL_DIR 指定本机的生成模型目录'; exit 2; }
model=$(realpath -e -- "$model")
[[ -f $model/config.json && -r $model/config.json ]]
[[ $(python3 "$here/scripts/snapshot.py" "$out/pre-serve" "$card") == "$selected" ]]
docker run -d --pull never --name "$name-serve" "${common[@]}" \
    --mount "type=bind,src=$fm,dst=/flagmemory,readonly" \
    --mount "type=bind,src=$model,dst=/model,readonly" \
    "$image_id" /case/in_container.sh serve > "$out/service-container.id"
docker inspect --format '{{.Name}} {{.Image}} {{.HostConfig.Privileged}} {{json .HostConfig.Devices}}' \
    "$name-serve" > "$out/service-device-map.txt"
mark environment

stage=service_ready
reason='vLLM 服务未达到 HTTP 就绪'
timeout --kill-after=5s 915s docker exec "$name-serve" python3 /case/request.py ready \
    > "$out/ready.log" 2>&1
mark service_ready

result=FAIL
stage=inference
reason='真实生成请求未返回正常输出'
timeout --kill-after=5s 190s docker exec "$name-serve" python3 /case/request.py infer \
    > "$out/inference.log" 2>&1
mark inference

stage=scheduler_log
reason='请求后未在服务日志中找到 PPU connector 的调度轨迹'
for _ in $(seq 1 15); do
    docker logs "$name-serve" > "$out/serve.log" 2>&1
    if grep -aFq '[PpuOffload-SCHED]' "$out/serve.log" && \
        grep -aEq '\[PpuOffload-DMA\] store blocks=[1-9][0-9]*' "$out/serve.log"; then
        break
    fi
    sleep 1
done
grep -aE 'PpuSimpleCPUOffloadConnector|\[PpuOffload-(SCHED|DMA)\]' "$out/serve.log" \
    > "$out/connector-checkpoints.log"
grep -aFq '[PpuOffload-SCHED]' "$out/connector-checkpoints.log"
mark scheduler_log

stage=dma_store_log
reason='真实推理后未观测到正块数的 D2H 换出'
grep -aEq '\[PpuOffload-DMA\] store blocks=[1-9][0-9]*' "$out/connector-checkpoints.log"
mark dma_store_log

stage=complete
reason='收到正常生成响应并观测到 connector 调度和 D2H 请求'
result=PASS
