# PTG_1 · FlagMemory PPU KV 卸载端到端验证

2026-12-08 17:30:56–17:32:58（UTC+08:00）。本轮 **PASS**。在 RUNBOOK 定档 vLLM 0.24 镜像中，Qwen3-32B 单卡服务返回了真实生成结果。FlagMemory connector 的调度入口和正块数 D2H store 均有日志记录。

| 步骤 | 结果 | 现场证据 |
| --- | --- | --- |
| 四项选卡 | **PASS** | 自动核对显存、利用率、计算进程和 Docker 显式设备映射，选定 `/dev/alixpu_ppu3` |
| 本机服务镜像 | **PASS** | `docker images --no-trunc` 核对标签 `1012`，本机 image ID 与 RUNBOOK 一致。本轮直接用该 ID 启动 |
| 最小化 PyTorch 探针 | **PASS** | 现有探针镜像内 Torch 2.10.0 只看到一张卡。`cuda:0` 完成分配、同步和回读，打印 `PYTORCH_PPU_PROBE_PASS`，退出码 0 |
| 单卡服务容器 | **PASS** | 非 privileged，`network=none`。映射 3 号计算卡和 `/dev/alixpu`、`/dev/alixpu_ctl` 两个共享节点。FlagMemory 和共享盘模型以只读方式挂载 |
| vLLM 就绪 | **PASS** | `vllm 0.24.0+empty` 加载 Qwen3-32B 的 17 个分片。容器内回环地址 `/v1/models` 返回 HTTP 200 |
| 真实生成 | **PASS** | `POST /v1/completions` 返回 HTTP 200，输入 240 token，生成 24 token，`finish_reason=length`。响应开头为「The notebook is blue.」 |
| Connector 调度与 D2H | **PASS** | 工厂创建 2 条，调度 `entry` 1 条、`hit_len` 1 条，正块数 D2H `store` 3 条，分别为 14、1、1 块 |
| 收尾 | **PASS** | 本轮容器与服务进程均已清理，3 号卡恢复空闲基线，前后运行容器 ID 集合一致 |

## 设备占用前后

| 3 号卡，`00000001:81:00.0`，`241:4` | 运行前 | 运行中抽样 | 清理后 |
| --- | --- | --- | --- |
| 显存 | 2 MiB | 最高抽样 82,876 MiB | 2 MiB |
| 利用率 | 0% | 独立样本最高 100% | 0% |
| 计算进程 | 无 | 宿主 PID `760556`，对应本轮容器的 EngineCore | 无 |
| 显式映射 | 0 | 仅本轮服务容器映射目标计算卡 | 0 |

0–2 号卡在前后快照均为 290 MiB、0% 利用率并有计算进程。4–15 号卡均为 2 MiB、0% 利用率且无计算进程。前后各有 11 个运行容器，ID 集合一致。

## Connector 检查点

`--kv-transfer-config` 通过 `flagmemory.tiering.offload.ppu` 动态加载 `PpuSimpleCPUOffloadConnector`，使用 `kv_both`、8 GiB CPU 池和前缀缓存。调度日志记录请求 `cmpl-ptg1-kv-offload-0-921bb03c`，`n_hashes=15`、`remaining=15`，随后 `hit_len=0`。三条 `[PpuOffload-DMA] store` 日志的累计块数为 16。该标记在异步拷贝提交前打印，作为本次 D2H 执行路径的检查点。单次请求的 H2D `load` 为 0 条，主机缓存重放和逐字节校验未在本轮执行。

服务镜像为 `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`，本机 ID 为 `sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527`。服务容器实测 `vllm-plugin-FL 0.3.0rc2.post3`、Torch `2.11.0+v0.1.0.ppu2.1.0.oe`。本轮直接使用定档镜像和原版 FlagMemory checkout。

## 复跑

在 PTG_1 的现有工作目录执行。`PPU_CARD=auto` 重新核对四项条件，`PPU_SERVE_IMAGE_ID` 指向已加载的定档镜像。

```bash
cd /tmp/xliu969-ppu-ptg1-e2e-20261208/runtime-team
PPU_SERVE_IMAGE_ID=sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527 \
  PPU_CARD=auto MODEL_DIR=/bmcp_lvm_fs/cusa/models/Qwen3-32B \
  PPU_MEMORY_UTILIZATION=0.84 bash dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1/run.sh
```

完整日志和缓存位于 PTG_1 的 `/tmp/xliu969-ppu-ptg1-e2e-20261208/run-20261208-173056-sD2wBi`。随 case 归档 [设备前后快照](evidence/card-preflight.txt)、[服务与 Connector 日志摘录](evidence/service-checkpoints.txt) 和 [机器判定](evidence/summary.json)。运行时 runtime-team HEAD 为 `f21f0cec9f180a54146b5d9ace9c1dbde8c8bb42`，FlagMemory HEAD 为 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`。
