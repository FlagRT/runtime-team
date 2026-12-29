# 平头哥 PPU 验收样例的运行环境

本目录说明[平头哥 13 段验收入口](../probes/run_acceptance_ppu.sh)使用的运行环境及其锁定方式。

## 锁定的镜像与运行环境

| 项 | 值 |
|---|---|
| 镜像 | `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64` |
| 镜像基线 | [`dev/images/thead-ppu-runtime/v3/image.baseline.yaml`](../../../images/thead-ppu-runtime/v3/image.baseline.yaml) |
| 运行环境 | [`dev/images/thead-ppu-runtime/v3/env/v0`](../../../images/thead-ppu-runtime/v3/env/v0/docker-compose.yml)，由镜像基线的 `image.env_current` 指向 |
| 运行环境基线 | [`env/v0/env.baseline.yaml`](../../../images/thead-ppu-runtime/v3/env/v0/env.baseline.yaml)，其 `image.id` 与镜像基线同一 image ID |

设备映射、宿主网络、共享内存与只读模型目录由 `env/v0` 的 `docker-compose.yml` 声明，取值与用途见该文件的注释与[镜像说明](../../../images/thead-ppu-runtime/v3/README.md#启动运行环境)的保留项表。

## 样例自用的临时挂载

[`acceptance-overlay.yml`](acceptance-overlay.yml) 在 `env/v0` 之上只补两条样例自用挂载，运行环境声明本身不含组件仓挂载。

| 挂载 | 容器内路径 | 方式 | 用途 |
|---|---|---|---|
| `FLAGRT_ACCEPTANCE_SRC` 指定的组件仓工作副本 | `/acceptance-src` | 只读 | 提供样例的 shell 包装脚本、探针与判定器。被固化的 `runtime` 包不进解释器搜索路径 |
| `FLAGRT_ACCEPTANCE_OUT` 指定的宿主证据目录 | `/acceptance-out` | 读写 | 使入口的宿主视角 `HO` 与容器视角 `O` 指同一目录，判据的写入与读取同路径 |

## 固化包的解析位置

入口的 `R` 指向镜像内安装根 `/usr/local/lib/python3.12/site-packages/runtime`。`R` 非默认值时，入口逐条 `docker exec` 设 `PYTHONSAFEPATH=1` 并清空 `PYTHONPATH`，探针脚本的搜索路径前插受 `sys.flags.safe_path` 守卫。参与后端限定为固化物实际提供的 `ascend`、`cambricon`、`kunlun`、`ppu` 四家。

## 启动与清理

从协作仓根运行。宿主解释器下限见[环境规范](../../../ENV-SPEC.md) §4。

```bash
export PPU_CARD0=<已核验的空闲卡> PPU_CARD1=<已核验的空闲卡>
export FLAGRT_MODELS_DIR=<宿主模型目录> FLAGRT_ACCEPTANCE_SRC=$PWD FLAGRT_ACCEPTANCE_OUT=<宿主证据目录>
FLAGRT_PYTHON=/usr/bin/python3.11 bash dev/lib/up.sh dev/images/thead-ppu-runtime/v3/env/v0 --strict
WORKSPACE_ROOT=$PWD docker compose \
  -f dev/images/thead-ppu-runtime/v3/env/v0/docker-compose.yml \
  -f dev/device-context/PPU/env/acceptance-overlay.yml up -d
# 验收结束后
WORKSPACE_ROOT=$PWD docker compose \
  -f dev/images/thead-ppu-runtime/v3/env/v0/docker-compose.yml \
  -f dev/device-context/PPU/env/acceptance-overlay.yml down
```

严格启动在 `env/v0` 上核对装前与装后两次基线，叠加样例挂载后容器按同一 image ID 重建。两段不需卡的样例在无设备、无网络的短期容器内运行，不使用本环境。
