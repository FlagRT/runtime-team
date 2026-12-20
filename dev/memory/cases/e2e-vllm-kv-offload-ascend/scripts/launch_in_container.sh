#!/usr/bin/env bash
# e2e-vllm-kv-offload-ascend 容器内执行体：用组内启动标准 serve_standard.sh 起服务并保持运行
# （STOP_AFTER=0），FM 仓 flagmemory/tiering/offload/npu/RUNBOOK.md §3 的两处增量经 EXTRA_ARGS 透传。
# FlagMemory（显存池管理器）由镜像内 site-packages 的发行包提供：本脚本不把任何宿主组件目录加进
# Python 搜索路径，镜像自带的 PYTHONPATH 原样保留。
#
# 用法（run.sh 用 docker cp 拷进容器后调用；任何有 bash 的地方也能跑，便于不起服务做离线自测——
# 自测时用 PATH 垫片顶替 vllm，并用 E2E_MODELS_CONTAINER_ROOT 指向本机路径）：
#   launch_in_container.sh <serve_standard.sh> <MODEL_NAME> <SERVED_NAME> <PORT> <READY_BUDGET> <kv-transfer-config JSON> <DC_OUT_DIR>
#
# serve_standard.sh 用不加引号的 ${EXTRA_ARGS} 拆词，所以 JSON 里不能有空白（RUNBOOK §3 原文没有）；
# JSON 里的 " : , { } 都是字面量，经位置参数 $6 原样进入 EXTRA_ARGS，不经任何一层 shell 再解析。
set -euo pipefail
if [ "$#" != 7 ]; then
  echo "usage: launch_in_container.sh <serve_standard.sh> <MODEL_NAME> <SERVED_NAME> <PORT> <READY_BUDGET> <kv_transfer_config_json> <DC_OUT_DIR>" >&2
  exit 2
fi
case "$6" in
  *[[:space:]]*)
    echo "kv-transfer-config JSON 里不能含空白（serve_standard.sh 按空白拆 EXTRA_ARGS）：$6" >&2
    exit 2
    ;;
esac
export DC_BACKEND=ascend DEV=0 STOP_AFTER=0 DC_OUT_DIR="$7"
export MODEL="${E2E_MODELS_CONTAINER_ROOT:-/workspace/models}/$2" SERVED_NAME="$3" PORT="$4" READY_BUDGET="$5"
# 取证钩子（样例自带，不属于被测对象）：scripts/pyhook/sitecustomize.py 把 flagmemory.* logger 的 INFO
# 接到 stderr（→ serve_standard.sh 的 vllm_serve.log）。connector 自己的 logger 在真实 vllm serve 下
# 默认发不出 INFO（vLLM 只给 vllm.* 日志树配 handler），RUNBOOK §4 检查点 1/2 的两行因此不可见。
# E2E_CONNECTOR_LOG_HOOK=0 关闭（= 真实默认行为，检查点 1/2 的行不会出现）。详见 run.sh 头注。
HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/pyhook"
if [ "${E2E_CONNECTOR_LOG_HOOK:-1}" = 1 ] && [ -f "$HOOK_DIR/sitecustomize.py" ]; then
  export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$HOOK_DIR"
  echo "[launch] 取证钩子=on（$HOOK_DIR/sitecustomize.py：flagmemory.* logger 的 INFO → stderr）"
else
  echo "[launch] 取证钩子=off（connector 自己的 INFO 日志不会出现在服务日志里）"
fi
export EXTRA_ARGS="--enable-prefix-caching --kv-transfer-config $6"
echo "[launch] serve_standard.sh=$1"
echo "[launch] MODEL=$MODEL SERVED_NAME=$SERVED_NAME PORT=$PORT TP=1 READY_BUDGET=$READY_BUDGET DC_OUT_DIR=$DC_OUT_DIR"
echo "[launch] PYTHONPATH=${PYTHONPATH:-（未设）}"
echo "[launch] EXTRA_ARGS=$EXTRA_ARGS"
exec bash "$1"
