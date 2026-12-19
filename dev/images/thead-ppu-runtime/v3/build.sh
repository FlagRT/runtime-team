#!/usr/bin/env bash
# 用法: build.sh [--prepare-only] [构建上下文目录]
# 默认上下文为本版本目录。可用 PARENT_IMAGE、PYTHON_BIN 覆盖配方默认值。
# --prepare-only 只备齐 wheel 并校验，按需复制到指定上下文。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREPARE_ONLY=0
if [[ "${1:-}" == "--prepare-only" ]]; then
  PREPARE_ONLY=1
  shift
fi
if (( $# > 1 )) || [[ "${1:-}" == -* ]]; then
  echo "用法: build.sh [--prepare-only] [构建上下文目录]" >&2
  exit 2
fi

mkdir -p -- "${1:-$HERE}"
CTX="$(cd "${1:-$HERE}" && pwd)"
RECIPE="$HERE/Dockerfile.repro"
WHEEL_DIR="$HERE/assets/wheels"
mkdir -p -- "$WHEEL_DIR" "$CTX/assets/wheels"

# 在版本目录保留校验后的 wheel，baseline.py 从这里识别并离线复核。
verify_wheel() {
  printf '%s  %s\n' "$1" "$2" | sha256sum --check --strict
}

fetch_wheel() (
  set -e
  local sha="$1" destination="$2" url="$3" tmp
  tmp="$(mktemp "$destination.partial.XXXXXX")"
  trap 'rm -f -- "$tmp"' EXIT
  curl --fail --silent --show-error --location --connect-timeout 20 --max-time 120 "$url" -o "$tmp"
  verify_wheel "$sha" "$tmp"
  mv -- "$tmp" "$destination"
)

while read -r sha file url; do
  if [[ ! -f "$WHEEL_DIR/$file" ]]; then
    fetch_wheel "$sha" "$WHEEL_DIR/$file" "$url"
  fi
  verify_wheel "$sha" "$WHEEL_DIR/$file"
  if [[ "$CTX" != "$HERE" ]]; then
    cp -- "$WHEEL_DIR/$file" "$CTX/assets/wheels/$file"
    verify_wheel "$sha" "$CTX/assets/wheels/$file"
  fi
done < "$HERE/assets/wheels.lock"

if [[ "$CTX" != "$HERE" ]]; then
  cp -- "$RECIPE" "$CTX/Dockerfile"
  RECIPE="$CTX/Dockerfile"
fi
if (( PREPARE_ONLY )); then
  printf '构建上下文已就绪: %s\n' "$CTX"
  exit 0
fi

PARENT_IMAGE="${PARENT_IMAGE:-$(sed -n 's/^ARG PARENT_IMAGE=//p' "$RECIPE")}"
PYTHON_BIN="${PYTHON_BIN:-$(sed -n 's/^ARG PYTHON_BIN=//p' "$RECIPE")}"
if [[ "$PYTHON_BIN" != /* ]]; then
  echo "PYTHON_BIN 必须是镜像内解释器的绝对路径" >&2
  exit 2
fi
expected_parent_id="sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527"
actual_parent_id="$(docker image inspect --format '{{.Id}}' "$PARENT_IMAGE")"
if [[ "$actual_parent_id" != "$expected_parent_id" ]]; then
  printf '父镜像 %s ID 不符: 预期 %s，实测 %s\n' "$PARENT_IMAGE" "$expected_parent_id" "$actual_parent_id" >&2
  exit 1
fi

DOCKER_BUILDKIT=0 docker build --network=none \
  -f "$RECIPE" \
  --build-arg "PARENT_IMAGE=$PARENT_IMAGE" \
  --build-arg "PYTHON_BIN=$PYTHON_BIN" \
  -t flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64 "$CTX"

printf '%s\n' '构建后验收、基线导出和归档操作见 REBUILD.md。'
