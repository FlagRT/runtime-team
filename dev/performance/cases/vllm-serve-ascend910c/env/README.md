# 910C 标准 vLLM 服务轻量化观测环境（按需安装 `flagperf-inference 0.3.1` + 宿主机 DCMI `watch`）

本样例验证 2026-12-29 新交付口径下的团队标准推理服务观测闭环：

1. **零改基座镜像，启动期按锁安装**：直接启动现行锁定环境 [`dev/images/ascend-infer-vllm/v2/env/v0`](../../../../images/ascend-infer-vllm/v2/env/v0/docker-compose.yml)（先校验父镜像未预装 `flagperf-inference`），随后经 [`install_in_container.py`](../../../tools/install_in_container.py) 按 [`package.lock.json`](../../../package.lock.json) 的 SHA-256 离线安装 `flagperf_inference-0.3.1-py3-none-any.whl`，核验 `pip` 差集仅为 `flagperf-inference==0.3.1`（零依赖漂移、既有三组件完整保留）。
2. **复用团队统一推理服务脚本**：容器内直接调用 [`dev/device-context/prototype/scripts/serve_standard.sh`](../../../../device-context/prototype/scripts/serve_standard.sh)（`DC_BACKEND=ascend`、`SERVE_FORM=embed`、`MODEL=/workspace/models/Qwen3-Embedding-0.6B`、`GPU_MEM_UTIL=0.4`、`EAGER=1`），覆盖服务启动、`/v1/models` 就绪、内置 `/v1/embeddings` 冒烟与退出后 EngineCore 显存回收。
3. **宿主机 DCMI 遥测 + 跨容器阶段关联**：宿主机运行 `flagprof watch start`（DCMI 完整 17 项指标 + 板级 `card:*` 功耗 + 进程设备显存），容器内以同 UID/GID 在 `flagprof record --preset monitor --monitor-topology agent` 下执行固定文本 HTTP embedding 负载（`warmup` + `concurrency=1` + `concurrency=4`），输出吞吐/P50/P95/P99 时延、向量维度/范数/确定性校验、节点/任务离线 HTML 报告与 `delivery` 可移植归档。

## 准备

- 910C 主机（宿主机普通用户可访问 `/usr/local/dcmi/libdcmi.so`、`/dev/davinci*`、`npu-smi`、Docker Compose v2、Git、Python 3.9+）。
- 本地已载入现行推理镜像 `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`（`sha256:69db39d9e82f...`）。
- 模型目录（`FLAGRT_MODELS_DIR`，默认仓根同级 `models`）含本地 `Qwen3-Embedding-0.6B`。
- 1 枚空闲 910C die（满足 2026-12-19 单 die 门禁）。

## 执行与离线预览

```bash
# 零副作用预览锁定配置与执行计划（不访问 Docker/NPU）
bash dev/performance/cases/vllm-serve-ascend910c/run.sh --dry-run

# 完整实机观测与验证（结果默认写入 /tmp；加 --update-evidence 回写仓内 evidence/summary.json）
bash dev/performance/cases/vllm-serve-ascend910c/run.sh
```
