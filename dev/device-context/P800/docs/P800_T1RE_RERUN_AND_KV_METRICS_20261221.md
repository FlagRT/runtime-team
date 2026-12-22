# P800：12-16 共享层改动后 T1-re 复跑 + `/metrics` 两臂采样（2026-12-21）

> 覆盖两条收尾任务：**T7**（12-16 共享层改动后的 P800 真机 T1 复跑）与 **T10**（memory 建议 #3 残留：`/metrics kv_cache_usage_perc` 采集）。
> 机：`P800-new1`（`VM-20-4-ubuntu`，Ubuntu 24.04.2 LTS，驱动 `5.0.21.47`）｜ 容器：`hliu553-dc-t1re-20261221`（临时，用完已 `docker rm -f`）｜ 卡：**3**（`CUDA_VISIBLE_DEVICES=3`）。

## §0 结论（一表）

| 任务 | 项 | 读数 | 判据 | 结论 |
|---|---|---|---|---|
| T7 | 离线契约自检（无设备） | **114 通过 / 0 失败 / 1 跳过**，rc=0 | 与 10-26 一致 | ✅ |
| T7 | 最小算子探针（卡 3） | `MIN_OP_OK -130.81`，1.35 s | 防挂死 | ✅ |
| T7 | 契约不变式 I1–I4 | **4/4 通过**，rc=0，`CONTRACT_INVARIANTS_PASS` | 4/4 | ✅ |
| T7 | 职责响应审计 78 项 | **OK 68 / FAIL 0 / SKIP 10**，`DUTY_RESPONSE_PASS`，rc=0 | FAIL=0 | ✅ |
| T7 | 扩展键探针 `HANDLE_EXT_KEYS` | **`HANDLE_EXT_PROBE_PASS 5/5`**，rc=0 | 5/5 | ✅ |
| T10 | `vllm:kv_cache_usage_perc`（gmu 0.4） | **0.0**（冒烟后、6 次 embedding 请求后均 0.0）；`num_gpu_blocks=21609` | 有原始响应 | ✅ 已采 |
| T10 | `vllm:kv_cache_usage_perc`（gmu 0.9） | **0.0**（同上）；`num_gpu_blocks=49696` | 有原始响应 | ✅ 已采 |

## §1 环境与版本自证

- 镜像 `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`（新机预置；容器挂 `/dev/xpu0..7` + `/dev/xpuctrl` + `/dev/fuse`，`--shm-size=64g`，`-v /data2/hliu553:/workspace`）。
- 解释器 `/root/miniconda/envs/python310_torch29_cuda/bin/python3`，`torch 2.9.0+cu129`，容器内可见 8 卡。
- 代码 `/data2/hliu553/dc_t1re_20261221/prototype` = 本仓 `dev/device-context/prototype`（分支 `kistich/device-context` `c692606`，09:58 打包传入）。
- 版本自证（容器内）：`base.py` sha256 前 16 = `3b67f2ae5ff71af4`；`grep -c _ledger_put` = 7；`grep -c '@item('` = 78；`_KNOWN_BACKENDS = ("ascend","kunlun","cambricon","ppu","biren")`；`HANDLE_EXT_KEYS` 在 `runtime/__init__.py` L39 导出。

**用卡（当次实测 09:57）**：宿主 0 号卡被他人占（6824 MiB / 100% util），1/2 号卡按 11-03 新机实测「分配显存挂死」避开 ⇒ 用 3 号卡；容器内 `device_count=1`（`CUDA_VISIBLE_DEVICES=3` 后只剩 1 张可见）。

## §2 做了什么（可复现）

1. 本地打包传入：`tar czf dc_proto_20261221.tgz prototype` → scp 到 `/data2/hliu553/` → 解到 `/data2/hliu553/dc_t1re_20261221/prototype`。
2. 起容器（同 §1 规格）`docker run -d --name hliu553-dc-t1re-20261221 … <镜像> sleep infinity`。
3. 容器内一次性执行（`bash -s` 传入；`DC_BACKEND=kunlun DC_ROOT=… CUDA_VISIBLE_DEVICES=3 PYTHONDONTWRITEBYTECODE=1`）：
   ```bash
   $PY scripts/backend_offline_check.py --backend kunlun                # 离线
   timeout -s KILL 90 $PY -u -c "import torch; x=torch.randn(64,64,device='cuda'); print((x@x).sum().item())"  # 最小算子防挂死
   $PY -u runtime/conformance/runner.py --backend kunlun --cases contract_invariants --out out/t1_coninvariants_kunlun_20261221.json
   $PY -u scripts/duty_response_audit.py --backend kunlun --out out/t1_duty_kunlun_20261221.json
   $PY probes/probe_handle_ext_keys.py
   ```
