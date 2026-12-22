# thead-ppu-runtime v3

## 用途与现状

这是平头哥 PPU 推理腿的本组派生基座镜像。父镜像为智源 Harbor（`harbor.baai.ac.cn`）上 `flagrelease-public` 项目的 FlagRelease 系镜像 `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`，自带面向 vLLM 0.24 的推理栈（vllm、vllm-plugin-fl、FlagGems、flagtree）。本组在其上以发行 wheel 装入设备执行上下文、显存池管理器和框架接入，并以非 editable 源码形态装入带池化输出类型判断修复的 vllm-plugin-fl，供推理环境使用。
三个组件从[锁定清单](assets/wheels.lock)登记的发行 wheel 装入父镜像的目标解释器 `/usr/local/bin/python3`。`repro_status` 为 🟡：配方与构建输入齐备，完整重建等价性未验证。
vllm-plugin-fl 按同一[锁定清单](assets/wheels.lock)登记的提交 `b15ff43d94dbe7a8ae5e8d63cf04c5daf336e977` 以源码装入同一解释器。该提交是父镜像自带插件树（标签 `v0.3.0-rc2.post3`）之上的一个提交，只改 `vllm_fl/worker/worker.py` 一行：池化输出的类型判断补入 `AsyncModelRunnerOutput`。插件在本镜像内为非 editable 安装，自镜像内 `site-packages` 加载；镜像标签 `io.flagrt.vllm_plugin_fl.ref` 与安装版本串 `0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977` 都记录该提交号。缺陷登记见协作仓 [`dev/issues/vllm-plugin-fl-pooling-dispatch/README.md`](../../../issues/vllm-plugin-fl-pooling-dispatch/README.md)。

