# PTG_1 · FlagMemory PPU KV 卸载端到端验证

2026-12-08 16:34–16:51（UTC+08:00）。本轮 **ERROR**，停在 vLLM 就绪前。选卡、最小化 PyTorch 探针和单卡容器均通过。RUNBOOK 定档 0.24 镜像拉取超时，先后用本机 0.26 和共享盘离线 0.23 镜像实跑，均在原版 connector 的调度器初始化阶段退出。

| 步骤 | 结果 | 证据 |
| --- | --- | --- |
| 1. 四项选卡 | **PASS** | 3–15 号卡均在 2 MiB 空闲基线、0% 利用率、无计算进程、无显式设备映射。选定 3 号卡 |
| 2. 纯 PyTorch 探针 | **PASS** | 锁档镜像内 Torch 2.10.0 识别一张卡。`cuda:0` 分配 16 个 `float32` 元素、同步并回读比对。60 秒限时内退出 0，打印 `PYTORCH_PPU_PROBE_PASS` |
| 3. 单卡环境容器 | **PASS** | 容器非 privileged，显式映射 `/dev/alixpu_ppu3` 和 `/dev/alixpu`、`/dev/alixpu_ctl`。服务监听参数指向容器内回环地址 |
| 4. vLLM 服务与 connector | **ERROR** | 0.23 加载 Qwen3-32B 的 17 个分片，完成预热并进入 connector 工厂。调度器构建 CPU KV 缓存配置时，`KVCacheTensor` 缺少 `block_stride`，EngineCore 退出 |
| 5. 真实生成请求 | 未执行 | 服务未返回 `/v1/models` 就绪响应 |
| 6. connector 检查点 | 部分可见 | 工厂创建日志出现。`[PpuOffload-SCHED]` 和 `[PpuOffload-DMA] store` 均 0 条 |
| 7. 收尾 | **PASS** | 本轮容器和服务进程已清理。3 号卡回到空闲基线 |

## 设备占用前后

`dev/stack.lock.thead-ppu.v1.yaml` 记录本机空闲显存为 2 MiB。选卡将该读数作为零业务占用的基线，同时要求利用率为 0%、`ppu-smi` 中无计算进程、`HostConfig.Devices` 中无该卡的映射。前后各有 11 个运行中的 privileged 容器，其显式设备列表只有一个共享控制节点 `/dev/alixpu_ctl`。

| 范围 | 运行前 | 运行中抽样 | 清理后 |
| --- | --- | --- | --- |
| 3 号卡，`00000001:81:00.0`，`/dev/alixpu_ppu3`，`241:4` | 2 MiB，0%，无计算进程，0 个显式映射 | 82,722 MiB，0%，PID `678330` 与本轮容器的 EngineCore 一致 | 2 MiB，0%，无计算进程，0 个显式映射 |
| 4–15 号卡 | 各 2 MiB，0%，无计算进程 | — | 各 2 MiB，0%，无计算进程 |
| 0–2 号卡 | 各 290 MiB，0%，PID `430312` | — | 各 290 MiB，0%，PID `430312` |

前后运行容器 ID 集合一致。选卡回归检查验证了三种情形，包括 privileged 空映射、仅映射其他节点、显式映射目标卡。

## 环境与旁支问题

- RUNBOOK 定档的 0.24 镜像在 PTG_1 缺失。Docker daemon 拉取时等待 Harbor 响应头超时。指定 IP 后取得并核对了镜像清单，清单列出 76 层、21.85 GiB 压缩数据。一次镜像层范围请求在 25 秒内收到 32,171 字节，定档镜像未下载完成。
- 本机 0.26 镜像能够导入 connector 并加载模型，但 `get_kv_cache_coordinator` 拒绝 `max_num_batched_tokens` 参数。离线 0.23 镜像具备此参数，实际启动在 `manager.py` 的 CPU KV 配置派生处因 `KVCacheTensor.block_stride` 缺失退出。两次均以只读挂载加载 FlagMemory 原版源码。定档镜像的 plugin dispatch 问题由 RUNBOOK 记载，本轮未验证。
- 最终使用 `/bmcp_lvm_fs/cusa/models/Qwen3-32B`，本地权重 61.02 GiB，tokenizer 与 17 个权重分片齐全。查到的 OneRec-1.7B 目录缺少可直接加载的 tokenizer。通过 ModelScope 验证了 Qwen3-0.6B 的配置可取，权重范围请求超时，本轮使用了完整的本地 32B 模型。
- 离线 0.23 镜像已导入 `/bmcp_lvm_fs/docker` 供复查，ID 为 `sha256:4fcc52c92ce7d806143a621d51dea6c7eae4690536fbc712843b618c5e441160`。运行日志和缓存位于任务目录所在的独立 `/tmp` 挂载。

## 复跑

在 PTG_1 准备好 RUNBOOK 登记的 0.24 镜像后，从同一工作目录复跑。默认入口按 digest 拉取并验证镜像 ID，`PPU_CARD=auto` 每次重新核对 3–15 号卡。

```bash
cd /tmp/xliu969-ppu-ptg1-e2e-20261208/runtime-team
env -u PPU_SERVE_IMAGE_ID PPU_CARD=auto MODEL_DIR=/bmcp_lvm_fs/cusa/models/Qwen3-32B \
  PPU_MEMORY_UTILIZATION=0.84 bash dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1/run.sh
```

若定档镜像经离线导入，用本机镜像 ID `sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527` 复核后，以 `PPU_SERVE_IMAGE_ID` 显式指定该 ID。复跑以真实生成响应、`[PpuOffload-SCHED]` 和正块数的 `[PpuOffload-DMA] store` 为判据。以本轮记录的 0.23 ID 运行同一入口可复查其启动错误。

## 证据

- 完整日志位于 PTG_1 任务目录下的 `run-20261208-163741-VZpkDM`（0.24）、`run-20261208-163937-p12lpN`（0.26）和 `run-20261208-164750-WCVClC`（0.23）。
- 随 case 归档 [前后快照](evidence/card-preflight.txt)、[服务检查点](evidence/service-checkpoints.txt) 与 [机器判定](evidence/summary.json)。
- 开始时 runtime-team HEAD 为 `4415edcf4c1a91a51283bca9cdd6ed6b1371606a`，FlagMemory 为 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`。沿用本地分支 `xliu969/e2e-vllm-kv-offload-ppu-ptg1-20261208`。

本轮 case 与证据的本地提交为 `46390ecc54f2af800101342d38ee6d216b4c1d7f`。随后一笔提交将该 SHA 记入报告。
