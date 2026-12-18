# 重建 ascend-train-comm v4

## 父镜像与构建输入

- 父镜像 tag 为 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-arm64`，image ID 为 `sha256:e13a15d0d02b86e9cd7b1656df3c6b52838c258f270b6b894a91c2b074da5f15`。父镜像以本机 image ID 为锚，现行锁定声明未登记 registry digest；构建机本地 `RepoDigests=[]`。上游 L1 的 digest 单独记录在父基线的 `base_image.digest`。
- 版本依据为[现行锁定声明](../../../stack.lock.910c.v4.yaml)的 `lock.train` 及[父镜像基线](../v3/image.baseline.yaml)。从[父镜像离线包](../v3/ARCHIVE.md)加载已锚定的镜像，并核对 tag 与本机 ID。
- 目标 Python 为 `/usr/local/python3.11.15/bin/python3`。路径见[父镜像配方](../v3/Dockerfile.repro)的 `ARG PYTHON_BIN`，现行锁定声明的 `per_leg.train.python` 记录同一路径。
- 固化内容为设备执行上下文 0.4.0、显存池管理器 0.3.0、框架接入 0.4.0 和 cann-shmem 1.6.0。三个组件的 wheel 为纯 Python（`py3-none-any`），cann-shmem 为适用于 CPython 3.11、Linux arm64 的二进制 wheel（`cp311-cp311-linux_aarch64`）。[输入锁定清单](assets/wheels.lock)每行分别登记 SHA-256、文件名与原始下载链接。
- wheel 文件保存在 `assets/wheels/`，按镜像目录 Git 忽略规则独立取用。重建和基线复核均须保留该路径的已校验文件；离线时可从同版本离线存档补齐。

## 准备与构建

在本版本目录执行：

```bash
./build.sh --prepare-only     # 校验并按需下载构建输入
./build.sh                    # 在允许构建的窗口执行，生成下文的镜像 tag
```

可指定 `./build.sh [--prepare-only] <构建上下文目录>`。脚本会将配方和四个锁定 wheel 复制到指定目录，并保留本版本目录的 wheel 供基线工具读取。使用专用的构建上下文目录。

`PARENT_IMAGE` 可指定指向同一锚定 ID 的本地镜像名，`PYTHON_BIN` 可指定镜像中的 Python 绝对路径。发布构建用配方默认值，使构建参数与基线导出器静态读取的默认值一致。构建脚本在执行前核对父镜像 ID，执行时使用本地父镜像和 `--network=none`。

## 构建后验证和基线导出

在仓根导出镜像基线并执行离线核对：

```bash
python3 dev/lib/baseline.py export --image dev/images/ascend-train-comm/v4
python3 dev/lib/baseline.py check --image dev/images/ascend-train-comm/v4
```

检查四个 `baked_packages` 条目的实装版本、`wheel.filename`、`wheel.sha256` 和 `wheel.source`。镜像基线以工具导出结果为准。

以导出的镜像基线为锚，从仓根执行固化形态冒烟：

```bash
python3 dev/images/ascend-train-comm/v4/smoke.py
```

脚本使用短生命周期、无网络、无 NPU 设备映射、无挂载的容器。验收要求三个组件均通过版本、导入、镜像内加载位置、包归属和安装记录核对，cann-shmem 通过 pip 版本和镜像内安装位置核对，父镜像中四个包均查不到。需要保留探针容器时使用 `--keep-containers`，容器执行完成后保留为已退出状态。脚本输出 `"overall": "PASS"` 时退出码为 0，并把结果写入[固化形态冒烟结果](evidence/summary.json)。

完整重建等价性验证需在同一解释器下采集、排序并比对父镜像与目标镜像的 `pip freeze`，检查差异限于上述四个包，保留完整快照用于重建比对。真卡验收时用派生镜像的环境配置验证，避免三个源码挂载覆盖镜像内 wheel。训练运行环境通过源码挂载装配 FlagCX 修复，cann-shmem 由镜像提供。单独记录纯镜像的通信能力。用于发布验收的环境配置就绪后，按规范登记相关运行环境基线，并用 `up.sh --strict` 核对。

## 产物登记时点

| 字段 | 当前值 | 何时填写 |
|---|---|---|
| 镜像 tag | `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64` | 依据构建配方和 Docker 本机登记。 |
| 构建时间（UTC） | `2026-12-18T11:02:23.893782077Z` | 读取 `docker image inspect` 的 `.Created`。 |
| 完整 image ID | `sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc` | 核对 Docker 本机 ID 与[镜像基线](image.baseline.yaml)。 |
| 固化形态冒烟 | `PASS`，三个组件均通过版本、导入、镜像内加载位置、包归属和安装记录核对，cann-shmem 通过 pip 版本和镜像内安装位置核对，父镜像中四个包均查不到 | 见[固化形态冒烟结果](evidence/summary.json)。 |
| 目标 registry digest | `待发布到镜像仓库后登记` | 镜像推送 registry 后按 `RepoDigests` 或 registry manifest 查询并核对；纯离线发布时登记无 registry digest。 |
| 归档大小、SHA-256 | `待离线包生成并回读后登记` | 平台一致的独立 Docker 存储回读、镜像 ID 核对通过后，用 `stat -c %s` 和 `sha256sum` 登记压缩包。 |

归档方式与文件名见[离线归档清单](ARCHIVE.md)。
