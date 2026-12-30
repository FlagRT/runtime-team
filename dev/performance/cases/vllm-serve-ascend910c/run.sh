#!/usr/bin/env bash
# 需 910C 主机（宿主机具备 libdcmi.so 访问权限）、Docker Compose v2、npu-smi、Git、Python 3.9+ 和 PyYAML。
# 基于现行锁定推理镜像（ascend-infer-vllm/v2/env/v0），容器启动后按 package.lock.json 离线安装
# flagperf-inference 0.3.1（不固化进镜像），启动团队标准推理入口 serve_standard.sh（vLLM embedding）
# 并通过宿主机 flagprof watch（DCMI）完成服务吞吐/时延与设备遥测的联合观测。
# 详情见 env/README.md。
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -B scripts/host.py "$@"
