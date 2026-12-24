#!/usr/bin/env bash
# 两个 FlagMemory 昇腾真卡样例共用的宿主执行体。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../../.." && pwd)"
CASE="$1"
EXPECT_TOTAL="$2"
CASE_SCRIPT="$3"
ENV_DIR=dev/images/ascend-train-comm/v4/env/v0
export WORKSPACE_ROOT="${FLAGRT_WORKSPACE_ROOT:-$ROOT}"
export FLAGRT_WORKSPACE_ROOT="$WORKSPACE_ROOT"

if [[ ! "${TRAIN_DIE_A:-}" =~ ^(0|[1-9][0-9]?)$ || ! "${TRAIN_DIE_B:-}" =~ ^(0|[1-9][0-9]?)$ ||
      "$TRAIN_DIE_A" == "$TRAIN_DIE_B" ]]; then
  echo "usage: TRAIN_DIE_A=<die> TRAIN_DIE_B=<other-die> bash dev/memory/cases/$CASE/run.sh" >&2
  exit 2
fi
export TRAIN_DIE_A TRAIN_DIE_B
cd "$ROOT"
LOG_DIR="$(mktemp -d "/tmp/$CASE-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
PROJECT="$(basename "$LOG_DIR" | tr '[:upper:]' '[:lower:]')"
CONTAINER="$PROJECT-910c"
export CASE_PYTEST_RUNNER="$HERE/pytest_baked.py"
export CASE_RUN_CONTAINER="$CONTAINER" CASE_RUN_TOKEN="$LOG_DIR"
exec > >(tee -a "$LOG_DIR/run.log") 2>&1

cleanup() {
  local rc=$? owned= probe=
  set +e
  if [[ "$started" == 1 ]]; then
    owned="$(docker inspect --type container \
      --format '{{if eq (index .Config.Labels "io.flagrt.case-run") "'"$LOG_DIR"'"}}{{.Id}}{{end}}' \
      "$CONTAINER" 2>/dev/null)"
    if [[ -n "$owned" ]]; then
      if docker rm -f "$owned" >/dev/null && ! docker inspect --type container "$owned" >/dev/null 2>&1; then
        echo "[PASS] 本样例容器已清理: $CONTAINER ($owned)"
      else
        echo "[FAIL] 本样例容器清理失败: $CONTAINER ($owned)"
        rc=1
      fi
    fi
    for probe in $(docker ps -aq --filter "label=io.flagrt.device-probe=$LOG_DIR"); do
      if ! docker rm -f "$probe" >/dev/null && docker inspect "$probe" >/dev/null 2>&1; then
        echo "[FAIL] 本样例开设备探针容器清理失败: $probe"
        rc=1
      fi
    done
    npu-smi info > "$LOG_DIR/npu-smi-after.txt" 2>&1
    awk -v a="$TRAIN_DIE_A" -v b="$TRAIN_DIE_B" \
      '$1 == "|" && ($3 == a || $3 == b) && $4 == "|" && $5 ~ /:/ {print "[INFO] 收尾 die:", $0}' \
      "$LOG_DIR/npu-smi-after.txt"
  fi
  if [[ "$rc" == 0 ]]; then echo "overall: PASS"; else echo "overall: FAIL"; fi
  echo "完整日志: $LOG_DIR"
  exit "$rc"
}
started=0
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "== $CASE $(date -Is) die=$TRAIN_DIE_A/$TRAIN_DIE_B log=$LOG_DIR"
# 作为发版证据的验收，组件仓检出必须等于该组件的发布提交。
# FlagRT/FlagMemory 的 v0.3.0 发布标签解引用到此提交。
readonly TEST_RELEASE_COMMIT=58e60a94929e8920166fe634b1709290fef1bf4f
CASE_TEST_REPO="$(realpath -e "${FLAGMEMORY_TEST_REPO:-$WORKSPACE_ROOT/FlagMemory}")" || exit 2
export CASE_TEST_REPO
TEST_COMMIT="$(git -C "$CASE_TEST_REPO" rev-parse --verify HEAD)" || exit 2
if [[ "$(git -C "$CASE_TEST_REPO" rev-parse --show-toplevel)" != "$CASE_TEST_REPO" ||
      -n "$(git -C "$CASE_TEST_REPO" status --porcelain -- pyproject.toml tests)" ]]; then
  echo "[FAIL] FlagMemory 测试目录和 pytest 配置须来自干净的组件仓检出: $CASE_TEST_REPO" >&2
  exit 2
