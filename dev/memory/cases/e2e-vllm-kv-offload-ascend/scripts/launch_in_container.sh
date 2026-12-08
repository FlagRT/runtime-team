#!/usr/bin/env bash
# e2e-vllm-kv-offload-ascend 容器内执行体：用组内启动标准 serve_standard.sh 起服务并保持运行
# （STOP_AFTER=0），FM 仓 flagmemory/tiering/offload/npu/RUNBOOK.md §3 的两处增量经 EXTRA_ARGS 透传。
#
# 用法（run.sh 用 docker cp 拷进容器后调用；任何有 bash 的地方也能跑，便于不起服务做离线自测——
# 自测时用 PATH 垫片顶替 vllm，并用 E2E_MODELS_CONTAINER_ROOT / E2E_FM_CONTAINER_ROOT 指向本机路径）：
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
export PYTHONPATH="${E2E_FM_CONTAINER_ROOT:-/workspace/FlagMemory}:${PYTHONPATH:-}"
export EXTRA_ARGS="--enable-prefix-caching --kv-transfer-config $6"
echo "[launch] serve_standard.sh=$1"
echo "[launch] MODEL=$MODEL SERVED_NAME=$SERVED_NAME PORT=$PORT TP=1 READY_BUDGET=$READY_BUDGET DC_OUT_DIR=$DC_OUT_DIR"
echo "[launch] PYTHONPATH 首项=${PYTHONPATH%%:*}"
echo "[launch] EXTRA_ARGS=$EXTRA_ARGS"
exec bash "$1"
