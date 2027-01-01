# P800 `/metrics` 采样：`vllm:kv_cache_usage_perc` 两臂（gmu 0.4 / 0.9）· 2026-12-21

- **背景（T10）**：`docs/OPEN_ITEMS_CLOSEOUT_20261217.md` §6 注 1 记录的 memory 建议 #3 残留 —— `/metrics kv_cache_usage_perc` 未采集。本轮在 P800 真机上补采。
- **机 / 容器**：同 `rerun_20261221_out`（`P800-new1`，临时容器 `hliu553-dc-t1re-20261221`，镜像 `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`，卡 3 `CUDA_VISIBLE_DEVICES=3`，用完已删）。
- **服务**：容器内 `DC_BACKEND=kunlun DEV=3 MODEL=/workspace/models/Qwen3-Embedding-0.6B PORT=8110 GPU_MEM_UTIL=<0.4|0.9> STOP_AFTER=0 DC_OUT_DIR=<out>` 起 `prototype/scripts/serve_standard.sh`（embed 形态，vLLM 0.13.0 / torch 2.9.0+cu129）；起完两臂均 `SERVE_STANDARD_PASS`（就绪 35 s / 25 s，冒烟 `维度=1024 范数=1.000000`）。
- **采样动作**：就绪+冒烟后 `curl -s http://127.0.0.1:8110/metrics` 存原始文本（`metrics_after_smoke.txt`，49 KB）；再发 6 次 `POST /v1/embeddings`（均 HTTP 200，~0.05 s/次）后再次抓取（`metrics_after_requests.txt`）。

| 臂（`GPU_MEM_UTIL`） | 就绪 / 冒烟 | `vllm:kv_cache_usage_perc`（冒烟后） | `vllm:kv_cache_usage_perc`（6 请求后） | `vllm:cache_config_info` 关键字段 |
|---|---|---|---|---|
| `0.4` | 35 s / PASS（1024，1.000000） | **`0.0`** | **`0.0`** | `gpu_memory_utilization="0.4"`、`num_gpu_blocks="21609"` |
| `0.9` | 25 s / PASS（1024，1.000000） | **`0.0`** | **`0.0`** | `gpu_memory_utilization="0.9"`、`num_gpu_blocks="49696"` |

原始行（两臂一致，仅 `gpu_memory_utilization` / `num_gpu_blocks` 不同）：

```
# HELP vllm:kv_cache_usage_perc KV-cache usage. 1 means 100 percent usage.
# TYPE vllm:kv_cache_usage_perc gauge
vllm:kv_cache_usage_perc{engine="0",model_name="qwen3-embedding-0.6b"} 0.0
```

**判读（如实）**：
- `vllm:kv_cache_usage_perc` 在该栈**存在且可抓**，但 embedding/pooling 形态下**两臂、冒烟后与 6 次请求后均为 `0.0`** —— 与 `serve_standard.sh` 注释「embedding 的 KV 池是纯余量（pooling runner 永不使用）」一致；两臂差异只体现在 `cache_config_info` 的 `num_gpu_blocks`（21609 → 49696，gmu 决定池大小）与 `gpu_memory_utilization` 字段。
- ⚠️ 该指标**不能**作为 embedding 形态的显存占用判据（恒 0）；显存由 gmu 决定的外部采样结论不变（见 `docs/OPEN_ITEMS_CLOSEOUT_20261217.md` 注 1 的四实例 gmu 数据）。本项「未采集」残留**可划掉**。

**文件**：`gmu0.4/` 与 `gmu0.9/` 各含 `metrics_after_smoke.txt`、`metrics_after_requests.txt`（Prometheus 原文）、`serve_standard.log`、`vllm_serve.log`、`emb_req_1.json`（示例；其余 5 次 HTTP 200 见 `serve_standard.log` 外的采样脚本记录，已摘录入 `P800/docs/P800_T1RE_RERUN_AND_KV_METRICS_20261221.md`）。
