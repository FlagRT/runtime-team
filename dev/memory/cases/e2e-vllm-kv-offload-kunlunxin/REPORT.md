# P800-D · FlagMemory KV 卸载 vLLM 服务验收

## 2026-12-08 根因排查收尾（UTC+8）

**本轮结果「ERROR」，止于设备同步。** 选卡和严格容器基线核对通过，容器成功获授索引 6（PCI `0000:b6:00.0`，宿主节点 `/dev/xpu5`）。首选的索引 5（PCI `0000:9c:00.0`，宿主节点 `/dev/xpu7`）仍有既有健康检查容器映射，本轮探针使用的是前者。12:41 的验收因没有可授予的卡止于选卡，13:28 至 13:34 的两次启动记录见下文。此次已经正确选卡并进入容器，设备操作仍未完成。

| 探针或对照 | 观测 | 仓内证据 |
| --- | --- | --- |
| 纯 PyTorch，基础配置、启用 KL3、共享内存 4 GiB、桥接网络加共享内存 4 GiB | 每轮均识别到一张卡。`torch.ones` 返回了逻辑卡 `cuda:0` 上的张量，`alloc_sync` 随后的 `torch.cuda.synchronize()` 均记录 `HANG after 60.0s` | [基础](evidence/diag-probes/lab-probe-base.log)、[KL3](evidence/diag-probes/lab-probe-kl3.log)、[4 GiB](evidence/diag-probes/lab-probe-shm4g.log)、[桥接网络](evidence/diag-probes/lab-likerag.log) |
| 早期纯 PyTorch 探针 | `alloc_device` 阶段打印张量信息后记录 `HANG after 90.0s` | [早期探针](evidence/diag-probes/lab-torchprobe.log) |
| vLLM 禁用 KV connector | `KV_TRANSFER_CONFIG=none`，240 秒就绪检查超时 | [无 connector 对照](evidence/diag-probes/lab-noconn.log) |
| 15:10 严格容器验收 | 启动前的纯 PyTorch 探针 60 秒超时，vLLM 服务、推理和 connector 验证均未执行 | [验收输出](evidence/diag-probes/official-run-1.log)、[探针输出](evidence/device-probe.txt)、[容器内进程](evidence/diag-probes/docker-top-during.txt) |

纯 PyTorch 探针在调用 vLLM 和 FlagMemory connector 之前就卡在设备同步，且多种容器配置下结果一致。本轮止步原因判定为昆仑芯 P800 的设备/驱动层挂死，vLLM 启动参数和 connector 配置均未参与触发这次挂死。该签名与团队于 2026-12-01 提交给昆仑芯、等待厂商回复的「设备端清零超时并触发驱动内核异常」同类。按该内部记录，P800-D 八张卡及 P800-C 索引 0 均曾复现，更换镜像和算子运行时版本后仍复现，vLLM 输入缓冲区清零也可触发驱动异常。本轮直接验证的是索引 6 的纯 PyTorch 挂死，驱动内核异常与跨卡、跨镜像复现范围引自既有缺陷记录。

机器可判结果见 [summary.json](evidence/summary.json)。严格容器通过，`device_probe` 为 `ERROR`，`vllm_ready`、`inference` 和 `connector_offload` 为 `NOT_RUN`。旧探针在启动前已退出，其[原始结果](evidence/diag-probes/probe.json)将异常记在 `vllm_ready`，收尾按实际停止的阶段登记。

现场复查时，索引 5、6 均为 0 MiB、0% 利用率、无 XPU 进程。索引 5 仍映射既有健康检查容器，索引 6 无容器映射。未发现本 case 残留容器或进程。正式验收容器的移除见 [down.log](evidence/diag-probes/down.log)，前后映射见 [启动前](evidence/occupancy-before.txt)和[清理后](evidence/occupancy-after.txt)，复查见 [cleanup-check.txt](evidence/diag-probes/cleanup-check.txt)。

复核原始证据时，在 `/data2/xliu969/e2e-diag-20261208/` 查看 `lab-*.log` 的 `selected_card`、`selected_pci`、`steps` 和 `outcome`，以及 `official-run-1.log` 的最终判定。探针步骤定义见同目录 `diag/torch_copy_probe.py`。在 `/tmp/e2e-vllm-kv-offload-kunlunxin-ikdxyxpw/` 交叉核对 `container-inspect.json` 的设备映射、`xpu-smi-{before,after}.txt`、`device-mappings-{before,after}.json`、`docker-ps-{before,after}.txt` 和 `down.log`。关键日志已逐份归档到 [evidence/diag-probes](evidence/diag-probes)。

`host.py` 和 `serve.py` 已恢复到 `dd357c3`。撤回仅用于诊断的启动前探针和证据收集改动，保留探针输出及本轮核对过的选卡、容器和收尾证据。此轮收尾仅复核现有日志和现场占用。

## 历史验收记录

12:41 无卡可授予的选卡结果见 `d70ef857` 中的报告，此轮工作目录为 `/tmp/e2e-vllm-kv-offload-kunlunxin-kw2a1_24/`。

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

这两次启动的仓内证据见 [运行中](evidence/device-during.txt)、[Gloo 报错](evidence/startup-gloo.txt)和[就绪超时](evidence/startup-timeout.txt)。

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

- 锁定推理镜像的 Gloo 在首轮使用 eth0，和本 case 的隔离网络不兼容。仅在 case 启动脚本里指定回环接口，解决了该首轮报错。第二轮初始化停滞随后由本报告开头的纯 PyTorch 探针进一步定位。
- vLLM 发出缺少 `vllm._C`、未识别部分 FL 环境变量和回退到 `0.0.0.0` 作为分布式初始化地址的警告。这些警告保留在日志中，现场未另行处理。
- 现行推理环境历史基线登记的 FlagMemory 为 `58e60a94929e8920166fe634b1709290fef1bf4f`。已知两提交的 `flagmemory/` 源码树相同，case 临时环境使用现场提交，原环境基线保持原状。

## Git

个人分支为 `xliu969/e2e-vllm-kv-offload-kunlunxin-20261208`，独立 worktree 基于本轮 `git ls-remote` 确认的 `origin/dev-1.0` 头 `d0804ed3d23d266330f0121e124bbc615b15e79f`。验收入口来自此前留档的提交 `d70ef8574ccf373f8674f9538f15d27164d68c0c`。历史交付的 SHA 核验见宿主 `/tmp/e2e-vllm-kv-offload-kunlunxin-0rrosqas/git-verification.txt`。本次收尾提交接续 `dd357c3`，push 与远端 SHA 核验见宿主 `/tmp/e2e-vllm-kv-offload-kunlunxin-ikdxyxpw/git-verification.txt`。
