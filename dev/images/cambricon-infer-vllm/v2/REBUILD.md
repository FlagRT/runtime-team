# 重建 cambricon-infer-vllm v2

## 父镜像与构建输入

- 父镜像 tag 为 `harbor.baai.ac.cn/flagos-app/vllm0.24.0-cambricon-neuware4.7.2:2.3.0-0.3.0`，image ID 为 `sha256:b9e29a59ee629068740a6344d21e448079fd4c6788a6317aeb857e9ca21a471f`。父镜像 registry digest 为 `sha256:6fcf225e966107e6616aefcace6a3e2240ded49b6b619c6203f194fe6507805a`，即该 tag 在 Harbor 上的清单摘要；本机副本的 `RepoDigests` 与之逐字一致。Harbor 该项目匿名可读，可用 `docker pull harbor.baai.ac.cn/flagos-app/vllm0.24.0-cambricon-neuware4.7.2@sha256:6fcf225e966107e6616aefcace6a3e2240ded49b6b619c6203f194fe6507805a` 获取，再确保上述 tag 指向该镜像。构建入口以 image ID 核对为准。父镜像落盘体积为 8 480 522 738 字节（约 8.48 GB）。
- 目标 Python 为 `/flagos/bin/python3`，版本 3.12.13，`site-packages` 位于 `/flagos/lib/python3.12/site-packages`。该解释器不在 `/usr/bin`，配方与冒烟均按绝对路径给出。
- 父镜像自带的推理应用栈与 NEUWARE 栈实读为：`vllm 0.24.0+flagos`、`vllm-plugin-fl 0.3.0`（镜像 Label `flagos.plugin`，经镜像环境变量 `VLLM_PLUGINS=fl` 启用）、`torch 2.11.0+cpu`、`torch_mlu 1.33.1+torch2.11.0`、`torch_mlu_ops 1.12.1+torch2.11.0`、`flagcx 0.14.0+neuware4.7.2`、`flag_gems 5.4.0`、`numpy 1.26.4`、`torchvision 0.26.0+cpu`、`torchaudio 2.11.0+cpu`、`transformers 5.20.2`、`tokenizers 0.23.3`、`safetensors 0.8.0`；基座不带 `accelerate`。`triton 3.4.0+mlu2.1.1` 不是 pip 安装的 dist，而在 `/opt/triton` 下自带 `dist-info`，经镜像 `BASH_ENV` 只在 shell 启动时进 `PYTHONPATH`（所以容器内核对一律走 `bash -lc`）。
- 三个 wheel 为纯 Python，格式为 `py3-none-any`，运行期均无强制依赖；整套输入要求 Python ≥3.10。[输入锁定清单](assets/wheels.lock)每行分别登记 SHA-256、文件名与原始下载链接，三个 wheel 的三个值与各自发布页登记的校验值一致，与 `cambricon-mlu-runtime/v2`、`thead-ppu-runtime/v3` 所用为同一批文件。
- wheel 文件保存在 `assets/wheels/`，按本目录的 Git 忽略规则不入库。重建和基线复核均须保留该路径的已校验文件；离线时可从同版本离线存档补齐。
- 本配方不固化 `vllm-plugin-FL`：父镜像自带该插件且在寒武纪线上为必需组件，本组不改它。判断依据见 [README](README.md#为什么不固化-vllm-插件)。

## 准备与构建

在本版本目录执行：

```bash
./build.sh --prepare-only     # 校验并按需下载构建输入
./build.sh                    # 在允许构建的窗口执行，生成下文的镜像 tag
```

可指定 `./build.sh [--prepare-only] <构建上下文目录>`。脚本会将配方和三个锁定 wheel 复制到指定目录，并保留本版本目录的 wheel 供基线工具读取。使用专用的构建上下文目录。

构建输入已在 `assets/` 下时，脚本只校验、不联网。构建机无外网时，先在可联网的机器上按[锁定清单](assets/wheels.lock)取回三个 wheel 放入 `assets/wheels/`。

`PARENT_IMAGE` 可指定指向同一锚定 ID 的本地镜像名，`PYTHON_BIN` 可指定镜像中的 Python 绝对路径。发布构建用配方默认值，使构建参数与基线导出器静态读取的默认值一致。构建脚本在执行前核对父镜像 image ID，执行时使用本地父镜像和 `--network=none`。

## 构建后验证和基线导出

在仓根导出镜像基线并执行离线核对。基线工具读镜像内 pip 元数据的入口是 `PYTHON_BIN`（目标解释器绝对路径），本镜像须显式给出：

```bash
PYTHON_BIN=/flagos/bin/python3 python3 dev/lib/baseline.py export --image dev/images/cambricon-infer-vllm/v2 \
  --demo dev/images/cambricon-infer-vllm/v2/demo --env-current dev/images/cambricon-infer-vllm/v2/env/v0
python3 dev/lib/baseline.py check --image dev/images/cambricon-infer-vllm/v2
```

检查三个 `baked_packages` 条目的实装版本、`wheel.filename`、`wheel.sha256` 和 `wheel.source`。`baked_repos` 为空：本配方不固化任何源码树，父镜像内也没有 editable 安装（`vllm-plugin-fl` 在父镜像内为非 editable 安装）。镜像基线以工具导出结果为准。

两套运行环境的基线同样由工具生成（`mounted_repos` 为空、`env_packages` 为空）：

```bash
MLU_MODELS_DIR=<宿主模型目录> WORKSPACE_ROOT=$PWD python3 dev/lib/baseline.py export \
  dev/images/cambricon-infer-vllm/v2/env/v0
MLU_MODELS_DIR=<宿主模型目录> WORKSPACE_ROOT=$PWD python3 dev/lib/baseline.py export \
  dev/images/cambricon-infer-vllm/v2/demo
```

固化形态冒烟以导出的镜像基线为锚，使用短生命周期、无网络、无 MLU 设备映射、无挂载的容器。要求三个包版本匹配、可以导入、加载路径属于镜像内 `site-packages` 且匹配发行包的安装记录，父镜像对照查不到三个包，并且父子两侧实读的推理应用栈版本（`vllm`、`vllm-plugin-fl`、`torch`、`torch_mlu`、`transformers`、`flag_gems`）逐字相同——这一条是推理腿相对训练腿多出的判据：本层只加新包，不得移动基座的 vLLM 栈。三个包的发行包名分别为 `flagos-device-context`、`flagmemory` 和 `flagrt-framework-adapter`，顶层模块名分别为 `runtime`、`flagmemory` 和 `flagrt_adapter`。

```bash
python3 dev/images/cambricon-infer-vllm/v2/smoke.py
```

脚本在仓根执行，由 `cambricon-mlu-runtime/v2/smoke.py` 派生（差异仅为父镜像锚定 ID、文档路径与上面那条应用栈判据）。先在父镜像、再在本镜像各起一个容器核对，版本锚取自[镜像基线](image.baseline.yaml)：三个包的版本与 wheel SHA-256；本镜像的 image ID 与基线逐字一致、父镜像 image ID 与配方锚定值一致、父镜像 `RepoDigests` 含基线登记的 registry digest、本镜像层序以父镜像层序开头，四项都成立才起容器。两侧均记录实际解释器、搜索路径与安全路径标志：`sys.flags.safe_path` 为真，搜索路径上站点目录之外没有同名模块（`shadow_paths` 为空），容器内 MLU 设备节点不可打开。脚本输出 `"overall": "PASS"` 时退出码为 0，并把结果写入[固化形态冒烟结果](evidence/summary.json)、运行日志 [smoke-log.txt](evidence/smoke-log.txt) 与加载证据 [imports.json](evidence/imports.json)。

冒烟容器设 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 与 `PYTHONSAFEPATH=1`，这是无设备冒烟的专设条件；真卡样例沿用其运行环境与实际后端，不沿用这两个设置。

真卡验收用本目录的运行环境配置执行，**以固化物口径**跑寒武纪验收入口的服务化两段，不得以源码挂载或环境层包覆盖镜像内的三个 wheel：

```bash
cnmon | head -40                                   # 按实测挑空闲卡
MLU_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh dev/images/cambricon-infer-vllm/v2/demo --strict
R=baked C=flagrt-mlu-infer-v2-demo-mlu2 CV=flagrt-mlu-infer-v2-demo-mlu2 SV_MANAGE_CV=0 \
  DEV=<空闲卡> DEV2=<空闲卡,空闲卡> PORT=8105 \
  bash dev/device-context/MLU590/probes/run_acceptance_cambricon.sh --only sv1,sv2
```

接入方式说明（本腿与训练腿的差别）：验收入口按两个容器变量取数——`C` 是运行时容器、`CV` 是服务化容器。训练腿那轮 `C` 是训练镜像容器、`CV` 另起同档应用镜像的**临时**容器，而该应用镜像不含本组三个固化 wheel，所以 `sv2` 的消费方进程在固化物口径下找不到镜像内的组件包，只能按仓内副本口径单列一次运行。本镜像把三个 wheel 固化进了推理底座，服务容器与运行时容器合为同一个**登记形态**容器 ⇒ `C` 与 `CV` 同取 `demo` 容器，`R=baked` 在该容器内解析出 `/flagos/lib/python3.12/site-packages/runtime`，`sv1` 与 `sv2` 两段都在固化物口径下执行，不再需要仓内副本口径的单列运行。本腿因此只选 `sv1`/`sv2` 两段、不给推理腿另加口径参数：判据代码与段内判据一字未改。`SV_MANAGE_CV=0` 使入口不再 `start`/`stop` 服务容器——该容器由 `up.sh` 起、由 `docker compose down` 收，生命周期不交给验收脚本。

`R=baked` 使验收入口在容器内实读目标解释器的 `purelib`，把组件包解析到镜像内 `site-packages/runtime`。判据代码（`probes/*.py`、`scripts/*.py`）仍来自协作仓：固化的是被测组件，不是判据。

## 产物登记时点

| 字段 | 当前值 | 何时填写 |
|---|---|---|
| 镜像 tag | `flagrt/cambricon-infer-vllm:2.3.0-0.3.0-neuware4.7.2-py312-vllm0.24.0-pluginfl0.3.0-torch2.11-torchmlu1.33.1-components-v2-x86_64` | 依据构建配方和 Docker 本机登记。 |
| 构建时间（UTC） | `2026-12-27T08:07:53Z` | 读取 `docker image inspect` 的 `.Created`。 |
| 完整 image ID | `sha256:7a36b76811b2d8011a8927fad56c2849871b6db3168e99081d8930bb756b4883` | 核对 Docker 本机 ID 与镜像基线 `image.baseline.yaml`。 |
| 落盘体积 | 8 483 059 189 字节（约 8.48 GB；父镜像 8 480 522 738 字节，本层净增约 2.5 MB） | 读取 `docker image inspect` 的 `.Size`。 |
| 固化形态冒烟 | `PASS`，三个包均通过版本、导入、加载位置和安装记录核对，父镜像查不到三个包，父子两侧推理应用栈版本逐字相同 | 见[固化形态冒烟结果](evidence/summary.json)。 |
| 首发运行环境 | `env/v0` 已建成，装配文件与环境基线就绪 | `up.sh --strict` 通过后登记。镜像验收期用 `demo/`，其严格启动记录见 [env-strict-start.txt](evidence/env-strict-start.txt)。 |
| 目标 registry digest | 待发布到镜像仓库后登记 | 镜像推送 registry 后按 `RepoDigests` 或 registry manifest 查询并核对；纯离线发布时登记无 registry digest。 |
| 归档大小、SHA-256 | `4 371 560 526` 字节（约 4.07 GiB），SHA-256 `6b80adff1025169776531d0decf5a13da818551c2bb59a861e94d2f6b3a34bd0` | 见[离线归档说明](ARCHIVE.md)。 |
