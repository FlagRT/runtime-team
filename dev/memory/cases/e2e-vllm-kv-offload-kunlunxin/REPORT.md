# P800-D · FlagMemory KV 卸载 vLLM 服务验收

2026-12-08 13:28 至 13:34（UTC+8），P800-D（`VM-20-44-ubuntu`）。**结果「ERROR」，停在 vLLM 服务就绪。** 两轮容器都通过严格基线核对。第一轮遇到 Gloo 网卡绑定错误。验收入口改用回环接口后，第二轮通过分布式初始化，但在 240 秒内未达到就绪。尚无真实推理或 KV 搬运证据。

| 步骤 | 结果 | 证据 |
| --- | --- | --- |
| 1. 核对卡 5 和候选卡 | ERROR | 原入口误把 XPU 设备节点后缀当成 `xpu-smi` 索引。按 PCI 地址更正后，索引 5 有容器映射，实际授予的索引 6 启动前空闲 |
| 2. 启动单卡环境容器 | PASS | 两轮 `up.sh --strict` 启动前后均通过镜像 ID 和 FlagMemory 提交核对，只授予 `/dev/xpu5` 与 `/dev/xpuctrl` |
| 3. 启动带 connector 的 vLLM 服务 | ERROR | 第一轮 Gloo 找不到 eth0。第二轮解析了 KV transfer 配置、初始化了分布式进程组，随后在选定昆仑芯 attention backend 后等待就绪超时 |
| 4. 发送真实推理请求 | 未执行 | `GET /v1/models` 就绪检查未通过，未发送 `POST /v1/completions` |
| 5. 验证 connector 生效 | 未执行 | 未获得 XPU worker 替换、缓存注册或搬运完成日志 |
| 6. 收尾核验 | PASS | 两个自建容器均已删除，第二轮 EngineCore PID 已退出，索引 6 回到零显存、零进程、零容器映射。两轮前后 Docker 容器名单一致 |

## 设备与证据

| xpu-smi 索引 | PCI 地址与设备节点 | 启动前 | 第二轮运行中 | 收尾后 |
| --- | --- | --- | --- | --- |
| 5 | `0000:9c:00.0`，`/dev/xpu7` | 0 MiB、0%、无进程，已有 `unified-ir-xpu-card5-health-20261201` 映射 | 0 MiB、0%，原有映射保持 | 0 MiB、0%、无进程，原有映射保持 |
| 6 | `0000:b6:00.0`，`/dev/xpu5` | 0 MiB、0%、无进程、无容器映射 | 本轮容器映射，卡显存 836 MiB，EngineCore 宿主 PID 3423948 占 804 MiB | 0 MiB、0%、无进程、无容器映射 |

两轮容器分别是 `xliu969-fm-kv-e2e-zvvemxox` 和 `xliu969-fm-kv-e2e-0rrosqas`。实际用到索引 6 源于预检编号错误。按 PCI 地址重算存档后，索引 6 在启动前没有其他容器或进程占用。识别错位后停止实机重试，只核验了修正后的选卡逻辑与 Compose 解析结果。只读核对确认现场唯一空闲候选是索引 6，解析结果与第二轮实际授予的节点相同。

仓内证据见 [机器可判结果](evidence/summary.json)、[启动前](evidence/occupancy-before.txt)、[运行中](evidence/device-during.txt)、[收尾后](evidence/occupancy-after.txt)、[Gloo 报错](evidence/startup-gloo.txt) 和 [就绪超时](evidence/startup-timeout.txt)。

宿主完整日志位于 `/tmp/e2e-vllm-kv-offload-kunlunxin-zvvemxox/`（首轮）和 `/tmp/e2e-vllm-kv-offload-kunlunxin-0rrosqas/`（第二轮）。每轮保留 `xpu-smi-{before,after}.txt`、`docker-ps-{before,after}.txt`、`up-strict.log`、`vllm.log` 和 `down.log`。第二轮另保留 PCI 对照、容器 inspect、Docker PID 表、运行中显存和只读预检结果。

## 环境与复跑

