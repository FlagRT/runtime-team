# ascend-infer-vllm v2

## 用途与现状

这是昇腾 910C 推理腿的本组派生基座镜像，继承华为昇腾官方 vLLM 推理栈，为推理环境提供设备执行上下文、显存池管理器和框架接入。
三个组件从[锁定的发行 wheel](assets/wheels.lock)装入父镜像 Python。当前为构建准备，`repro_status` 为 🟡（配方就绪，待实机重建和验证）。

- 目标 tag 为 `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`。
- 目标 image ID 为 `待构建后登记`，registry digest 为 `待发布到镜像仓库后登记`。采集时点见[重建与登记步骤](REBUILD.md)。
v=>isInfer(v)
 ? `- 运行环境须提供宿主昇腾驱动与选定 die；服务入口见 [昇腾推理服务脚本](../../../device-context/prototype/scripts/serve_standard.sh)，由其执行 \`unset VLLM_PLUGINS\`。`
 : `- 镜像固化的 FlagCX 沿用父镜像的[已知限制](../v3/README.md#用途与现状)。训练运行环境的 FlagCX 修复挂载与 \`cann-shmem\` 层包见[现行运行环境声明](../v3/env/v2/docker-compose.yml)，由运行环境装配。`


### 入档门槛与资产来源

本目录交付形态为本组构建的派生镜像。[父镜像登记](../v1/image.baseline.yaml)记录华为昇腾官方发行物，含 registry digest 及各资产来源。

| [镜像目录规范第 4.5 节](../../README.md#45-入档门槛) | 当前判断 |
|---|---|
| 1. 镜像基线记录版本事实与来源 | 待构建并由 `baseline.py export --image` 导出，当前未满足。 |
| 2. `repro_status` 至少为 🟡 | 配方与已核对的构建输入就绪，满足 🟡 准备口径。升 🟢 需要实机重建与功能等价验证。 |
| 3. 上游发布镜像的无配方例外 | 适用于华为昇腾官方父镜像，其登记提供可拉取的 digest 与上游来源。本组派生镜像有配方，按自建镜像入档。 |

| 来源类别 | 派生镜像基线中的归属 |
|---|---|
| 厂商官方基座 | 继承父基线的 `vllm`、`vllm_ascend`、`torch_npu`、`triton_ascend`、`triton`、`transformers`，保留 `baked_repos.from: base_image`。前两项保留镜像内源码与 commit 事实；后四项沿用父登记的版本和可得性。厂商自带 CANN、ATB、Python、torch 的证据随父镜像登记与 digest 查证。 |
| 本组构建装入 | 三个发行 wheel 由本目录配方装入，导出到 `baked_packages`，以实装版本与构建上下文 wheel 的 SHA-256 为锚。下载直链见 [wheel 锁定清单](assets/wheels.lock)，`wheel.source` 由工具记录为仓内构建上下文路径。 |
| 验证时引用 | 验证脚本、模型与临时挂载的代码进验证或运行环境声明；仅运行时使用的资产不进入镜像基线。固化验收须取消对三个组件的挂载覆盖。 |
| 宿主机环境 | 宿主驱动、设备节点和运行时挂载按运行环境声明管理，资产来源为宿主，随验证环境核对。 |

父基线通过镜像 ref 匹配，导出器保留父登记的六项 `baked_repos` 来源。父登记的 `base_image` 为空，父镜像 registry digest 继续以该登记为据。

## 复现

| 前置条件 | 获取方式 |
|---|---|
| Linux arm64、可用 Docker | 使用具备 Docker 权限的昇腾构建节点。构建 wheel 层无需 NPU。 |
| 父镜像、目标解释器 | 父镜像见[既有镜像基线](../v1/image.baseline.yaml)，默认解释器为 `/usr/local/python3.11.15/bin/python3`。获取与核对见[重建步骤](REBUILD.md)。 |
| 构建输入 | 三个发行 wheel 位于 `assets/wheels/`。缺件时构建入口按[直链与校验值](assets/wheels.lock)补齐。 |
| 真卡验收 | 单个空闲 910C die、宿主昇腾驱动、模型目录；选卡和服务配置按[父镜像运行环境说明](../v1/README.md#复现envv2-起容器--serve_standard-起服务)。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的目标 tag。离线包见[归档清单](ARCHIVE.md)。

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 三个 wheel 的 SHA-256 均为 `OK`，退出码为 0 | 三个均通过 |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 三个发行包的实装版本匹配、模块可以导入，输出 `overall: PASS` | 待构建 |
| `python3 dev/lib/baseline.py check --image dev/images/ascend-infer-vllm/v2`（仓根） | 版本核对 | 退出码为 0，镜像 ID 与 wheel 版本及 SHA-256 核对通过 | 待基线导出 |
| [推理服务启动标准](../../../device-context/prototype/scripts/serve_standard.sh) | 真卡验收 | 使用派生镜像验证服役就绪及冒烟，退出码为 0，输出 `SERVE_STANDARD_PASS`。 | 待派生镜像运行环境就绪 |
