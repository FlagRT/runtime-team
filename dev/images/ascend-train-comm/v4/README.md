# ascend-train-comm v4

## 用途与现状

这是昇腾 910C 训练腿的基座派生镜像，继承昇腾训练与 FlagCX 通信栈，为训练环境提供设备执行上下文、显存池管理器和框架接入。
三个组件从[锁定的发行 wheel](assets/wheels.lock)装入父镜像 Python。固化形态冒烟通过，`repro_status` 为 🟡（配方和构建输入齐备，完整重建等价性待验证）。

- 镜像 tag 为 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-v4-arm64`。
- 完整 image ID 为 `sha256:346a83a07edd163f49b3c7d910e9645c4b7e73b41de75bac6e15a678f8353f39`，构建时间为 `2026-12-18T08:05:33.594168083Z`（UTC）。
- registry digest 待镜像推送至镜像仓库并核对后登记。采集时点见[重建与登记步骤](REBUILD.md)。
- 镜像固化的 FlagCX 沿用父镜像的[已知限制](../v3/README.md#用途与现状)。训练运行环境按[现行运行环境声明](../v3/env/v2/docker-compose.yml)装配 FlagCX 修复挂载和 `cann-shmem`。

## 复现

| 前置条件 | 获取方式 |
|---|---|
| Linux arm64、可用 Docker | 使用具备 Docker 权限的昇腾构建节点。构建 wheel 层无需 NPU。 |
| 父镜像、目标解释器 | 父镜像见[既有镜像基线](../v3/image.baseline.yaml)，默认解释器为 `/usr/local/python3.11.15/bin/python3`。获取与核对见[重建步骤](REBUILD.md)。 |
| 构建输入 | 三个发行 wheel 位于 `assets/wheels/`。缺件时构建入口按[直链与校验值](assets/wheels.lock)补齐。 |
| 真卡验收 | 通信和训练自测使用两个空闲 910C die；驱动、Qwen2.5-1.5B 模型和 WikiText-2 数据见[父镜像前置条件](../v3/README.md#前置条件)。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的镜像 tag。离线包见[归档清单](ARCHIVE.md)。

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 三个 wheel 的 SHA-256 均为 `OK`，退出码为 0 | 三个均通过 |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 版本匹配、模块可导入并从镜像内 `site-packages` 加载、包归属和安装记录匹配、父镜像查不到三个包 | `PASS`，见[固化形态冒烟结果](evidence/summary.json) |
| `python3 dev/lib/baseline.py check --image dev/images/ascend-train-comm/v4`（仓根） | 版本核对 | 退出码为 0，镜像 ID 与 wheel 版本及 SHA-256 核对通过 | 已导出，离线核对退出码为 0 |
| [父镜像通信与训练测试](../v3/README.md#验证) | 真卡验收 | 以新镜像的运行环境验证训练及通信既定判据，记录固化形态和 FlagCX 环境层覆盖形态。 | 待派生镜像运行环境就绪 |
