# 在三平台推理镜像中使用 device-context

昇腾 910C、昆仑芯 P800 和平头哥 PPU 的下列推理镜像已内置 `flagos-device-context`。直接使用镜像指定的 Python 执行 `import runtime`。无需单独安装、挂载组件源码或设置 `PYTHONPATH`。

本文采用 2026 年 12 月 30 日 `runtime-team` 提交 `650215c` 的推理镜像版本。三个平台共用同一组设备接口，镜像内的组件版本和解释器路径有所不同。

## 1. 在宿主机选择平台

在目标机器上使用 Bash，确保当前用户有 Docker 操作权限。**只执行对应平台的一段**，然后在同一终端完成验证。

- **已有运行中的容器**。按实际容器名修改 `container`，确认映射的设备与选卡参数一致后，直接执行第 3 步。此路径无需检出仓库或准备模型目录。
- **需要新建容器**。进入 `runtime-team` 仓库根目录，确认已安装 Docker Compose 和 Python 3.8 及以上版本。设置下方模型目录，选定平台后执行第 2、3 步。

启动前通过厂商工具确认所选设备空闲且已分配给你。卡号和 die 编号都是示例。仓库标准环境要求提供已有模型目录的绝对路径，即使本次只做设备探测也会只读挂载该目录。

```bash
export FLAGRT_MODELS_DIR=/path/to/models  # 改为本机已有目录
```

### 昇腾 910C

推理镜像 v2 内置 **device-context 0.4.0**。用 `npu-smi info` 确认 die 编号。示例选择物理卡 1 的 die 3，进程内为 `npu:0`。

```bash
image=flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64
env_dir=dev/images/ascend-infer-vllm/v2/env/v0
container=flagrt-infer-v2-env-v0-910c
python_bin=/usr/local/python3.11.15/bin/python3
export INFER_DIE=3
device_env=(-e DC_BACKEND=ascend -e ASCEND_RT_VISIBLE_DEVICES="$INFER_DIE")
```

### 昆仑芯 P800

推理镜像 v2 内置 **device-context 0.5.0**。使用带 `poolingfix-components-v2` 的镜像。原始 `tele4` 父镜像没有内置该组件。标准环境映射 8 个设备节点，用 `CUDA_VISIBLE_DEVICES` 选择已核对的卡。设备节点后缀和 `xpu-smi` 监控编号可能不同，按 PCI 地址核对。请使用下方 XPytorch 解释器，避免进入 Conda base。

```bash
image=flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64
env_dir=dev/images/kunlun-infer-vllm/v2/env/v0
container=flagrt-kunlun-infer-v2-env-v0-p800
python_bin=/root/miniconda/envs/python310_torch29_cuda/bin/python
card=0
device_env=(-e DC_BACKEND=kunlun -e CUDA_VISIBLE_DEVICES="$card")
```

### 平头哥 PPU

推理镜像 v3 内置 **device-context 0.5.0**。使用带 `components-v3` 的镜像。原始 `:1012` 父镜像没有内置该组件。标准环境要求指定两张不同的空闲卡，用 `ppu-smi` 核对。示例映射物理卡 0 和 1，探测进程仅使用容器内第一个逻辑设备。

```bash
image=flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64
env_dir=dev/images/thead-ppu-runtime/v3/env/v0
container=flagrt-ppu-infer-v3-env-v0-ppu
python_bin=/usr/local/bin/python3
export PPU_CARD0=0 PPU_CARD1=1
device_env=(-e DC_BACKEND=ppu -e CUDA_VISIBLE_DEVICES=0)
```

## 2. 启动镜像自带的运行环境

若宿主机缺少对应镜像，用 `docker load -i /path/to/image.tar.gz` 导入团队提供的离线镜像归档，将路径替换为实际文件名。若缺少 `env/v0` 目录，请核对仓库版本。宿主机默认 Python 版本低于 3.8 时，可用 `export FLAGRT_PYTHON=/usr/bin/python3.11` 指定已有解释器。

