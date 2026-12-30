# thead-ppu-runtime v4

## 用途与现状

这是平头哥 PPU 训练腿的本组派生基座镜像。父镜像为本组自建的派生基座 `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-x86_64`（配方 [`v2`](../v2/README.md)），其自身派生自 FlagTree 官方基座并以单个 wheel 装入 triton 与 flagtree。本组在其上以发行 wheel 装入设备执行上下文、显存池管理器和框架接入，供训练环境使用。本层只做加法，不改父镜像任何已有内容。
三个组件从[锁定清单](assets/wheels.lock)登记的发行 wheel 装入父镜像的目标解释器 `/usr/local/bin/python3`。`repro_status` 为 🟡：配方与构建输入齐备，完整重建等价性未验证。

- 镜像 tag 为 `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64`。
- 父镜像 image ID 为 `sha256:1ba7ead15378160ba9aa1dafcfb77686de6b16732590ffab062bab19c60c32b8`。父镜像在本组内构建、未推送镜像仓库，没有 registry digest；其身份以该完整 image ID 为准，构建入口按此核对。
- 本镜像的完整 image ID、构建时间与固化形态冒烟结果按[产物登记时点](REBUILD.md#产物登记时点)登记；离线包尚未产出，口径见[归档清单](ARCHIVE.md)「当前状态」。
- registry digest 待镜像推送至镜像仓库并核对后登记。当前分发方式为本目录配方重建；[离线归档](ARCHIVE.md)尚未产出。
- 版本事实以镜像基线 `image.baseline.yaml` 为准，由 `dev/lib/baseline.py export` 生成。首发运行环境目录为 `env/v0`，由镜像基线的 `image.env_current` 指向。

### 入档门槛与资产来源

本目录交付形态为本组构建的派生镜像，父镜像同为本组构建的派生镜像，仓内有其配方与镜像基线。

| [镜像目录规范第 4.5 节](../../README.md#45-入档门槛) | 当前判断 |
|---|---|
| 1. 镜像基线记录版本事实与来源 | 镜像基线在构建后由工具导出。三个固化包归入 `baked_packages`，以实装版本与构建上下文 wheel 的 SHA-256 为锚；父镜像自带资产按父镜像的 tag 与 image ID 继承登记。 |
| 2. `repro_status` 至少为 🟡 | 配方与已核对的构建输入齐备。升 🟢 需要实机重建并做功能等价比对。 |
| 3. 上游发布镜像的无配方例外 | 不适用：父镜像与本镜像都有本组配方，按自建镜像入档。父镜像继承的 FlagTree 官方基座由 [`v2` 的镜像基线](../v2/image.baseline.yaml)登记其 tag 与 registry digest。 |

| 来源类别 | 派生镜像基线中的归属 |
|---|---|
| 厂商官方基座 | 父镜像自带的平头哥 PPU SDK（镜像内 `/opt/t-head`）、torch 2.10.0、torchvision、AcclEP-P 集合通信库（镜像内 `/opt/accl-p`）、transformers 与 vllm 均为被动继承，本组配方未声明。triton 3.6.0 与 flagtree 由父镜像 `v2` 的派生层以单个 wheel 装入。 |
| 本组构建装入 | 三个发行 wheel 由本目录配方装入，归入 `baked_packages`，以实装版本与构建上下文 wheel 的 SHA-256 为锚。下载直链见[锁定清单](assets/wheels.lock)，`wheel.source` 由工具记录为仓内构建上下文路径。 |
| 验证时引用 | 验证脚本、模型与临时挂载的代码进验证或运行环境声明；仅运行时使用的资产不进入镜像基线。固化验收不得以挂载或环境层包覆盖三个组件。 |
| 宿主机环境 | 宿主 PPU 设备节点（`/dev/alixpu`、`/dev/alixpu_ctl` 与所用卡的 `/dev/alixpu_ppuN`）按真卡样例的运行配置授予，随真卡验收核对。宿主网卡名 `bond0` 与宿主主机名解析按下节的运行环境声明处理。PPU SDK 在镜像内，无需挂载宿主驱动。 |

## 复现

| 前置条件 | 获取方式 |
|---|---|
| Linux x86_64、可用 Docker | 使用具备 Docker 权限的平头哥构建节点。构建 wheel 层无需 PPU。 |
| 父镜像、目标解释器 | 父镜像为 `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-x86_64`，默认解释器为 `/usr/local/bin/python3`（Python 3.12.3）。获取与核对见[重建步骤](REBUILD.md)。 |
| 构建输入 | 三个发行 wheel 位于 `assets/wheels/`。缺件时构建入口按[直链与校验值](assets/wheels.lock)补齐；构建机无外网时须事先放入文件。 |
| 真卡验收 | 经 `ppu-smi` 核对的空闲 PPU、`/dev/alixpu` 与 `/dev/alixpu_ctl` 设备节点及实际模型目录。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的镜像 tag。离线包见[归档清单](ARCHIVE.md)。

### 启动运行环境

首发运行环境目录为 [`env/v0`](env/v0/docker-compose.yml)，装配由 `docker-compose.yml` 声明，镜像引用由工具生成的 `env.baseline.yaml` 登记。该目录记录首发推荐环境与真卡验收使用的同一套配置。环境使用 `runc`，以容器内 `root`（UID/GID `0:0`）运行 `sleep infinity` 管理容器生命周期。镜像默认入口会调用 SDK 环境设置与设备探针，本环境直接启动生命周期进程，SDK 变量由镜像环境固化。容器使用宿主网络与宿主 IPC 命名空间，映射两张选定卡的设备节点与两个共享节点，并只读挂载宿主模型目录。测试文件由验收样例临时提供，环境声明不含组件仓挂载。

| 保留项 | 用途 |
|---|---|
| 设备节点 `/dev/alixpu`、`/dev/alixpu_ctl` 与两张选定卡的 `/dev/alixpu_ppuN` | 由 `PPU_CARD0` 和 `PPU_CARD1` 指定，无默认值。容器内设备序号按映射次序为 0 和 1：单卡样例用序号 0，两卡训练样例用 0 和 1。 |
| 宿主网络、宿主 IPC、`shm_size: 32g`、`memlock` 无上限与 `SYS_PTRACE` | 训练与服务化样例按进程间共享内存和锁页内存运行，并在容器内监听本机端口由同机消费方访问；`SYS_PTRACE` 供样例的进程级诊断使用。 |
| `FLAGRT_MODELS_DIR` 指定的宿主模型目录 | 只读挂载到容器内 `/workspace/models`，提供样例引用的模型素材。须为现有宿主绝对路径，容器不向其写入。 |
| 镜像内的设备执行上下文、显存池管理器和框架接入 | 由目标解释器的镜像内安装提供。环境声明中的 `mounted_repos` 与 `env_packages` 均为空，避免同名覆盖。 |
| `extra_hosts` 的 `ai-server:127.0.0.1` | 宿主网络下宿主主机名不在 DNS 中，两卡训练样例的 `torchrun` 会在 rendezvous 阶段等满超时；该条目把主机名解析到回环。 |
| `NCCL_SOCKET_IFNAME: bond0` | 镜像把该变量写死为 `eth0`，而本机真实网卡是 `bond0`，不覆盖则集合通信引导找不到可用接口。该值随执行机的网卡名而定。 |
| 容器内 `/tmp/flagrt-cache` | 固定 XDG、vLLM、Triton、TorchInductor 和 Hugging Face 的缓存位置，写入容器可写层。 |
| `/workspace` 与进程健康检查 | 工作目录在容器内，健康检查核对 PID 1 为 `sleep`。 |

从协作仓根运行。启动脚本按宿主 `PATH` 查找 `python3`，本工具链要求宿主解释器为 3.8 或更高（见 [环境规范](../../../ENV-SPEC.md) §4）；默认 `python3` 低于该下限的宿主，用 `FLAGRT_PYTHON` 指定达标解释器，不达标时启动脚本在调用基线工具前即报错退出。

```bash
PPU_CARD0=<已核验的空闲卡> PPU_CARD1=<已核验的空闲卡> FLAGRT_MODELS_DIR=<宿主模型目录> \
  bash dev/lib/up.sh dev/images/thead-ppu-runtime/v4/env/v0 --strict
# 宿主默认 python3 低于下限时（实例：平头哥两台机器为 3.6.8）
PPU_CARD0=<已核验的空闲卡> PPU_CARD1=<已核验的空闲卡> FLAGRT_MODELS_DIR=<宿主模型目录> \
  FLAGRT_PYTHON=/usr/bin/python3.11 bash dev/lib/up.sh dev/images/thead-ppu-runtime/v4/env/v0 --strict
PPU_CARD0=<同上> PPU_CARD1=<同上> FLAGRT_MODELS_DIR=<同上> \
  docker compose -f dev/images/thead-ppu-runtime/v4/env/v0/docker-compose.yml down
```

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 三个 wheel 的 SHA-256 均为 `OK`，退出码为 0 | 三个输入均通过 |
| `./build.sh` 的父镜像核对 | 输入校验 | 父镜像 image ID 与登记值逐字一致；不一致或镜像缺失时在开建前退出 | 通过（构建日志见 [`evidence/build-log.txt`](evidence/build-log.txt)） |
| [配方内的构建期自检](Dockerfile.repro) | 验证 | 三个发行包的版本等于登记值，三个顶层模块都自镜像内 `site-packages` 加载，进程内 `sys.flags.safe_path` 为真；任一不满足即构建失败 | 随构建通过 |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 版本匹配、镜像内记录的 wheel SHA-256 与基线一致、模块可导入并从镜像内 `site-packages` 加载、包归属和安装记录匹配、搜索路径上无同名模块、父镜像查不到三个包 | 通过，[固化形态冒烟结果](evidence/summary.json)总判定为 `PASS` |
| [运行环境严格启动](env/v0/docker-compose.yml) | 运行环境核对 | 装前与装后两次 `[PASS] image` 指向同一 image ID，退出码为 0；容器健康检查为 `healthy`；模型目录在容器内为只读；宿主被挂载路径与工作副本在装配前后无 root 属主产物 | 通过，退出码 0（[严格启动记录](evidence/env-strict-start.txt)、[宿主属主对照](evidence/host-root-ownership.txt)） |
| `python3 dev/lib/baseline.py check --image dev/images/thead-ppu-runtime/v4`（仓根） | 版本核对 | 退出码为 0，镜像 ID、wheel 版本及 SHA-256 核对通过 | 通过，退出码 0（[核对记录](evidence/baseline-check.txt)；`--online` 在本镜像上等同离线复核，三个固化包的索引页均为空、制品来源为构建上下文文件） |
| [平头哥验收入口](../../../device-context/PPU/probes/run_acceptance_ppu.sh) | 真卡验收 | 沿用该入口各段的原有判据 | 总退出码 0、总判定通过，十三段各段判定均为通过（[本轮证据目录](evidence/baked-20261228-r22/)）；跳过分支与边界读数见发版说明的验收覆盖节 |

本镜像其余的已知限制与解除条件登记在[平头哥 PPU 训练腿发版说明](../../../../docs/基座发版说明-20261228-平头哥训练.md)与[现行锁定声明](../../../stack.lock.thead-ppu.v2.yaml)的限制清单。
