# PTG_1 · FlagMemory PPU KV 卸载端到端验证

本轮结果为 **ERROR**，停在设备授权前置检查。2026-12-08 16:28 CST，自动选卡和指定 3 号卡两次执行均退出 2，未获得符合要求的卡。

| 步骤 | 结果 | 证据 |
| --- | --- | --- |
| 1. 宿主选卡及容器授权核对 | **ERROR** | 3–15 号卡均为 2 MiB、0%、无计算进程，但 11 个运行中的容器均有全设备访问权限 |
| 2. 纯 PyTorch 分配与同步 | 未执行 | 未选定设备，探针无退出码 |
| 3. 单卡环境容器 | 未执行 | 本轮创建 0 个容器 |
| 4. vLLM 服务与 connector 装配 | 未执行 | 无服务进程或就绪响应 |
| 5. 真实生成请求 | 未执行 | 无 HTTP 请求或响应 |
| 6. connector 日志检查 | 未执行 | 无调度或 DMA 日志 |
| 7. 收尾与证据 | **PASS** | 前后卡状态、容器 ID、设备映射及 cgroup 授权一致，任务容器残留 0 |

## 设备交叉核对

3 号卡的 Bus-Id 是 `00000001:81:00.0`。`ppu-smi` 返回驱动 minor 4，宿主字符设备 `/dev/alixpu_ppu3` 的设备号为 `241:4`。在两份快照里，0–2 号卡均为 290 MiB，各有 PID `430312` 的计算上下文。3–15 号卡均为 2 MiB、0%，计算进程查询无记录。

Docker 的显式设备列表中，10 个容器为空，`gyx-dev` 仅列出 `/dev/alixpu_ctl`。11 个容器实际均为 `runc`、`Privileged=true`，宿主读取各运行进程的 `devices.list` 均得到 `a *:* rwm`。本机 Docker Engine 26.1.3 的特权分支会把宿主设备加入 OCI spec，因此包括 `241:4` 在内的设备均处于其他容器的授权范围。现场核对通过只读宿主查询完成。[^device-scope]

[^device-scope]: [Docker Engine 26.1.3 的 WithDevices 实现](https://github.com/moby/moby/blob/v26.1.3/daemon/oci_linux.go#L810-L845)

## 环境与复跑

- device-context 的 T3 路径用 `CUDA_VISIBLE_DEVICES` 选择容器内逻辑号，服务脚本默认监听 `127.0.0.1:8100`，以 `/v1/models` 判断就绪。本用例沿用回环监听及就绪检查，按 FlagMemory RUNBOOK `0–1 用独立网络命名空间、SDK 初始化和单卡授予。
- `up.sh --strict` 会在 Compose 启动前后核对基线。现行 `stack.lock.thead-ppu.v1.yaml` 锁定 vLLM 0.19，FlagMemory RUNBOOK 记载该镜像缺少 connector 所需的 `PIN_MEMORY`。复跑入口按 RUNBOOK 走等价的单卡 Docker 启动，按 digest 获取 0.24 镜像并核对 image ID，同时核对 FlagMemory checkout 并只读挂载。探针容器单独运行纯 PyTorch，限时 60 秒，只有通过后才启动服务容器。
- 服务使用 `PpuSimpleCPUOffloadConnector`、`flagmemory.tiering.offload.ppu`、`kv_role=kv_both` 及 8 GiB CPU 池。判据为正常生成响应、`[PpuOffload-SCHED]` 以及正块数的 `[PpuOffload-DMA] store`。该 DMA 行记录 D2H 路径调用，单条请求口径覆盖调度和换出触发。
- 本机查无 RUNBOOK 登记的 0.24 digest 及 image ID。Harbor 域名解析到 `120.92.122.200`，本轮 HTTPS 短连检查超时。仓库访问与镜像拉取待卡授权条件满足后再验证。RUNBOOK 还记载该发版线存在 plugin dispatch 注册问题，本轮未进入该代码路径。
- 已核实共享盘有可读的生成模型 `/bmcp_lvm_fs/cusa/models/Qwen3-32B`，包括 tokenizer 和索引列出的 17 个权重分片，共 61.02 GiB。优先用可用的小型生成模型。以下命令给出已核实路径的回退方案，32B 模型的实际加载尚未验证。

由资源所有者安排一张既空闲又无其他容器设备授权的卡后，在 PTG_1 运行以下命令。`PPU_CARD=auto` 会从 3–15 号卡重新检查并选择；有指定设备时可以替换为其宿主卡号。

```bash
cd /tmp/xliu969-ppu-ptg1-e2e-20261208/runtime-team
PPU_CARD=auto MODEL_DIR=/bmcp_lvm_fs/cusa/models/Qwen3-32B PPU_MEMORY_UTILIZATION=0.85 \
  bash dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1/run.sh
```

Docker 数据目录位于 `/bmcp_lvm_fs/docker`。运行目录、服务缓存和证据写入独立 `/tmp` 下的任务目录。用例只清理本批次标签匹配的容器。`run.sh` 每次将完整输出写入新的运行目录，并将机器判定写入 `evidence/summary.json`。

## 证据位置

- 本轮完整日志目录为 PTG_1 的 `/tmp/xliu969-ppu-ptg1-e2e-20261208/run-20261208-162844-GAYIOh`。`before/` 和 `after/` 各包含 `ppu-smi.txt`、`ppu-cards.csv`、`ppu-processes.csv`、`docker-ps.txt`、`docker-inspect.jsonl` 和 `docker-device-cgroups.txt`。
- 自动选卡第一次执行的完整日志目录为 `/tmp/xliu969-ppu-ptg1-e2e-20261208/run-20261208-162753-8jFoyI`。
- 随提交归档 [前后快照截选](evidence/card-preflight.txt) 与 [机器判定](evidence/summary.json)。
- 基线 runtime-team 为 `ac9a9494f257813216365e2dabf274df88a59643`，FlagMemory 为 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`。本地分支为 `xliu969/e2e-vllm-kv-offload-ppu-ptg1-20261208`。

本轮 case 与证据的本地提交为 `7342a23028468cb28f7d281a18428e5018a080c4`。分支最后一笔提交将该 SHA 记入报告。
