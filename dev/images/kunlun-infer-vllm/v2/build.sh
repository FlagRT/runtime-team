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
PATCH_FILE=assets/vllm-plugin-fl-pooling-dispatch.patch
PATCH_SHA=7dec461e22e47df41f21fcff2634c1466663ec008d1c6e2965680ee39e4fea14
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

# 插件补丁是入仓的构建输入（不是取回件）：只校验，不取回。
verify_input "$PATCH_SHA" "$HERE/$PATCH_FILE"
if [[ "$CTX" != "$HERE" ]]; then
  cp -- "$HERE/$PATCH_FILE" "$CTX/$PATCH_FILE"
  verify_input "$PATCH_SHA" "$CTX/$PATCH_FILE"
fi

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
# 厂商底座有镜像仓摘要，配方以 digest 形式固定父镜像：构建前核对本机解析到的镜像确实带该摘要。
expected_parent_digest="sha256:e180a0dd4267ebdfbce4ea5434710870a6ea7e96118457538cc02442907d54b1"
if [[ "$PARENT_IMAGE" != *"@$expected_parent_digest" ]]; then
  printf '父镜像引用未按登记摘要固定: %s\n' "$PARENT_IMAGE" >&2
  exit 1
fi
actual_parent_digests="$(docker image inspect --format '{{join .RepoDigests "\n"}}' "$PARENT_IMAGE")"
if ! grep -qxF "${PARENT_IMAGE%@*}@$expected_parent_digest" <<<"$actual_parent_digests"; then
  printf '父镜像 %s 的镜像仓摘要不符: 预期 %s，实测\n%s\n' \
    "${PARENT_IMAGE%@*}" "$expected_parent_digest" "$actual_parent_digests" >&2
  exit 1
fi

DOCKER_BUILDKIT=0 docker build --network=none \
  -f "$RECIPE" \
  --build-arg "PARENT_IMAGE=$PARENT_IMAGE" \
  --build-arg "PYTHON_BIN=$PYTHON_BIN" \
  -t flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64 "$CTX"

printf '%s\n' '构建后验收、基线导出和归档操作见 REBUILD.md。'
