# 重建 cambricon-mlu-runtime v2

## 父镜像与构建输入

- 父镜像 tag 为 `harbor.baai.ac.cn/flagos-runtime/flagos-runtime-cambricon-neuware4.7.2:2.3.0`，image ID 为 `sha256:585e101ee766ebccdc1b3567214a943bda2efb13309cfc06f1b67df78d9cc34a`。父镜像 registry digest 为 `sha256:2686149baef38a87cf2db0eb5072e26c419ad3cb8a74e891f62cfd68881c3f43`，即该 tag 在 Harbor 上的清单摘要；本机副本的 `RepoDigests` 与之逐字一致。Harbor 该项目匿名可读，可用 `docker pull harbor.baai.ac.cn/flagos-runtime/flagos-runtime-cambricon-neuware4.7.2@sha256:2686149baef38a87cf2db0eb5072e26c419ad3cb8a74e891f62cfd68881c3f43` 获取，再确保上述 tag 指向该镜像。构建入口以 image ID 核对为准。
- 目标 Python 为 `/flagos/bin/python3`，版本 3.12.13，`site-packages` 位于 `/flagos/lib/python3.12/site-packages`。该解释器不在 `/usr/bin`，配方与冒烟均按绝对路径给出。
- 父镜像自带的 NEUWARE 栈实读为：`torch 2.11.0+cpu`、`torch_mlu 1.33.1+torch2.11.0`、`torch_mlu_ops 1.12.1+torch2.11.0`、`triton 3.4.0+mlu2.1.1`、`flagcx 0.14.1+neuware4.7.2`、`flag_gems 5.4.0`、`numpy 1.26.4`、`torchvision 0.26.0+cpu`、`torchaudio 2.11.0+cpu`；系统包 `cncl 1.30.8-1.ubuntu24.04` 与 `cnclep 1.4.0-1.ubuntu24.04`。基座不带 `transformers`、`tokenizers`、`safetensors`、`accelerate`、`vllm`。
- 三个 wheel 为纯 Python，格式为 `py3-none-any`，运行期均无强制依赖；整套输入要求 Python ≥3.10。[输入锁定清单](assets/wheels.lock)每行分别登记 SHA-256、文件名与原始下载链接，三个 wheel 的三个值与各自发布页登记的校验值一致，与 `thead-ppu-runtime/v3` 所用为同一批文件。
- wheel 文件保存在 `assets/wheels/`，按本目录的 Git 忽略规则不入库。重建和基线复核均须保留该路径的已校验文件；离线时可从同版本离线存档补齐。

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
PYTHON_BIN=/flagos/bin/python3 python3 dev/lib/baseline.py export --image dev/images/cambricon-mlu-runtime/v2 \
  --demo dev/images/cambricon-mlu-runtime/v2/demo --env-current dev/images/cambricon-mlu-runtime/v2/env/v0
