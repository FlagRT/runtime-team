# cambricon-mlu-runtime v2

## 用途与现状

这是寒武纪 MLU590 训练腿的本组派生基座镜像。父镜像为智源 Harbor（`harbor.baai.ac.cn`）上 `flagos-runtime` 项目的 FlagOS 官方寒武纪镜像 `harbor.baai.ac.cn/flagos-runtime/flagos-runtime-cambricon-neuware4.7.2:2.3.0`，自带 NEUWARE 软件栈（torch、torch_mlu、torch_mlu_ops、triton、flagcx、flag_gems、CNCL）。本组在其上以发行 wheel 装入设备执行上下文、显存池管理器和框架接入，供训练腿运行环境使用。
三个组件从[锁定清单](assets/wheels.lock)登记的发行 wheel 装入父镜像的目标解释器 `/flagos/bin/python3`。`repro_status` 为 🟡：配方与构建输入齐备，完整重建等价性未验证。

- 镜像 tag 为 `flagrt/cambricon-mlu-runtime:2.3.0-neuware4.7.2-py312-torch2.11-torchmlu1.33.1-triton3.4.0mlu2.1.1-components-v2-x86_64`。
- 父镜像 image ID 为 `sha256:585e101ee766ebccdc1b3567214a943bda2efb13309cfc06f1b67df78d9cc34a`，registry digest 为 `sha256:2686149baef38a87cf2db0eb5072e26c419ad3cb8a74e891f62cfd68881c3f43`。
- 本镜像的完整 image ID、构建时间与固化形态冒烟结果按[产物登记时点](REBUILD.md#产物登记时点)登记。
- registry digest 待镜像推送至镜像仓库并核对后登记。当前分发方式为本目录配方重建，或按[离线归档说明](ARCHIVE.md)从构建机取离线包。
- 版本事实以镜像基线 `image.baseline.yaml` 为准，由 `dev/lib/baseline.py export` 生成。首发运行环境目录为 `env/v0`，由镜像基线的 `image.env_current` 指向；镜像验收期所用配置为 `demo/`，由 `image.demo` 指向。
- 本目录的前一版 `../v1/` 为登记式基线（`recipe: []`，FlagOS 官方镜像无仓内配方），按「追加不改写」原样保留。

### 入档门槛与资产来源

本目录交付形态为本组构建的派生镜像。父镜像为外部基座，仓内没有它的镜像基线与本组配方；其自带资产由基线工具在导出本目录时直接从父镜像读取，来源以上节的 tag、image ID 与 registry digest 为据。

| [镜像目录规范第 4.5 节](../../README.md#45-入档门槛) | 当前判断 |
|---|---|
| 1. 镜像基线记录版本事实与来源 | 镜像基线在构建后由工具导出。三个固化包归入 `baked_packages`，以实装版本与构建上下文 wheel 的 SHA-256 为锚。 |
| 2. `repro_status` 至少为 🟡 | 配方与已核对的构建输入齐备。升 🟢 需要实机重建并做功能等价比对。 |
| 3. 上游发布镜像的无配方例外 | 适用于外部父镜像：本组无其配方，登记可拉取的 tag、registry digest 与来源。本组派生镜像有配方，按自建镜像入档。 |

| 来源类别 | 派生镜像基线中的归属 |
|---|---|
| 厂商官方基座 | 父镜像自带的 NEUWARE 软件栈（torch、torch_mlu、torch_mlu_ops、triton、flagcx、flag_gems、CNCL）与解释器环境 `/flagos`，均为被动继承，本组配方未声明。档位由宿主驱动决定，现行档位与镜像见现行锁定声明。 |
| 本组构建装入 | 三个发行 wheel 由本目录配方装入，归入 `baked_packages`，以实装版本与构建上下文 wheel 的 SHA-256 为锚。下载直链见[锁定清单](assets/wheels.lock)，`wheel.source` 由工具记录为仓内构建上下文路径。 |
| 运行环境层加装 | `transformers` 由运行环境按 [环境规范](../../../ENV-SPEC.md) §3.3 在镜像之上加装（镜像与基座都不带），登记在各 `env.baseline.yaml` 的 `env_packages`，不进镜像基线。它是样例侧的模型加载依赖，不是本组交付的运行时组件。 |
| 验证时引用 | 验证脚本、模型与临时挂载的代码进验证或运行环境声明；仅运行时使用的资产不进入镜像基线。固化验收不得以挂载或环境层包覆盖三个组件。 |
| 宿主机环境 | 宿主 MLU 设备节点（`/dev/cambricon_ctl`、`/dev/cambricon_gdr`、八张卡的 `/dev/cambricon_devN` 与 `/dev/cambricon_ipcmN`，共 18 个）按声明式授予，不用容器 toolkit、不需要 `--privileged`。`cnmon` 为宿主工具，只读挂入容器；宿主无 `/usr/local/neuware`，全部 MLU 软件栈在镜像内。 |

## 复现

| 前置条件 | 获取方式 |
|---|---|
| Linux x86_64、可用 Docker | 使用具备 Docker 权限的寒武纪构建节点。构建 wheel 层无需 MLU 设备。 |
| 父镜像、目标解释器 | 父镜像为 `harbor.baai.ac.cn/flagos-runtime/flagos-runtime-cambricon-neuware4.7.2:2.3.0`，默认解释器为 `/flagos/bin/python3`（Python 3.12.13）。获取与核对见[重建步骤](REBUILD.md)。 |
| 构建输入 | 三个发行 wheel 位于 `assets/wheels/`。缺件时构建入口按[直链与校验值](assets/wheels.lock)补齐；构建机无外网时须事先放入文件。 |
| 真卡验收 | 经 `cnmon` 核对的空闲 MLU（显存处于驱动基线、零计算进程）、18 个设备节点、宿主 `cnmon` 与实际模型目录。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的镜像 tag。

### 启动运行环境

首发运行环境目录为 [`env/v0`](env/v0/docker-compose.yml)，装配由 `docker-compose.yml` 声明，镜像引用与环境层包由工具生成的 `env.baseline.yaml` 登记。镜像验收期使用 [`demo`](demo/docker-compose.yml)，与 `env/v0` 只差一项：`demo` 额外把协作仓根只映射到容器内 `/workspace`，供验收探针代码取用；正式环境不作此声明（[环境规范](../../../ENV-SPEC.md) §3.4）。两套装配均显式从头撰写，不以 compose 继承手段复用既有环境。

| 保留项 | 用途 |
|---|---|
| 18 个设备节点 | `cambricon_ctl` 是设备访问前提（缺它则 `cnmon` 与设备枚举失效），`cambricon_gdr` 为 GDR 直通，`cambricon_ipcmN` 为卡间 IPC 通道（CNCL 用）。映射全部八卡 ⇒ 容器内逻辑号等于宿主物理号，实际用卡由 `MLU_VISIBLE_DEVICES` 授予。 |
| 宿主网络、`shm_size: 64g`、`SYS_PTRACE` 与 `seccomp=unconfined` | 样例在容器内监听本机端口并由同机消费方按 `127.0.0.1` 访问；训练样例按进程间共享内存运行；`SYS_PTRACE` 供样例的进程级诊断使用。 |
| 只读挂入的宿主 `cnmon` | 宿主无 NEUWARE、镜像也不自带该工具，不挂则容器内无法查卡。 |
| `MLU_MODELS_DIR` 指定的宿主模型目录 | 只读挂载到容器内 `/root/models`，提供样例引用的模型素材。须为现有宿主绝对路径，容器不向其写入；缺省不给值即拒绝启动。 |
| 镜像内的设备执行上下文、显存池管理器与框架接入 | 由目标解释器的镜像内安装提供。环境声明的 `mounted_repos` 为空，避免同名覆盖。 |
| 环境层包 `transformers` | 镜像与基座都不带，由 `up.sh` 起容器后按 `env_packages` 登记幂等安装，`--strict` 装完核对容器内已装版本。两腿样例的模型加载依赖它。 |
| 容器内 `/tmp/flagrt-cache` | 固定 XDG、Triton、TorchInductor 与 Hugging Face 的缓存位置，写入容器可写层。 |
| 进程健康检查 | 核对 PID 1 为 `sleep`。 |

从协作仓根运行。启动脚本按宿主 `PATH` 查找 `python3`，本工具链要求宿主解释器为 3.8 或更高（见 [环境规范](../../../ENV-SPEC.md) §4）。容器内核对一律走 `bash -lc`：镜像经 `BASH_ENV` 才把 `/opt/triton` 放进 `PYTHONPATH`。

```bash
cnmon | head -40                 # 按实测挑空闲卡（0% util、0 MiB 显存、无计算进程）
MLU_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh dev/images/cambricon-mlu-runtime/v2/env/v0 --strict
MLU_MODELS_DIR=<同上> docker compose \
  -f dev/images/cambricon-mlu-runtime/v2/env/v0/docker-compose.yml down
```

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 三个 wheel 的 SHA-256 均为 `OK`，退出码为 0 | 三个输入均通过 |
| `./build.sh` 的父镜像核对 | 输入校验 | 父镜像 image ID 与登记值逐字一致；不一致或镜像缺失时在开建前退出 | 构建机上的父镜像 image ID 与登记值逐字一致 |
| [配方内的构建期自检](Dockerfile.repro) | 验证 | 三个发行包的实装版本等于登记值，三个顶层模块均自镜像内 `site-packages` 加载；任一不满足即构建失败 | 通过，见[构建日志](evidence/build-log.txt) |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 版本匹配、镜像内记录的 wheel SHA-256 与基线一致、模块可导入并从镜像内 `site-packages` 加载、包归属和安装记录匹配、搜索路径上无同名模块、父镜像查不到三个包 | `PASS`，见[固化形态冒烟结果](evidence/summary.json) |
| [运行环境严格启动](demo/docker-compose.yml) | 运行环境核对 | 装前与装后两次 `[PASS] image` 指向同一 image ID，环境层包核对容器内已装版本与登记一致，退出码为 0 | `PASS`，见[严格启动记录](evidence/env-strict-start.txt) |
| `python3 dev/lib/baseline.py check --image dev/images/cambricon-mlu-runtime/v2`（仓根） | 版本核对 | 退出码为 0，镜像 ID、wheel 版本及 SHA-256 核对通过 | `PASS`，见[镜像基线核对](evidence/baseline-check.txt) |
| [寒武纪验收入口](../../../device-context/MLU590/probes/run_acceptance_cambricon.sh) | 真卡验收 | 沿用该入口各段的原有判据，以固化物口径（`R=baked`）执行 | 见[真卡验收汇总](evidence/acceptance-summary.txt) |

本镜像其余的已知限制与解除条件登记在寒武纪训练腿的发版说明。
