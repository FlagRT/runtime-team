#!/bin/bash
# env/v0 装置自证（kunlun-operator-runtime v3 · 三组件已固化 + 昆仑芯 GEMM compat）
#
# 在容器内执行（本目录须先投放到容器内，见本目录 README「自证与验收」）：
#   bash /opt/flagrt/env-v0/verify-env.sh [输出目录]
#   bash /opt/flagrt/env-v0/verify-env.sh --baked-only [输出目录]
#
# 无需 GPU。两层判据：
#   A. 固化物口径（baked_origins.py，本版新增）：三个固化组件的发行包身份、版本、加载位置
#      落在镜像内 site-packages、发行包记录拥有该文件、无同名遮蔽；收集前 / 执行前 /
#      执行后三个时点各断言一次，落 imports.json。任一不过即整体失败。
#   B. 装置四项（env_checks.py，判据自 v2 的 env/v1 verify-env.sh 原样移植，一项未改未减）：
#      1. enable 生效（环境变量 + import 路径）
#      2. compiler 版本锁（安装的 compiler.py SHA == 验收基线 7133710c…）
#      3. diagnostic 副本生成并进程内挂载（安装目录未改动）
#      4. import flag_gems 取到挂载的补丁版源树（/workspace/FlagGems/src）
#
# --baked-only 只跑 A，且以**空 PYTHONPATH** 运行（不 source enable 脚本）：这是固化形态的
# 纯净口径；B 的判据 1/4 要求补丁源树与 compat 目录进入 import 路径，与空 PYTHONPATH 互斥，
# 故两层分两次运行，各自如实落档。
#
# 目标解释器为 Python 3.10，无 PYTHONSAFEPATH / -P（3.11 起才有）：搜索路径收紧的等效办法为
# -s（关用户站点目录）+ 只给出本环境的激活项作为 PYTHONPATH + 脚本目录不含任何同名顶层模块，
# 其在进程内确已生效由 imports.json 的 search_path_guarded / shadow_paths 自证。
# PYTHONSAFEPATH=1 仍然传入以便与其他腿的记录可比，在本解释器上为惰性。
set -u
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

BAKED_ONLY=0
if [ "${1:-}" = "--baked-only" ]; then
  BAKED_ONLY=1
  shift
fi
OUT=${1:-$HERE/out}
mkdir -p -- "$OUT"

PY=${PY:-/root/miniconda/envs/python310_torch29_cuda/bin/python3}
export PYTHONSAFEPATH=1

if [ "$BAKED_ONLY" -eq 1 ]; then
  export PYTHONPATH=
  echo "[A] 固化形态纯净口径：PYTHONPATH 为空，不启用 GEMM compat"
  "$PY" -s "$HERE/baked_origins.py" "$OUT/imports-baked-only.json"
  exit $?
fi

# shellcheck disable=SC1091
. "$HERE/enable-gemm-compat.sh"
echo "[A+B] PYTHONPATH=$PYTHONPATH"
"$PY" -s "$HERE/baked_origins.py" "$OUT/imports.json" "$HERE/env_checks.py"