| 依赖 | 取值或来源 |
| --- | --- |
| 宿主 | P800、Docker Compose、`xpu-smi`、Python 3 与 PyYAML。空闲要求为零显存、零利用率、无 XPU 进程、无运行中容器映射。入口利用 sysfs 与 `xpu-smi` 的 PCI 地址交叉核对 |
| 镜像 | `dev/stack.lock.kunlunxin.v1.yaml` 的 `lock.infer`。入口派生 `dev/images/kunlun-infer-vllm/v1/env/v1` 的专用 Compose 项目。锁定镜像 `tele4` 的 ID 为 `sha256:e180a0dd4267ebdfbce4ea5434710870a6ea7e96118457538cc02442907d54b1` |
| FlagMemory | 只读挂载 `~/runtime-team/FlagMemory`，现场干净提交为 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`，由严格基线核对 |
| 模型 | 机器已有生成模型 `Qwen/Qwen2.5-1.5B`，目录为 `/data2/xliu969/models/Qwen2.5-1.5B`。本机来源记录登记为 `hf-mirror.com` 镜像修订 `8faed761d45a263340a0528343f099c05c9a4323`，权重 LFS SHA-256 为 `a961db72e75d52b18e6b0c9d379e51a26973b233385e0e127fdda7d648aec796` |

在 P800-D 上复跑。环境变量 `XPU_CARD` 表示优先的 `xpu-smi` 索引，入口会检查其容器映射及进程占用，并在授予设备前重新核对。必要时可用 `MODEL_DIR` 和 `FLAGMEMORY_ROOT` 指定本机路径。

```bash
cd ~/runtime-team-e2e-vllm-kv-offload-kunlunxin-20261208
XPU_CARD=5 bash dev/memory/cases/e2e-vllm-kv-offload-kunlunxin/run.sh
```

容器内使用逻辑卡 0，沿用 F2 的 `DC_BACKEND=kunlun` 和默认端口 8100。服务绑定容器内 `127.0.0.1`，运行环境使用 `network_mode: none`，Gloo 指定 `lo`。生成请求使用 `/v1/completions`。KV 参数采用 RUNBOOK 的 `XpuSimpleCPUOffloadConnector`、`flagmemory.tiering.offload.xpu` 和 8 GiB host 池，按 FlagMemory 内的服务探针显式设 `kv_role=kv_both`。

完整通过条件包括模型就绪、一次 HTTP 200 的非空生成、同一请求的 connector lookup、XPU worker 替换、KV 缓存注册、copy backend 启动，以及至少一个非空 D2H store 的 worker 完成回报。入口显示 `overall` 与退出码，0 为 PASS，1 为 FAIL，2 为 ERROR。就绪再次超时时，使用入口打印目录下的 `vllm.log` 检查最后一个初始化阶段。两轮均没有修改 FlagMemory 或 device-context 源码。

## 现场发现

- 锁定推理镜像的 Gloo 在首轮使用 eth0，和本 case 的隔离网络不兼容。仅在 case 启动脚本里指定回环接口，解决了该首轮报错。第二轮初始化停滞的具体根因未确定。
- vLLM 发出缺少 `vllm._C`、未识别部分 FL 环境变量和回退到 `0.0.0.0` 作为分布式初始化地址的警告。这些警告保留在日志中，现场未另行处理。
- 现行推理环境历史基线登记的 FlagMemory 为 `58e60a94929e8920166fe634b1709290fef1bf4f`。已知两提交的 `flagmemory/` 源码树相同，case 临时环境使用现场提交，原环境基线保持原状。

## Git

个人分支为 `xliu969/e2e-vllm-kv-offload-kunlunxin-20261208`，独立 worktree 基于本轮 `git ls-remote` 确认的 `origin/dev-1.0` 头 `d0804ed3d23d266330f0121e124bbc615b15e79f`。验收入口来自此前留档的提交 `d70ef8574ccf373f8674f9538f15d27164d68c0c`。本轮交付 commit SHA、push 和远端 SHA 核验见宿主 `/tmp/e2e-vllm-kv-offload-kunlunxin-0rrosqas/git-verification.txt`。
