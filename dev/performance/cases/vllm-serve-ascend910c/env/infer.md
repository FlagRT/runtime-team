# 昇腾推理现行固化镜像（v2/env/v0）

本样例使用团队现行锁定推理环境：

- 环境目录：[`dev/images/ascend-infer-vllm/v2/env/v0`](../../../../images/ascend-infer-vllm/v2/env/v0/docker-compose.yml)
- 镜像基线：[`dev/images/ascend-infer-vllm/v2/image.baseline.yaml`](../../../../images/ascend-infer-vllm/v2/image.baseline.yaml)
- 镜像引用：`flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`（`sha256:69db39d9e82f...`）
- 预装核心组件：`flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`
- FlagPerf 交付方式：**不固化进基座镜像**，容器启动后经 [`install_in_container.py`](../../../tools/install_in_container.py) 按 [`package.lock.json`](../../../package.lock.json) 离线安装 `flagperf-inference 0.3.1`。