4. T10（同一容器，服务化，`DEV=3 PORT=8110 MODEL=/workspace/models/Qwen3-Embedding-0.6B`）：
   ```bash
   for GMU in 0.4 0.9; do
     DC_BACKEND=kunlun DEV=3 MODEL=/workspace/models/Qwen3-Embedding-0.6B PORT=8110 GPU_MEM_UTIL=$GMU \
       DC_OUT_DIR=…/metrics_gmu$GMU STOP_AFTER=0 READY_BUDGET=300 SMOKE_TIMEOUT=200 \
       bash scripts/serve_standard.sh                  # 就绪 + 冒烟，保持运行
     curl -s http://127.0.0.1:8110/metrics -o metrics_after_smoke.txt
     # 发 6 次 POST /v1/embeddings（均 HTTP 200）后再抓一次 → metrics_after_requests.txt
     pkill -9 -f "VLLM::Engin"; pkill -9 -f "vllm serve"   # 停机
   done
   ```
5. 收尾：`docker rm -f hliu553-dc-t1re-20261221`；`ps` 无 `vllm serve`/`EngineCore` 残留（0）；`xpu-smi` 卡 3 回 `0 MiB / 0%`；卡 0 他人作业未动。

## §3 T1-re 读数与 10-26 基线对比

| 段 | 12-21 本轮 | 10-26 基线（`probes/rerun_20261026_out/`） | 差异 |
|---|---|---|---|
| 离线自检 | **114 / 0 / 1** | 114 / 0 / 1 | 无 |
| 契约不变式 | **4/4**，rc=0 | 4/4 | 无 |
| 职责审计 78 | **68 / 0 / 10**，`DUTY_RESPONSE_PASS` | 68 / 0 / 10 | 无（FAIL=0） |
| 扩展键探针 | **5/5** | （12-17 本地离线复跑 5/5，mock 后端） | 一致 |

> 10-26 基线里 `C13` 为 SKIP（P800 平台接受 `enable_timing=True` 但 `elapsed_time` 恒 0.0，属平台能力缺口，登记为如实不具备）——本轮仍 SKIP，未变。

## §4 T10：`/metrics` 两臂原始读数

| 臂 | 就绪 / 冒烟 | `vllm:kv_cache_usage_perc`（冒烟后） | `vllm:kv_cache_usage_perc`（6 请求后） | `cache_config_info` |
|---|---|---|---|---|
| `GPU_MEM_UTIL=0.4` | 35 s / `SERVE_STANDARD_PASS`（维度 1024，范数 1.000000） | **0.0** | **0.0** | `gpu_memory_utilization="0.4"`，`num_gpu_blocks="21609"` |
| `GPU_MEM_UTIL=0.9` | 25 s / `SERVE_STANDARD_PASS`（维度 1024，范数 1.000000） | **0.0** | **0.0** | `gpu_memory_utilization="0.9"`，`num_gpu_blocks="49696"` |

原始 Prometheus 行（两臂相同，仅配置标签不同）：

```
# HELP vllm:kv_cache_usage_perc KV-cache usage. 1 means 100 percent usage.
# TYPE vllm:kv_cache_usage_perc gauge
vllm:kv_cache_usage_perc{engine="0",model_name="qwen3-embedding-0.6b"} 0.0
```

判读（与 `serve_standard.sh` 注释一致）：embedding 形态是 pooling runner，**不使用 KV 池**，故 `kv_cache_usage_perc` 恒 0；gmu 的杠杆只体现在 `num_gpu_blocks`（21609 vs 49696）与显存占用（外部采样结论不变）。⇒ 该指标**不能**当 embedding 形态的显存判据；本项「`/metrics kv_cache_usage_perc` 未采集」残留**已划掉**。

## §5 局限（如实）

- 只测单卡（卡 3）；未做吞吐/时延性能结论（单次、共享机与他人作业在卡 0）。
- 6 次 embedding 请求耗时 ~0.05 s 量级；冒烟与请求均 200，符合"服务能算"判据，但不是性能测量。
- `kv_cache_usage_perc` 恒 0 是 pooling 形态的**预期**（未生成型负载，未测生成形态）。

## §6 证据索引

- T1：`P800/probes/rerun_20261221_out/`（`MANIFEST.md` · `offline.log` · `t1_coninvariants_kunlun_20261221.{log,json}` · `t1_duty_kunlun_20261221.{log,json}` · `probe_handle_ext_keys.log`）
- T10：`P800/probes/kv_metrics_20261221_out/`（`MANIFEST.md` · `gmu0.4/` · `gmu0.9/`：`metrics_after_smoke.txt`、`metrics_after_requests.txt`、`serve_standard.log`、`vllm_serve.log`、`emb_req_1.json`）