fi
if [[ "$TEST_COMMIT" != "$TEST_RELEASE_COMMIT" ]]; then
  printf '[FAIL] FlagMemory 检出 HEAD=%s 与登记的发布提交不一致（v0.3.0=%s），拒绝执行。\n' \
    "$TEST_COMMIT" "$TEST_RELEASE_COMMIT" >&2
  exit 2
fi
echo "[PASS] FlagMemory 检出 HEAD 与发布提交 v0.3.0 一致: $TEST_COMMIT"
echo "[INFO] 只读挂载组件仓测试文件 FlagRT/FlagMemory@$TEST_COMMIT"

readarray -t image < <(python3 - "$ENV_DIR" <<'PY'
import json
from pathlib import Path
import sys
import yaml

env_dir = Path(sys.argv[1])
env = yaml.safe_load((env_dir / "env.baseline.yaml").read_text())
image = yaml.safe_load((env_dir / env["image"]["baseline"]).read_text())
if env.get("env_packages") or any(env["image"][k] != image["image"][k] for k in ("id", "ref")):
    sys.exit("运行环境须引用同一镜像基线且无环境层包")
print(image["image"]["id"])
print(json.dumps({p["name"]: p["version"] for p in image["baked_packages"]}))
PY
)
[[ "${#image[@]}" == 2 ]] || exit 2
# 本运行环境没有 env_packages。使用 up.sh --strict 的同一基线工具前后核对，
# Compose 叠加只读测试挂载与本次专用容器名，并等到 FlagCX 装配完成。
python3 dev/lib/baseline.py check "$ENV_DIR" || exit 2
cat > "$LOG_DIR/compose.case.yml" <<'YAML'
services:
  runtime-dev:
    container_name: ${CASE_RUN_CONTAINER:?}
    environment:
      PYTHONSAFEPATH: '1'
    labels:
      io.flagrt.case-run: ${CASE_RUN_TOKEN:?}
    volumes:
      - ${CASE_TEST_REPO:?}:/workspace/FlagMemory:ro
      - ${CASE_PYTEST_RUNNER:?}:/opt/flagrt-case/pytest_baked.py:ro
YAML
compose=(docker compose -p "$PROJECT" -f "$ENV_DIR/docker-compose.yml" -f "$LOG_DIR/compose.case.yml")
if docker inspect --type container "$CONTAINER" >/dev/null 2>&1; then
  echo "[FAIL] 本样例容器名已被使用: $CONTAINER"
  exit 2
fi
started=1
python3 "$HERE/ascend_preflight.py" "$LOG_DIR" "${image[0]}" "$TRAIN_DIE_A" "$TRAIN_DIE_B" || exit 2
if ! "${compose[@]}" up -d --no-recreate --wait --wait-timeout 300; then
  "${compose[@]}" logs --no-color > "$LOG_DIR/compose.log" 2>&1 || true
  tail -20 "$LOG_DIR/compose.log"
  exit 2
fi
docker inspect --type container --format '{"Id":{{json .Id}},"Image":{{json .Image}},"Mounts":{{json .Mounts}}}' \
  "$CONTAINER" > "$LOG_DIR/container-inspect.json"
got="$(docker inspect --type container --format '{{.Image}}' "$CONTAINER")"
[[ "$got" == "${image[0]}" ]] || { echo "[FAIL] 容器实际镜像 id=$got，预期 ${image[0]}"; exit 2; }
echo "[PASS] 容器实际镜像 id=$got"
docker inspect --format '{{range .Mounts}}{{println .Destination .RW}}{{end}}' "$CONTAINER" \
  | tee "$LOG_DIR/mounts.txt"
python3 dev/lib/baseline.py check "$ENV_DIR" || exit 2

pytest_rc=0
docker exec -i -e "FLAGRT_BAKED_VERSIONS=${image[1]}" "$CONTAINER" bash -s \
  < "$CASE_SCRIPT" || pytest_rc=$?
docker cp "$CONTAINER:/tmp/flagrt-case-evidence/." "$LOG_DIR" || exit 1
python3 "$HERE/junit_to_summary.py" "$CASE" "$EXPECT_TOTAL" "$ENV_DIR" "$LOG_DIR" \
  "$ROOT/dev/memory/cases/$CASE/evidence/summary.json" "$TEST_COMMIT" "$pytest_rc"
