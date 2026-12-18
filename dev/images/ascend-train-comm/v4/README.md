# ascend-train-comm v4

## 用途与现状

这是昇腾 910C 训练腿的基座派生镜像，继承昇腾训练与 FlagCX 通信栈，为训练环境提供设备执行上下文 0.4.0、显存池管理器 0.3.0、框架接入 0.4.0 和 cann-shmem 1.6.0。
四个包从[锁定的发行 wheel](assets/wheels.lock)装入父镜像 Python。固化形态冒烟通过，`repro_status` 为 🟡（配方和构建输入齐备，完整重建等价性待验证）。

- 镜像 tag 为 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`。
- 完整 image ID 为 `sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc`，构建时间为 `2026-12-18T11:02:23.893782077Z`（UTC）。
- registry digest 待镜像推送至镜像仓库并核对后登记。采集时点见[重建与登记步骤](REBUILD.md)。
- 镜像固化的 FlagCX 沿用父镜像的[已知限制](../v3/README.md#用途与现状)。FlagCX 修复在训练运行环境层通过源码挂载，挂载方式见[父镜像运行环境声明](../v3/env/v2/docker-compose.yml)；此派生镜像的运行环境待登记。

## 复现

| 前置条件 | 获取方式 |
|---|---|
| Linux arm64、可用 Docker | 使用具备 Docker 权限的昇腾构建节点。构建 wheel 层无需 NPU。 |
| 父镜像、目标解释器 | 父镜像见[既有镜像基线](../v3/image.baseline.yaml)，默认解释器为 `/usr/local/python3.11.15/bin/python3`。获取与核对见[重建步骤](REBUILD.md)。 |
| 构建输入 | 四个锁定 wheel 位于 `assets/wheels/`。缺件时构建入口按[直链与校验值](assets/wheels.lock)补齐。 |
| 真卡验收 | 通信和训练自测使用两个空闲 910C die；驱动、Qwen2.5-1.5B 模型和 WikiText-2 数据见[父镜像前置条件](../v3/README.md#前置条件)。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的镜像 tag。离线包见[归档清单](ARCHIVE.md)。

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 四个 wheel 的 SHA-256 均为 `OK`，退出码为 0 | 四个均通过 |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 三个组件均通过版本、导入、镜像内加载位置、包归属和安装记录核对，cann-shmem 通过 pip 版本和镜像内安装位置核对，父镜像中四个包均查不到 | `PASS`，见[固化形态冒烟结果](evidence/summary.json) |
| `python3 dev/lib/baseline.py check --image dev/images/ascend-train-comm/v4`（仓根） | 版本核对 | 退出码为 0，镜像 ID 与 wheel 版本及 SHA-256 核对通过 | 已导出，离线核对退出码为 0 |
| [父镜像通信与训练测试](../v3/README.md#验证) | 真卡验收 | 以新镜像的运行环境验证训练及通信既定判据，记录固化形态和 FlagCX 环境层覆盖形态。 | 待派生镜像运行环境就绪 |