- 镜像 tag 为 `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64`。
- 父镜像 image ID 为 `sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527`，registry digest 为 `sha256:399937f1d77a0565ffcfae386d6abc0b9f4f16b1546e9ae46f49d7d75355bb03`。
- 本镜像的完整 image ID、构建时间、固化形态冒烟结果与离线包校验值按[产物登记时点](REBUILD.md#产物登记时点)登记。
- registry digest 待镜像推送至镜像仓库并核对后登记。当前分发方式为[离线归档](ARCHIVE.md)与本目录配方重建。
- 版本事实以镜像基线 `image.baseline.yaml` 为准，由 `dev/lib/baseline.py export` 生成。首发运行环境目录为 `env/v0`，由镜像基线的 `image.env_current` 指向。

### 入档门槛与资产来源

本目录交付形态为本组构建的派生镜像。父镜像为外部基座，仓内没有它的镜像基线与本组配方；其自带资产由基线工具在导出本目录时直接从父镜像读取，来源以上节的 tag、image ID 与 registry digest 为据。

| [镜像目录规范第 4.5 节](../../README.md#45-入档门槛) | 当前判断 |
|---|---|
| 1. 镜像基线记录版本事实与来源 | 镜像基线在构建后由工具导出。三个固化包归入 `baked_packages`，以实装版本与构建上下文 wheel 的 SHA-256 为锚；vllm-plugin-fl 归入 `baked_repos`，以镜像标签 `io.flagrt.vllm_plugin_fl.ref` 的提交号为锚。 |
| 2. `repro_status` 至少为 🟡 | 配方与已核对的构建输入齐备。升 🟢 需要实机重建并做功能等价比对。 |
| 3. 上游发布镜像的无配方例外 | 适用于外部父镜像：本组无其配方，登记可拉取的 tag、registry digest 与来源。本组派生镜像有配方，按自建镜像入档。 |

| 来源类别 | 派生镜像基线中的归属 |
|---|---|
| 厂商官方基座 | 父镜像自带的平头哥 PPU SDK、torch，以及智源 FlagRelease 推理栈的 vLLM、FlagGems、flagtree 与 vllm-plugin-fl 的基座树，均为被动继承，本组配方未声明。vLLM 在镜像内为 editable 安装，源码位于镜像内 `/opt/vllm`；vllm-plugin-fl 的基座树源码位于镜像内 `/opt/vllm-plugin-FL`，不在解释器搜索路径上。 |
| 本组构建装入 | 三个发行 wheel 由本目录配方装入，归入 `baked_packages`，以实装版本与构建上下文 wheel 的 SHA-256 为锚。vllm-plugin-fl 由本目录配方按基座树加一行修复后的提交以源码装入，归入 `baked_repos`，以提交号为锚。下载直链见[锁定清单](assets/wheels.lock)，`wheel.source` 由工具记录为仓内构建上下文路径。 |
| 验证时引用 | 验证脚本、模型与临时挂载的代码进验证或运行环境声明；仅运行时使用的资产不进入镜像基线。固化验收不得以挂载或环境层包覆盖三个组件与 vllm-plugin-fl。 |
| 宿主机环境 | 宿主 PPU 设备节点（`/dev/alixpu`、`/dev/alixpu_ctl` 与所用卡的 `/dev/alixpu_ppuN`）按真卡样例的运行配置授予，随真卡验收核对。PPU SDK 在镜像内，无需挂载宿主驱动。 |

## 复现

| 前置条件 | 获取方式 |
|---|---|
| Linux x86_64、可用 Docker | 使用具备 Docker 权限的平头哥构建节点。构建 wheel 层与插件源码层均无需 PPU。 |
| 父镜像、目标解释器 | 父镜像为 `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`，默认解释器为 `/usr/local/bin/python3`（Python 3.12.3）。获取与核对见[重建步骤](REBUILD.md)。 |
| 构建输入 | 三个发行 wheel 位于 `assets/wheels/`，vllm-plugin-fl 源码压缩包位于 `assets/src/`。缺件时构建入口按[直链与校验值](assets/wheels.lock)补齐；构建机无外网时须事先放入文件。构建入口把源码压缩包解到构建上下文的 `src/vllm-plugin-FL/`。 |
| 真卡验收 | 经 `ppu-smi` 核对的空闲 PPU、`/dev/alixpu` 与 `/dev/alixpu_ctl` 设备节点及实际模型目录。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的镜像 tag。离线包见[归档清单](ARCHIVE.md)。

### 启动运行环境

首发运行环境目录为 [`env/v0`](env/v0/docker-compose.yml)，装配由 `docker-compose.yml` 声明，镜像引用由工具生成的 `env.baseline.yaml` 登记。该目录记录首发推荐环境与真卡验收使用的同一套配置。环境使用 `runc`，以容器内 `root`（UID/GID `0:0`）运行 `sleep infinity` 管理容器生命周期。镜像默认入口会调用设备探针，本环境直接启动生命周期进程。容器使用宿主网络与宿主 IPC 命名空间，映射两张选定卡的设备节点与两个共享节点，并只读挂载宿主模型目录。测试文件由验收样例临时提供，环境声明不含组件仓挂载。集合通信与服务监听绑定在回环，适用范围为单机。

| 保留项 | 用途 |
|---|---|
| 设备节点 `/dev/alixpu`、`/dev/alixpu_ctl` 与两张选定卡的 `/dev/alixpu_ppuN` | 由 `PPU_CARD0` 和 `PPU_CARD1` 指定，无默认值。容器内设备序号按映射次序为 0 和 1：单卡样例用序号 0，两卡样例用 0 和 1。 |
| 宿主网络、宿主 IPC、`shm_size: 512g`、`memlock` 无上限与 `SYS_PTRACE` | 服务化样例在容器内监听本机端口并由同机消费方按 `127.0.0.1` 访问；推理与训练样例按进程间共享内存和锁页内存运行；`SYS_PTRACE` 供样例的进程级诊断使用。 |
| `FLAGRT_MODELS_DIR` 指定的宿主模型目录 | 只读挂载到容器内 `/workspace/models`，提供样例引用的模型素材。须为现有宿主绝对路径，容器不向其写入。 |
| 镜像内的设备执行上下文、显存池管理器、框架接入和 vllm-plugin-fl | 由目标解释器的镜像内安装提供。环境声明中的 `mounted_repos` 与 `env_packages` 均为空，避免同名覆盖。 |
| `NCCL_SOCKET_IFNAME: lo` 与 `VLLM_HOST_IP: 127.0.0.1` | 把集合通信的套接字接口与服务监听地址绑到回环。两卡训练与服务化样例均在单机内完成 rendezvous，不跨节点；宿主自连非回环地址不通时，不绑定会使集合通信引导找不到可用接口、服务端 TCPStore 连接超时。本环境适用范围为单机。 |
| 容器内 `/tmp/flagrt-cache` | 固定 XDG、vLLM、Triton、TorchInductor 和 Hugging Face 的缓存位置，写入容器可写层。 |
| `/workspace` 与进程健康检查 | 工作目录在容器内，健康检查核对 PID 1 为 `sleep`。 |

从协作仓根运行。启动脚本按宿主 `PATH` 查找 `python3`，本工具链要求宿主解释器为 3.8 或更高（见 [环境规范](../../../ENV-SPEC.md) §4）；默认 `python3` 低于该下限的宿主，用 `FLAGRT_PYTHON` 指定达标解释器，不达标时启动脚本在调用基线工具前即报错退出。

```bash
PPU_CARD0=<已核验的空闲卡> PPU_CARD1=<已核验的空闲卡> FLAGRT_MODELS_DIR=<宿主模型目录> \
  bash dev/lib/up.sh dev/images/thead-ppu-runtime/v3/env/v0 --strict
# 宿主默认 python3 低于下限时（实例：平头哥两台机器为 3.6.8）
PPU_CARD0=<已核验的空闲卡> PPU_CARD1=<已核验的空闲卡> FLAGRT_MODELS_DIR=<宿主模型目录> \
  FLAGRT_PYTHON=/usr/bin/python3.11 bash dev/lib/up.sh dev/images/thead-ppu-runtime/v3/env/v0 --strict
PPU_CARD0=<同上> PPU_CARD1=<同上> FLAGRT_MODELS_DIR=<同上> WORKSPACE_ROOT=$PWD \
  docker compose -f dev/images/thead-ppu-runtime/v3/env/v0/docker-compose.yml down
```

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 三个 wheel 与 vllm-plugin-fl 源码压缩包的 SHA-256 均为 `OK`，源码压缩包的文件名与直链都含配方声明的提交号，退出码为 0 | 四个输入均通过 |
| `./build.sh` 的父镜像核对 | 输入校验 | 父镜像 image ID 与登记值逐字一致；不一致或镜像缺失时在开建前退出 | 构建机上的父镜像 image ID 与登记值逐字一致 |
| [配方内的构建期自检](Dockerfile.repro) | 验证 | 已装 vllm-plugin-fl 的版本串等于登记值，`vllm_fl` 自镜像内 `site-packages` 加载，`worker.py` 该行含 `AsyncModelRunnerOutput`，`site-packages` 内无基座 editable 安装的残留；任一不满足即构建失败 | 待构建后登记 |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 版本匹配、镜像内记录的 wheel SHA-256 与基线一致、模块可导入并从镜像内 `site-packages` 加载、包归属和安装记录匹配、搜索路径上无同名模块、父镜像查不到三个包；vllm-plugin-fl 的版本串含登记的提交号、非 editable 安装、`worker.py` 含 `AsyncModelRunnerOutput` 那一行，父镜像对照为 editable 安装 | `PASS`，见[固化形态冒烟结果](evidence/summary.json) |
| [运行环境严格启动](env/v0/docker-compose.yml) | 运行环境核对 | 装前与装后两次 `[PASS] image` 指向同一 image ID，退出码为 0；容器健康检查为 `healthy`，容器内枚举到两张选定卡并各自完成一次设备上计算；模型目录在容器内为只读；宿主被挂载路径与工作副本在装配前后无 root 属主产物 | `PASS`，见[严格启动与属主对照](evidence/env-strict-start.txt) |
| `python3 dev/lib/baseline.py check --image dev/images/thead-ppu-runtime/v3`（仓根） | 版本核对 | 退出码为 0，镜像 ID、wheel 版本及 SHA-256、vllm-plugin-fl 的提交标签核对通过 | 待镜像基线导出后核对并登记 |
| [平头哥验收入口](../../../device-context/PPU/probes/run_acceptance_ppu.sh) | 真卡验收 | 沿用该入口各段的原有判据 | 待执行并登记 |
| [显存池 wheel 安装样例](../../../memory/cases/fm-wheel-install-ppu/REPORT.md) | 功能 | 沿用样例原有判据，按镜像内已装的形态运行 | 待执行并登记 |
| [异步搬运样例](../../../memory/cases/tiering-async-ppu/REPORT.md) | 单卡功能 | 沿用样例原有判据 | 待执行并登记 |
| [KV 缓存卸载端到端样例](../../../memory/cases/e2e-vllm-kv-offload-ppu-ptg1/REPORT.md) | 真实推理服务 | 沿用样例原有判据 | 待执行并登记 |

本镜像其余的已知限制与解除条件登记在平头哥 PPU 推理腿的发版说明。
