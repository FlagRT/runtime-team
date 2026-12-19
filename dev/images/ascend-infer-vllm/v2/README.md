# ascend-infer-vllm v2

## 用途与现状

这是昇腾 910C 推理腿的本组派生基座镜像，继承华为昇腾官方 vLLM 推理栈，为推理环境提供设备执行上下文、显存池管理器和框架接入。
三个组件从[锁定的发行 wheel](assets/wheels.lock)装入父镜像 Python。固化形态冒烟通过，`repro_status` 为 🟡（配方和构建输入齐备，完整重建等价性待验证）。

- 镜像 tag 为 `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`。
- 完整 image ID 为 `sha256:69db39d9e82f68708edf7e0422f6eccca9648cf2457b151cf8e9a57cb9483581`，构建时间为 `2026-12-18T08:05:36.309970297Z`（UTC）。
- registry digest 待镜像推送至镜像仓库并核对后登记。采集时点见[重建与登记步骤](REBUILD.md)。
- 本镜像的[首发运行环境](env/v0/docker-compose.yml)位于 `env/v0`。镜像身份与环境指针见[镜像基线](image.baseline.yaml)。


### 入档门槛与资产来源

本目录交付形态为本组构建的派生镜像。[父镜像登记](../v1/image.baseline.yaml)记录华为昇腾官方发行物，含 registry digest 及各资产来源。

| [镜像目录规范第 4.5 节](../../README.md#45-入档门槛) | 当前判断 |
|---|---|
| 1. 镜像基线记录版本事实与来源 | 已登记[镜像基线](image.baseline.yaml)，三个固化包的实装版本与 wheel 校验值均通过离线核对。 |
| 2. `repro_status` 至少为 🟡 | 配方和已核对的构建输入齐备，固化形态冒烟通过。升 🟢 需要实机重建与功能等价验证。 |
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
| 真卡验收 | 一个经实测可打开设备节点的空闲 910C die、宿主昇腾驱动及实际模型目录。 |

从本目录执行 `./build.sh --prepare-only` 可核对输入。具备构建窗口时执行 `./build.sh`，预期得到上面的镜像 tag。离线包见[归档清单](ARCHIVE.md)。

### 启动运行环境

先在宿主用 `npu-smi` 和 Docker 核对设备占用，再用单 die 探针逐张实测能否打开设备节点。昇腾驱动对带卡容器独占，需避开其他带卡容器的占用。选定 die 和现有模型目录后，在协作仓根执行以下命令。

```bash
INFER_DIE=<已核验的空闲die> FLAGRT_MODELS_DIR=<宿主模型目录> \
  bash dev/lib/up.sh dev/images/ascend-infer-vllm/v2/env/v0 --strict
```

- 容器使用 `runc`，通过显式设备映射提供一张 die 和三个控制节点。容器缺少运行 `npu-smi` 所需的宿主工具和配套文件。设备状态在宿主用 `npu-smi` 核对。
- 唯一的宿主目录挂载为只读驱动目录和只读模型目录。三个组件由镜像内已安装的发行包提供。容器沿用镜像默认的 root 用户，缓存写入容器自己的 `/tmp/flagrt-cache`。
- 容器进入 `healthy` 后运行验收样例。样例使用 `docker cp` 传入脚本，由[昇腾推理服务脚本](../../../device-context/prototype/scripts/serve_standard.sh)的 `ascend` 分支启动推理服务并执行 `unset VLLM_PLUGINS`。服务的 `MODEL` 使用容器内 `/workspace/models` 下的模型路径。

## 验证

| 入口 | 类别 | 通过判据 | 当前状态 |
|---|---|---|---|
| `./build.sh --prepare-only` | 输入校验 | 三个 wheel 的 SHA-256 均为 `OK`，退出码为 0 | 三个均通过 |
| [无卡验证命令](REBUILD.md#构建后验证和基线导出) | 验证 | 版本匹配、模块可导入并从镜像内 `site-packages` 加载、包归属和安装记录匹配、父镜像查不到三个包 | `PASS`，见[固化形态冒烟结果](evidence/summary.json) |
| `python3 dev/lib/baseline.py check --image dev/images/ascend-infer-vllm/v2`（仓根） | 版本核对 | 退出码为 0，镜像 ID 与 wheel 版本及 SHA-256 核对通过 | 已导出，待执行镜像基线核对 |
| [推理服务启动标准](../../../device-context/prototype/scripts/serve_standard.sh) | 真卡验收 | 使用派生镜像验证服役就绪及冒烟，退出码为 0，输出 `SERVE_STANDARD_PASS`。 | 待使用首发运行环境做严格启动核对与真卡验收 |
