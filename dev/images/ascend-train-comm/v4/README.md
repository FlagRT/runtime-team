# ascend-train-comm v4

## 用途与现状

这是昇腾 910C 训练腿的基座派生镜像，继承昇腾训练与 FlagCX 通信栈，为训练环境提供设备执行上下文 0.4.0、显存池管理器 0.3.0、框架接入 0.4.0 和 cann-shmem 1.6.0。
四个包从[锁定的发行 wheel](assets/wheels.lock)装入父镜像 Python。固化形态冒烟通过，`repro_status` 为 🟡（配方和构建输入齐备，完整重建等价性待验证）。

- 镜像 tag 为 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`。
- 完整 image ID 为 `sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc`，构建时间为 `2026-12-18T11:02:23.893782077Z`（UTC）。
- 镜像 ID 以[镜像基线](image.baseline.yaml)为准。归档和回读状态见[离线归档说明](ARCHIVE.md)。
- 现行运行环境为 [env/v0](env/v0/docker-compose.yml)，只挂载基线锁定的 FlagCX 修复工作副本，环境层包为空。镜像内未覆盖的 FlagCX 沿用[父镜像限制](../v3/README.md#用途与现状)。

## 复现

| 前置条件 | 获取方式 |
|---|---|
| Linux arm64、可用 Docker | 使用具备 Docker 权限的昇腾构建节点。构建 wheel 层无需 NPU。 |
| 父镜像、目标解释器 | 父镜像见[既有镜像基线](../v3/image.baseline.yaml)，默认解释器为 `/usr/local/python3.11.15/bin/python3`。获取与核对见[重建步骤](REBUILD.md)。 |
| 构建输入 | 四个锁定 wheel 位于 `assets/wheels/`。缺件时构建入口按[直链与校验值](assets/wheels.lock)补齐。 |
| 真卡样例 | 按[运行环境说明](env/README.md)选择两张空闲 910C die 并逐张通过开设备探针。池用例使用其中一张 die。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的镜像 tag。离线包见[归档清单](ARCHIVE.md)。

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 四个 wheel 的 SHA-256 均为 `OK`，退出码为 0 | 四个均通过 |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 三个组件均通过版本、导入、镜像内加载位置、包归属和安装记录核对，cann-shmem 通过 pip 版本和镜像内安装位置核对，父镜像中四个包均查不到 | `PASS`，见[固化形态冒烟结果](evidence/summary.json) |
| `python3 dev/lib/baseline.py check --image dev/images/ascend-train-comm/v4`（仓根） | 版本核对 | 退出码为 0，镜像 ID 与 wheel 版本及 SHA-256 核对通过 | 已导出，离线核对退出码为 0 |
| [显存池生命周期](../../../memory/cases/pool-ascend910c/REPORT.md) | 单 die 功能 | 11/11 通过，失败、错误、跳过均为 0 | `PASS` |
| [显存池冒烟](../../../memory/cases/fm-smoke-ascend/REPORT.md) | 单 die 功能 | 3/3 通过，失败、错误、跳过均为 0 | `PASS` |

## 验收覆盖与限制

- **功能已验**：显存池管理器在昇腾 910C 单 die 上的池生命周期（11/11）和池冒烟（3/3）。第二张 die 用于开设备探针。
- **装配已核对**：设备执行上下文、显存池管理器、框架接入和 cann-shmem 四个固化包的镜像内加载位置与版本。cann-shmem 安装文件与 wheel 的 RECORD 一致（103 个文件），Python 入口可导入、原生库文件可定位。原生库的实际加载和功能调用均无验收证据。
- **未验**：设备执行上下文与框架接入的功能用例、cann-shmem 原生功能、FlagCX 集合通信、跨卡功能及推理腿。
- **运行环境限制**：FlagCX 以 root 在宿主工作副本上做可编辑装配，存在属主与 Git 元数据变更。使用既有可读工作副本。容器内诊断限制见[运行环境说明](env/README.md)。
- **构建核对限制**：构建机缺默认网桥，镜像内附加探针跳过。固化包版本锚和校验值已核对。

各项当前状态、规避方式和解除条件见[训练腿发版说明的已知限制](../../../../docs/基座发版说明-20261218-昇腾训练.md#已知限制)。
