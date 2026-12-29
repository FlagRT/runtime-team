#!/usr/bin/env bash
# 用法: build.sh [--prepare-only] [构建上下文目录]
# 默认上下文为本版本目录。可用 PARENT_IMAGE、PYTHON_BIN 覆盖配方默认值。
# --prepare-only 只备齐构建输入（取回、校验、解包），按需复制到指定上下文。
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
PLUGIN_NAME=vllm-plugin-FL
mkdir -p -- "$WHEEL_DIR" "$ASSETS/src" "$CTX/assets/wheels"

# 插件源码按配方声明的提交号取，不按分支名；锁定清单的源码条目须与该提交号一致。
plugin_commit="$(sed -n 's/^ARG VLLM_PLUGIN_FL_COMMIT=\([0-9a-f]\{40\}\)$/\1/p' "$RECIPE")"
if [[ -z "$plugin_commit" ]]; then
  echo "Dockerfile.repro 未声明 40 位提交号的 ARG VLLM_PLUGIN_FL_COMMIT" >&2
  exit 2
fi
plugin_archive=""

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
  curl --fail --silent --show-error --location --connect-timeout 20 --max-time 120 "$url" -o "$tmp"
  verify_input "$sha" "$tmp"
  mv -- "$tmp" "$destination"
)

while read -r sha file url; do
  if [[ -z "$sha" || "$sha" == \#* ]]; then
    continue
  fi
  if [[ "$file" == *.whl ]]; then
    file="wheels/$file"
  fi
  if [[ ! -f "$ASSETS/$file" ]]; then
    fetch_input "$sha" "$ASSETS/$file" "$url"
  fi
  verify_input "$sha" "$ASSETS/$file"
  case "$file" in
    wheels/*.whl)
      if [[ "$CTX" != "$HERE" ]]; then
        cp -- "$ASSETS/$file" "$CTX/assets/$file"
        verify_input "$sha" "$CTX/assets/$file"
      fi
      ;;
    src/*.tar.gz)
      if [[ -n "$plugin_archive" || "$file" != *"$plugin_commit"* || "$url" != *"$plugin_commit"* ]]; then
        echo "插件源码条目须唯一，且文件名与直链都按配方提交号 $plugin_commit 取: $file $url" >&2
        exit 2
      fi
      plugin_archive="$ASSETS/$file"
      ;;
    *)
      echo "锁定清单里有不认识的构建输入: $file" >&2
      exit 2
      ;;
  esac
done < "$ASSETS/wheels.lock"

if [[ -z "$plugin_archive" ]]; then
  echo "锁定清单缺 $PLUGIN_NAME 源码压缩包条目" >&2
  exit 2
fi

# 源码树每次从已校验的压缩包重新解出，不沿用旧上下文。压缩包只有一个顶层目录，去掉后即源码根。
rm -rf -- "$CTX/src/$PLUGIN_NAME"
mkdir -p -- "$CTX/src/$PLUGIN_NAME"
tar -xzf "$plugin_archive" -C "$CTX/src/$PLUGIN_NAME" --strip-components=1
if [[ ! -f "$CTX/src/$PLUGIN_NAME/pyproject.toml" ]]; then
  echo "解包后的插件源码缺 pyproject.toml: $CTX/src/$PLUGIN_NAME" >&2
  exit 1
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
