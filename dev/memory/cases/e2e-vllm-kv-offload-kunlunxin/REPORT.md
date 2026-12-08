# P800-D · FlagMemory KV 卸载 vLLM 服务验收

2026-12-08 12:41 +08:00，P800-D（`VM-20-44-ubuntu`）。**结果 `ERROR`，停在选卡。** 8 张卡都被运行中的容器映射。卡 5 的显存和利用率均为零，XPU 进程表为空，但它有四个容器映射。此次未用卡、未起容器，真实服务、推理响应和 connector 生效情况均待实机验证。

| 步骤 | 本轮结果 | 证据 |
| --- | --- | --- |
| 1. 核对卡 5 与替代卡 | `ERROR` | 逐卡交叉核对 `xpu-smi`、`docker ps`、`docker inspect`。无卡满足全部空闲条件，未换卡 |
| 2. 用 `up.sh --strict` 启动单卡容器 | 未执行 | 单独核对了 Compose 解析结果、本地镜像 ID 和 FlagMemory commit；未执行 `up.sh` |
| 3. 启动带 connector 的 vLLM | 未执行 | 未生成服务日志 |
| 4. 发出真实推理并验证响应 | 未执行 | 无 HTTP 响应证据 |
| 5. 核对 connector 参与请求和卸载 | 未执行 | 无 worker、缓存注册或 DMA 事件证据 |
| 6. 收尾核对 | `PASS` | 前后 Docker 容器名单与各卡的显存、利用率、进程和容器映射一致。本轮创建容器数为零 |

## 设备证据

| 物理卡 | 前置核对 | 收尾核对 |
| --- | --- | --- |
| 5（首选） | 0 MiB、0%、0 个 XPU 进程、4 个容器映射 | 同左 |
| 0 | 53,978 MiB、0%、6 个 XPU 进程、7 个容器映射 | 同左 |
| 1、2、3、4、6、7 | 各卡 0 MiB、0%、0 个 XPU 进程、各 4 个容器映射 | 同左 |

三个运行中容器 `x-model-kunlunxin-v1.0-1202`、`zhenghaojia-EVALX-P800-5`、`zhaoweiming-f06-v51e-baseline` 都显式映射了 `/dev/xpu0` 至 `/dev/xpu7`。另有 `unified-ir-xpu-card6-health-20261201` 将物理 `/dev/xpu5` 映射为容器内 `/dev/xpu0`。

仓内保留 [机器可判结果](evidence/summary.json)、[前置摘录](evidence/occupancy-before.txt)与[收尾摘录](evidence/occupancy-after.txt)。宿主完整输出位于 `/tmp/e2e-vllm-kv-offload-kunlunxin-kw2a1_24/`，文件为 `xpu-smi-{before,after}.txt`、`docker-ps-{before,after}.txt` 和 `device-mappings-{before,after}.json`。

## 复跑

| 依赖 | 取值或来源 |
| --- | --- |
| 宿主与设备 | P800、Docker Compose、`xpu-smi`、Python 3 与 PyYAML。空闲卡必须同时满足零显存、零利用率、无 XPU 进程和无容器映射 |
| 镜像 | 从 `dev/stack.lock.kunlunxin.v1.yaml` 的 `lock.infer` 引用 `dev/images/kunlun-infer-vllm/v1/env/v1`。P800-D 本机 `tele4` 镜像 ID 与基线一致，为 `sha256:e180a0dd4267ebdfbce4ea5434710870a6ea7e96118457538cc02442907d54b1` |
| FlagMemory | 默认在 `~/runtime-team/FlagMemory`，固定为已核对的干净提交 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`。以只读方式挂到 `/workspace/FlagMemory`，通过 `PYTHONPATH` 加载 |
| 模型 | 已有生成模型 `Qwen/Qwen2.5-1.5B`，目录 `/data2/xliu969/models/Qwen2.5-1.5B`。同目录上级的来源记录 `qwen2.5-1.5B.provenance.json` 登记为 `hf-mirror.com` 镜像的 `8faed761d45a263340a0528343f099c05c9a4323` 修订，权重 LFS SHA-256 为 `a961db72e75d52b18e6b0c9d379e51a26973b233385e0e127fdda7d648aec796` |

在 P800-D 上执行下面的单命令入口。默认优先物理卡 5，并重新核对所有候选卡。可用 `XPU_CARD` 改首选卡，用 `MODEL_DIR` 或 `FLAGMEMORY_ROOT` 指定本机路径。

```bash
cd ~/runtime-team-e2e-vllm-kv-offload-kunlunxin-20261208
XPU_CARD=5 bash dev/memory/cases/e2e-vllm-kv-offload-kunlunxin/run.sh
```

选卡通过后，入口派生本轮专用 Compose 项目并运行 `up.sh --strict`。容器只获授选定物理卡和 `/dev/xpuctrl`，容器内以 `CUDA_VISIBLE_DEVICES=0` 选择逻辑卡，沿用 F2 的 `DC_BACKEND=kunlun` 和默认端口 8100。服务显式绑定容器内 `127.0.0.1`，容器采用 `network_mode: none`。F2 使用 pooling 和 embedding 验证服务，本 case 使用生成模型及 `/v1/completions` 来覆盖生成 KV。connector 按 RUNBOOK 设 `XpuSimpleCPUOffloadConnector`、模块路径 `flagmemory.tiering.offload.xpu` 与 8 GiB host 存储，并按 FlagMemory 仓内的 P800 服务探针显式设 `kv_role=kv_both`。

通过条件为 `/v1/models` 能返回预期模型，一次 `/v1/completions` 返回 HTTP 200 和非空生成，且同一请求有 scheduler lookup，XPU worker 替换、缓存注册、copy backend 启动均留证，至少一个非空 D2H store 事件有 worker 完成回报。完整日志、请求、响应及 marker 原件留在宿主本轮 `/tmp/` 目录。退出码 `0` 为 `PASS`，`1` 为 `FAIL`，`2` 为 `ERROR`。入口会清理本轮项目并复核卡与容器；当前现场只验证了无空闲卡时的停止路径。

## 现场发现

- 健康检查容器名中的卡号不等于物理卡号。`card5-health` 实际映射物理卡 7，`card6-health` 实际映射物理卡 5。映射表按 `/dev/xpuN` 的宿主设备记录。
- 现行推理环境的历史 FlagMemory 基线钉在 `58e60a94929e8920166fe634b1709290fef1bf4f`，现场克隆为 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`。两提交的 `flagmemory/` 树无差异。复跑入口在本轮临时环境声明中核对现场提交，原基线无需编辑。
- 现场 XPU RUNBOOK 提供了启动参数和 `triton` 的 `pow` 报错说明。具体生效与搬运判据取自同目录的 `connector.py`、`xpu_worker.py`、`xpu_copy_backend.py`。本轮没有启动 vLLM，因此也没有观测到这条已知日志。

## Git

使用已就位的独立 worktree 和个人分支 `xliu969/e2e-vllm-kv-offload-kunlunxin-20261208`。当轮 `git ls-remote` 核对的 `origin/dev-1.0` 基点为 `d0804ed3d23d266330f0121e124bbc615b15e79f`。交付 commit SHA、push 输出和同名远端分支的核验记录保存在宿主 `/tmp/e2e-vllm-kv-offload-kunlunxin-kw2a1_24/git-verification.txt`。
