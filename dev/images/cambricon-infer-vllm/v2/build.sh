#!/usr/bin/env bash
# 用法: build.sh [--prepare-only] [构建上下文目录]
# 默认上下文为本版本目录。可用 PARENT_IMAGE、PYTHON_BIN 覆盖配方默认值。
# --prepare-only 只备齐构建输入（取回、校验），按需复制到指定上下文。
# 构建输入已在版本目录时只校验，缺件才按锁定清单的直链取回；无外网的构建机须事先放入文件。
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
ASSETS="$HERE/assets"
WHEEL_DIR="$ASSETS/wheels"
mkdir -p -- "$WHEEL_DIR" "$CTX/assets/wheels"

# 清单每行：SHA-256、文件、直链，# 开头的行是说明。文件相对 assets/ 记；wheel 只记文件名，位于 assets/wheels/。
# 在版本目录保留校验后的输入，baseline.py 从 assets/wheels/ 识别 wheel 并离线复核。
verify_input() {
  printf '%s  %s\n' "$1" "$2" | sha256sum --check --strict
}

fetch_input() (
  set -e
  local sha="$1" destination="$2" url="$3" tmp
  tmp="$(mktemp "$destination.partial.XXXXXX")"
  trap 'rm -f -- "$tmp"' EXIT
  curl --fail --silent --show-error --location --connect-timeout 20 --max-time 300 "$url" -o "$tmp"
  verify_input "$sha" "$tmp"
  mv -- "$tmp" "$destination"
)

while read -r sha file url; do
  if [[ -z "$sha" || "$sha" == \#* ]]; then
    continue
  fi
  if [[ "$file" != *.whl ]]; then
    echo "锁定清单里有不认识的构建输入: $file" >&2
    exit 2
  fi
  file="wheels/$file"
  if [[ ! -f "$ASSETS/$file" ]]; then
    fetch_input "$sha" "$ASSETS/$file" "$url"
  fi
  verify_input "$sha" "$ASSETS/$file"
  if [[ "$CTX" != "$HERE" ]]; then
    cp -- "$ASSETS/$file" "$CTX/assets/$file"
    verify_input "$sha" "$CTX/assets/$file"
  fi
done < "$ASSETS/wheels.lock"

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
expected_parent_id="sha256:b9e29a59ee629068740a6344d21e448079fd4c6788a6317aeb857e9ca21a471f"
actual_parent_id="$(docker image inspect --format '{{.Id}}' "$PARENT_IMAGE")"
if [[ "$actual_parent_id" != "$expected_parent_id" ]]; then
  printf '父镜像 %s ID 不符: 预期 %s，实测 %s\n' "$PARENT_IMAGE" "$expected_parent_id" "$actual_parent_id" >&2
  exit 1
fi

DOCKER_BUILDKIT=0 docker build --network=none \
  -f "$RECIPE" \
  --build-arg "PARENT_IMAGE=$PARENT_IMAGE" \
  --build-arg "PYTHON_BIN=$PYTHON_BIN" \
  -t flagrt/cambricon-infer-vllm:2.3.0-0.3.0-neuware4.7.2-py312-vllm0.24.0-pluginfl0.3.0-torch2.11-torchmlu1.33.1-components-v2-x86_64 "$CTX"

printf '%s\n' '构建后验收、基线导出和归档操作见 REBUILD.md。'