python3 dev/lib/baseline.py check --image dev/images/cambricon-mlu-runtime/v2
```

检查三个 `baked_packages` 条目的实装版本、`wheel.filename`、`wheel.sha256` 和 `wheel.source`。`baked_repos` 为空：本配方不固化任何源码树。镜像基线以工具导出结果为准。

固化形态冒烟以导出的镜像基线为锚，使用短生命周期、无网络、无 MLU 设备映射、无挂载的容器。要求三个包版本匹配、可以导入、加载路径属于镜像内 `site-packages` 且匹配发行包的安装记录，父镜像对照查不到三个包。三个包的发行包名分别为 `flagos-device-context`、`flagmemory` 和 `flagrt-framework-adapter`，顶层模块名分别为 `runtime`、`flagmemory` 和 `flagrt_adapter`。

```bash
python3 dev/images/cambricon-mlu-runtime/v2/smoke.py
```

脚本在仓根执行，先在父镜像、再在本镜像各起一个容器核对，版本锚取自[镜像基线](image.baseline.yaml)：三个包的版本与 wheel SHA-256；本镜像的 image ID 与基线逐字一致、父镜像 image ID 与配方锚定值一致、父镜像 `RepoDigests` 含基线登记的 registry digest、本镜像层序以父镜像层序开头，四项都成立才起容器。两侧均记录实际解释器、搜索路径与安全路径标志：`sys.flags.safe_path` 为真，搜索路径上站点目录之外没有同名模块（`shadow_paths` 为空），容器内 MLU 设备节点不可打开。脚本输出 `"overall": "PASS"` 时退出码为 0，并把结果写入[固化形态冒烟结果](evidence/summary.json)、运行日志 [smoke-log.txt](evidence/smoke-log.txt) 与加载证据 [imports.json](evidence/imports.json)。

冒烟容器设 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 与 `PYTHONSAFEPATH=1`，这是无设备冒烟的专设条件；真卡样例沿用其运行环境与实际后端，不沿用这两个设置。

真卡验收用本目录的运行环境配置执行，**以固化物口径**跑寒武纪验收入口，不得以源码挂载或环境层包覆盖镜像内的三个 wheel：

```bash
cnmon | head -40                                   # 按实测挑空闲卡
WORKSPACE_ROOT=$PWD MLU_MODELS_DIR=<宿主模型目录> \
  bash dev/lib/up.sh dev/images/cambricon-mlu-runtime/v2/demo --strict
R=baked C=flagrt-mlu-v2-demo-mlu2 DEV=<空闲卡> DEV2=<空闲卡,空闲卡> \
  MODEL=/root/models/<模型目录>/snapshots/<hash> \
  bash dev/device-context/MLU590/probes/run_acceptance_cambricon.sh
```

`R=baked` 使验收入口在容器内实读目标解释器的 `purelib`，把组件包解析到镜像内 `site-packages/runtime`，并对每个 `docker exec` 追加 `PYTHONSAFEPATH=1` 与空 `PYTHONPATH`，使仓内副本不进搜索路径；两个无设备段改经 `MLU590/probes/baked_acceptance.py` 跑同一份 `backend_offline_check.py --installed`，先断言三个包都来自镜像内 `site-packages` 且无同名遮蔽路径，再跑契约检查。判据代码（`probes/*.py`、`scripts/*.py`）仍来自协作仓：固化的是被测组件，不是判据。

## 产物登记时点

| 字段 | 当前值 | 何时填写 |
|---|---|---|
| 镜像 tag | `flagrt/cambricon-mlu-runtime:2.3.0-neuware4.7.2-py312-torch2.11-torchmlu1.33.1-triton3.4.0mlu2.1.1-components-v2-x86_64` | 依据构建配方和 Docker 本机登记。 |
| 构建时间（UTC） | `2026-12-27T05:43:00Z` | 读取 `docker image inspect` 的 `.Created`。 |
| 完整 image ID | `sha256:c96c30abca147e8917f79b3f2075a5fa44ec4ec52c4585f40a60186128151c74` | 核对 Docker 本机 ID 与镜像基线 `image.baseline.yaml`。 |
| 固化形态冒烟 | `PASS`，三个包均通过版本、导入、加载位置和安装记录核对，父镜像查不到三个包 | 见[固化形态冒烟结果](evidence/summary.json)。 |
| 首发运行环境 | `env/v0` 已建成，装配文件与环境基线就绪 | `up.sh --strict` 通过后登记。镜像验收期用 `demo/`，其严格启动记录见 [env-strict-start.txt](evidence/env-strict-start.txt)。 |
| 目标 registry digest | 待发布到镜像仓库后登记 | 镜像推送 registry 后按 `RepoDigests` 或 registry manifest 查询并核对；纯离线发布时登记无 registry digest。 |
| 归档大小、SHA-256 | `3 901 195 685` 字节（约 3.63 GiB），SHA-256 `bd80143b6885f9b803e9d6df4d45620b2c7580733b49b062f75b1d42469a8a00` | 见[离线归档说明](ARCHIVE.md)。 |
