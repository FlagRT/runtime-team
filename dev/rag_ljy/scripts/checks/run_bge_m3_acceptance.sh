#!/usr/bin/env bash
# Dedicated, disposable test container; the original RAG container stays unchanged.
set -euo pipefail
exec docker run --rm --init --name rag-ljy-bge-acceptance --network host \
  --privileged --no-healthcheck --volumes-from rag-ljy-vllm-910c \
  -v /home/jliu171/jliu171_data/hetero_data/datasets:/mnt/rag-datasets:ro \
  -w /workspace/dev/rag_ljy \
  -e DC_BACKEND=ascend -e ASCEND_RT_VISIBLE_DEVICES=1 -e RAG_ASCEND_PINNED_DIE=1 \
  -e PYTHONPATH=/workspace/dev/device-context/prototype \
  "${RAG_RUNTIME_IMAGE:-rag-ljy-runtime:before-npu0-20261125}" \
  .venv/bin/python -u scripts/checks/check_bge_m3_workflow.py "$@"
