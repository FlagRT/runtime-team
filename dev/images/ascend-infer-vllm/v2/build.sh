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
expected_parent_id="sha256:2e56022ae5b39930e6df12cbd69cece9156adf2a2a1136952f87c1ef0960315f"
actual_parent_id="$(docker image inspect --format '{{.Id}}' "$PARENT_IMAGE")"
if [[ "$actual_parent_id" != "$expected_parent_id" ]]; then
  printf '父镜像 %s ID 不符: 预期 %s，实测 %s\n' "$PARENT_IMAGE" "$expected_parent_id" "$actual_parent_id" >&2
  exit 1
fi

expected_digest="sha256:5cf8a2b6db8b06eb1bc7fc7d191d667aebf2b197351bdba13f776918c11ec7a7"
parent_repo_digests="$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$PARENT_IMAGE")"
if ! grep -Fq "@$expected_digest" <<< "$parent_repo_digests"; then
  printf '父镜像 %s 缺少已登记的 registry digest %s\n' "$PARENT_IMAGE" "$expected_digest" >&2
  exit 1
fi

DOCKER_BUILDKIT=0 docker build --network=none \
  -f "$RECIPE" \
  --build-arg "PARENT_IMAGE=$PARENT_IMAGE" \
  --build-arg "PYTHON_BIN=$PYTHON_BIN" \
  -t flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64 "$CTX"

printf '%s\n' '构建后验收、基线导出和归档操作见 REBUILD.md。'