```bash
docker image inspect "$image" --format '{{.Id}}' &&
  bash dev/lib/up.sh "$env_dir" --strict
```

`--strict` 会核对仓库登记的镜像基线。已有容器或新启动的容器均可用下一步确认。若复用已有容器，请先确认它映射了对应设备，并按实际情况修改 `container`。

## 3. 验证内置组件并调用设备接口

在宿主机执行以下命令。脚本先检查运行容器的镜像 ID，再检查 Python 实际加载的文件和发行包记录，最后在设备上计算并读取显存。

```bash
(
set -e
expected_id=$(docker image inspect "$image" --format '{{.Id}}')
actual_id=$(docker inspect --type container "$container" --format '{{.Image}}')
if [[ "$actual_id" != "$expected_id" ]]; then
    echo "容器镜像为 $actual_id，预期为 $expected_id" >&2
    exit 1
fi
docker exec -i "${device_env[@]}" "$container" "$python_bin" -s - <<'PY'
import os
import sys
from importlib.metadata import distribution
from pathlib import Path
import runtime

name = os.environ["DC_BACKEND"]
version = {"ascend": "0.4.0", "kunlun": "0.5.0", "ppu": "0.5.0"}[name]
pkg = distribution("flagos-device-context")
origin = Path(runtime.__file__).resolve()
print("python =", sys.executable)
print("device-context =", pkg.version, origin)
if pkg.version != version or "site-packages" not in origin.parts:
    raise SystemExit("请检查镜像版本、解释器和源码挂载")
if origin != Path(pkg.locate_file("runtime/__init__.py")).resolve():
    raise SystemExit("导入路径与镜像内发行包记录不一致")

backend = runtime.use(name)
count = runtime.device_count()
if count != 1:
    raise SystemExit(f"示例需要一个可见设备，实际为 {count}，请检查设备映射与选卡变量")
runtime.set_device(0)
if not runtime.probe_device(0):
    raise SystemExit("设备探测失败")

import torch
device = torch.device(backend.device_type, 0)
x = torch.ones(4, device=device)
result = (x * 2).cpu().tolist()
if x.device != device or result != [2.0] * 4:
    raise SystemExit("设备或计算结果异常")
stats = runtime.memory_stats(0)
print("backend =", runtime.current_name(), "device =", x.device)
print("result =", result)
print("memory (MiB) =", {k: stats[k] for k in ("total_mb", "used_mb", "free_mb")})
PY
)
```

成功时应看到镜像内的 `site-packages/runtime/__init__.py`、计算结果 `[2.0, 2.0, 2.0, 2.0]` 和显存读数。昇腾显示 `ascend / npu:0`。昆仑芯、平头哥分别显示 `kunlun / cuda:0` 和 `ppu / cuda:0`，两者的厂商 PyTorch 均提供 CUDA 兼容接口。

## 4. 在自己的推理进程中使用

将 `DC_BACKEND` 和选卡变量传给**实际推理进程**。上一步的 `docker exec -e` 只作用于当次命令。每个新进程加载模型前选择一次后端，模型与输入使用相同的逻辑设备。

```python
import os
import runtime

backend = runtime.use(os.environ["DC_BACKEND"])
runtime.set_device(0)
device = f"{backend.device_type}:0"

# 将模型和输入放到 device 上，按需读取显存。
print(runtime.memory_stats(0))
```

## 常见问题

- **找不到 runtime 或版本不符**。检查镜像完整标签和解释器。移除指向 `device-context/prototype` 的导入路径。P800 请勿把宿主仓库覆盖挂载到 `/workspace`。
- **昇腾可见设备数为 0**。检查容器是否映射了目标 `/dev/davinciN`、`/dev/davinci_manager`、`/dev/devmm_svm` 和 `/dev/hisi_hdc`，并挂载宿主机的 `/usr/local/Ascend/driver`。若仍无法识别设备，请管理员核对容器权限。部分主机需要特权模式，该模式会扩大容器的设备访问范围。
