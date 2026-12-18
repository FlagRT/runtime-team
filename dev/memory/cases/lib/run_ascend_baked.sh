#!/usr/bin/env bash
# 两个 FlagMemory 昇腾真卡样例共用的宿主执行体。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../../.." && pwd)"
CASE="$1"
EXPECT_TOTAL="$2"
CASE_SCRIPT="$3"
ENV_DIR=dev/images/ascend-train-comm/v4/env/v1
TEST_REF=v0.3.0
TEST_COMMIT=58e60a94929e8920166fe634b1709290fef1bf4f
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
INPUT_DIR="$LOG_DIR/test-input"
PROJECT="$(basename "$LOG_DIR" | tr '[:upper:]' '[:lower:]')"
CONTAINER="$PROJECT-910c"
export CASE_TEST_INPUT="$INPUT_DIR" CASE_PYTEST_RUNNER="$HERE/pytest_baked.py"
export CASE_RUN_CONTAINER="$CONTAINER" CASE_RUN_TOKEN="$LOG_DIR"
exec > >(tee -a "$LOG_DIR/run.log") 2>&1

cleanup() {
  local rc=$? owned=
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
# 发布提交中的测试文件独立取证。避免读取工作区内同名的未跟踪仓。
src="${FLAGMEMORY_TEST_REPO:-$LOG_DIR/FlagMemory.git}"
if [[ -z "${FLAGMEMORY_TEST_REPO:-}" ]]; then
  GIT_TERMINAL_PROMPT=0 git clone --bare --depth 1 --branch "$TEST_REF" \
    https://github.com/FlagRT/FlagMemory.git "$src" || exit 2
fi
# 仓根和同名包目录一并挂载时，Python 当前目录及上游 conftest 加入的根目录
# 都会遮蔽镜像 wheel。只归档选中的 tests 路径和 pytest 配置，独立只读挂载。
mkdir "$INPUT_DIR"
git -C "$src" archive --format=tar "$TEST_COMMIT" -- pyproject.toml tests/conftest.py \
  tests/pool/conftest.py tests/pool/fakes.py tests/pool/ascend_test_adapter.py \
  tests/pool/test_pool_realcard.py tests/pool/test_pool_ascend_realcard.py \
  | tar -xf - -C "$INPUT_DIR" || exit 2
echo "[INFO] 测试文件 FlagRT/FlagMemory@$TEST_COMMIT"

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
    labels:
      io.flagrt.case-run: ${CASE_RUN_TOKEN:?}
    volumes:
      - ${CASE_TEST_INPUT:?}:/opt/flagmemory-tests:ro
      - ${CASE_PYTEST_RUNNER:?}:/opt/flagrt-case/pytest_baked.py:ro
YAML
compose=(docker compose -p "$PROJECT" -f "$ENV_DIR/docker-compose.yml" -f "$LOG_DIR/compose.case.yml")
if docker inspect --type container "$CONTAINER" >/dev/null 2>&1; then
  echo "[FAIL] 本样例容器名已被使用: $CONTAINER"
  exit 2
fi
python3 "$HERE/ascend_preflight.py" "$LOG_DIR" "$TRAIN_DIE_A" "$TRAIN_DIE_B" || exit 2
started=1
if ! "${compose[@]}" up -d --no-recreate --wait --wait-timeout 300; then
  "${compose[@]}" logs --no-color > "$LOG_DIR/compose.log" 2>&1 || true
  tail -20 "$LOG_DIR/compose.log"
  exit 2
fi
got="$(docker inspect --type container --format '{{.Image}}' "$CONTAINER")"
[[ "$got" == "${image[0]}" ]] || { echo "[FAIL] 容器实际镜像 id=$got，预期 ${image[0]}"; exit 2; }
echo "[PASS] 容器实际镜像 id=$got"
docker inspect --format '{{range .Mounts}}{{println .Destination .RW}}{{end}}' "$CONTAINER" \
  | tee "$LOG_DIR/mounts.txt"
python3 dev/lib/baseline.py check "$ENV_DIR" || exit 2

pytest_rc=0
docker exec -i -e "FLAGRT_BAKED_VERSIONS=${image[1]}" "$CONTAINER" bash -s \
  < "$CASE_SCRIPT" || pytest_rc=$?
docker cp "$CONTAINER:/tmp/flagrt-case-evidence/." "$LOG_DIR" || true
python3 "$HERE/junit_to_summary.py" "$CASE" "$EXPECT_TOTAL" "$ENV_DIR" "$LOG_DIR" \
  "$ROOT/dev/memory/cases/$CASE/evidence/summary.json" "$TEST_COMMIT" "$pytest_rc"
