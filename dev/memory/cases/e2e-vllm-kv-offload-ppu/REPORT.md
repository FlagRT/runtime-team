# PTG_0 上的 FlagMemory PPU KV 卸载端到端验收

2026-12-08 在 `PTG_0`（`ai-server`）执行，结果为 **ERROR**，停在选卡门槛。前后快照均显示四个运行中的容器显式映射了全部 16 张卡。两份快照的最小显存读数都是 35 MiB。现场没有符合本轮标准的卡，connector 的服务化行为仍待实测。

| 步骤 | 结果 | 证据 |
| --- | --- | --- |
| SSH、磁盘与共享设备盘点 | 完成 | SSH 返回 `ai-server`。根分区可用约 4.7 GiB，较大的日志与缓存使用 `/bmcp_lvm_fs`，Docker 数据目录也在此挂载点 |
| 选卡 | ERROR | 以宿主 PCI 地址关联 `ppu-smi` 卡和计算进程，以 `docker inspect` 的设备源路径核对物理卡。前后均无零显存卡，也无未被映射的卡 |
| 最小 PyTorch 探针 | 未执行 | 未选卡。分配与同步健康状态待测 |
| 单卡 vLLM 容器与服务 | 未执行 | RUNBOOK 镜像已在宿主只读核对；本轮未创建容器 |
| 真实推理请求 | 未执行 | 未启动服务 |
| connector 调度与 KV 换出 | 未执行 | 本轮无运行期日志 |
| 收尾复核 | PASS | 前后各 12 个运行中容器，名单一致。本轮无卡号、无新容器，按本轮标签查询无残留 |

`x-model-test-zhujian`、`x-model-Pingtouge-v1.0-1202`、`x-benchmark` 和 `zhenghaojia-EVALX-PPU-ALL` 都显式映射了 `/dev/alixpu_ppu0` 至 `/dev/alixpu_ppu15`。低利用率和 35 MiB 的读数没有解除容器映射这一阻断条件。前后证据见 [开始摘录](evidence/before-excerpt.txt)、[收尾摘录](evidence/after-excerpt.txt) 和 [机器判定](evidence/summary.json)。

完整日志保存在 `PTG_0` 的 `/bmcp_lvm_fs/xliu969/e2e-vllm-kv-offload-ppu-20261208-154257-YPaUyd`。其中 `before.*` 与 `after.*` 分别保留 `ppu-smi` 输出、容器列表和 Docker 设备映射记录，`remaining-containers.txt` 保留本轮标签的残留核对。

## 复跑前置条件

| 依赖 | 来源及核对 |
| --- | --- |
| runtime-team | 本次用 `origin/dev-1.0` 当时的提交 `d0804ed3d23d266330f0121e124bbc615b15e79f` 创建独立 worktree |
| FlagMemory | 默认只读挂载 `~/runtime-team/FlagMemory`，要求干净且提交为 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`。可通过 `FLAGMEMORY_DIR` 指定该提交的另一份检出 |
| 宿主与设备 | `PTG_0` 的 Docker、`ppu-smi`、Python 3 与可写的 `/bmcp_lvm_fs/$USER`。自动选择同时满足零显存、零利用率、无进程、无现有容器映射的卡，可用 `PPU_CARD` 指定满足同一门槛的物理卡 |
| 镜像 | FlagMemory PPU RUNBOOK 定档的 `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`。宿主已核对镜像 ID `sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527` 与 digest `sha256:399937f1d77a0565ffcfae386d6abc0b9f4f16b1546e9ae46f49d7d75355bb03`，runner 会在授卡前重新核对 |
| 模型 | 使用宿主已有的生成模型 `/bmcp_lvm_fs/xliu969/models/Qwen2.5-0.5B-Instruct`，含本地 tokenizer 和 safetensors，复跑可通过 `MODEL_DIR` 指定本地模型目录 |

[通用 PPU 锁](../../../stack.lock.thead-ppu.v1.yaml)登记的是 vLLM 0.19。FlagMemory RUNBOOK 记录这一版本缺少 connector import 所需的 `PIN_MEMORY`，并为该 connector 单独登记了 vLLM 0.24 镜像。runner 按 RUNBOOK 的容器配方启动，严格核对镜像 ID、digest 和 FlagMemory 提交后使用镜像 ID 启动。它沿用 [T3 探针](../../../device-context/PPU/probes/run_t3_ppu_serve_20261014.sh) 和 [辅助脚本](../../../device-context/prototype/scripts/serve_standard.sh) 的 localhost 服务方式，在独立容器内部使用 `127.0.0.1:8100`。服务容器仅授予所选 PPU 的设备节点和两个控制节点，容器内使用重编号后的 `CUDA_VISIBLE_DEVICES=0`。

FlagMemory 文档另有一项已知风险。发布镜像的 reference dispatch 注册问题可能导致 vLLM 引擎启动失败。本次未到该阶段，复跑使用定档镜像原样并记录启动日志。本轮也没有测试高并发或 KV 召回。现场盘点期间卡 1 的利用率和显存有变化，正式判据以本轮前后存档为准。

## 单命令复跑

通过 `ssh PTG_0` 登录并等到卡和容器映射满足门槛后执行。

```bash
bash ~/runtime-team-e2e-vllm-kv-offload-ppu-20261208/dev/memory/cases/e2e-vllm-kv-offload-ppu/run.sh
```

| 执行体 | 通过判据 |
| --- | --- |
| `scripts/inventory.py` | 现场核对宿主卡、计算进程和容器映射。probe 与 serve 各自启动前再次检查 |
| `scripts/container.sh probe` | 纯 PyTorch 枚举一张可见卡，在 `cuda:0` 分配并清零 4 KiB，完成同步并打印 `PPU_PROBE_PASS`，进程预算约 60 秒 |
| `scripts/container.sh serve` | 通过 RUNBOOK 的 `kv_connector_module_path` 装载 `PpuSimpleCPUOffloadConnector`，开启前缀缓存并为 CPU 池配置 1 GiB。由同容器的 `/v1/models` 响应确认就绪 |
| `scripts/request.py` | 一次 `POST /v1/completions` 取得 HTTP 200 和非空生成 token，且从请求开始后的 stderr 中同时观察到 `[PpuOffload-SCHED]` 及正块数的 `[PpuOffload-DMA] store`。此处验证调度接线和换出动作 |
| `scripts/summary.py` | 写出三态结果和证据路径。runner 按本轮唯一标签清理容器，再核对设备状态 |

退出码 `0` 对应 PASS，`1` 对应 FAIL，`2` 对应 ERROR。新一轮完整证据进入独立的大盘目录，工作树内的 `evidence/summary.json` 更新为该轮结果。当前交付验证了选卡拦截和证据落盘路径，探针、服务与推理路径仍待真卡执行。
