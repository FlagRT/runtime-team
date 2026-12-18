# 重建 ascend-infer-vllm v2

## 父镜像与构建输入

- 父镜像 tag 为 `quay.io/ascend/vllm-ascend:v0.20.2rc1-a3`，image ID 为 `sha256:2e56022ae5b39930e6df12cbd69cece9156adf2a2a1136952f87c1ef0960315f`。父镜像 registry digest 为 `sha256:5cf8a2b6db8b06eb1bc7fc7d191d667aebf2b197351bdba13f776918c11ec7a7`。
- 版本依据为[现行锁定声明](../../../stack.lock.910c.v4.yaml)的 `lock.infer` 及[父镜像基线](../v1/image.baseline.yaml)。可用 `docker pull quay.io/ascend/vllm-ascend@sha256:5cf8a2b6db8b06eb1bc7fc7d191d667aebf2b197351bdba13f776918c11ec7a7` 获取，再确保上述 tag 指向该镜像。
- 目标 Python 为 `/usr/local/python3.11.15/bin/python3`。父镜像 `docker image history --no-trunc` 显示了该 Python 目录的 COPY，镜像 PATH 包含其 bin。对同 image ID 的现有容器只读检查确认该入口解析到可执行的 `python3.11`。
- 三个 wheel 为纯 Python，整套输入要求 Python ≥3.10。格式为 `py3-none-any`，没有必装依赖。[输入锁定清单](assets/wheels.lock)每行分别登记 SHA-256、文件名与原始下载链接。
- wheel 文件保存在 `assets/wheels/`，按镜像目录 Git 忽略规则独立取用。重建和基线复核均须保留该路径的已校验文件；离线时可从同版本离线存档补齐。

## 准备与构建

在本版本目录执行：

```bash
./build.sh --prepare-only     # 校验并按需下载构建输入
./build.sh                    # 在允许构建的窗口执行，生成下文的目标 tag
```

可指定 `./build.sh [--prepare-only] <构建上下文目录>`。脚本会将配方和三个锁定 wheel 复制到指定目录，并保留本版本目录的 wheel 供基线工具读取。使用专用的构建上下文目录。

`PARENT_IMAGE` 可指定指向同一锚定 ID 的本地镜像名，`PYTHON_BIN` 可指定镜像中的 Python 绝对路径。发布构建用配方默认值，使构建参数与基线导出器静态读取的默认值一致。构建脚本在执行前核对父镜像 ID 和 registry digest，执行时使用本地父镜像和 `--network=none`。

## 构建后验证和基线导出

仓根执行以下无卡包验收。三个版本必须匹配且模块可导入；退出时应输出 `overall: PASS`：

```bash
image='flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64'
docker run --rm --network=none --entrypoint '/usr/local/python3.11.15/bin/python3' "$image" -c '
from importlib import import_module
from importlib.metadata import version

for dist, expected, module in (
    ("flagos-device-context", "0.4.0", "runtime"),
    ("flagmemory", "0.3.0", "flagmemory"),
    ("flagrt-framework-adapter", "0.4.0", "flagrt_adapter"),
):
    actual = version(dist)
    if actual != expected:
        raise SystemExit(f"{dist}: expected {expected}, got {actual}")
    import_module(module)
print("overall: PASS")
'
```

在同一解释器下采集、排序并比对父镜像与目标镜像的 `pip freeze`；检查差异限于上述三个包，保留完整快照用于重建比对。真卡验收时用派生镜像的环境配置验证，避免三个源码挂载覆盖镜像内 wheel。用选定 die、宿主驱动和模型运行服务冒烟。

确认包验收后在仓根导出镜像基线并运行核对：

```bash
python3 dev/lib/baseline.py export --image dev/images/ascend-infer-vllm/v2
python3 dev/lib/baseline.py check --image dev/images/ascend-infer-vllm/v2
```

检查三个 `baked_packages` 条目的实装版本、`wheel.filename`、`wheel.sha256` 和 `wheel.source`。镜像基线以工具导出结果为准。用于发布验收的环境配置就绪后，按规范登记相关运行环境基线，并用 `up.sh --strict` 核对。

## 产物登记时点

| 字段 | 当前值 | 何时填写 |
|---|---|---|
| 目标 tag | `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64` | 配方已声明。 |
| 目标 image ID | `待构建后登记` | 构建成功后按 `docker image inspect --format '{{.Id}}' "$image"` 实测，导出到镜像基线并填归档清单。 |
| 目标 registry digest | `待发布到镜像仓库后登记` | 镜像推送 registry 后按 `RepoDigests` 或 registry manifest 查询并核对；纯离线发布时登记无 registry digest。 |
| 归档大小、SHA-256 | `待离线包生成并回读后登记` | 平台一致的独立 Docker 存储回读、镜像 ID 核对通过后，用 `stat -c %s` 和 `sha256sum` 登记压缩包。 |

归档方式与文件名见[离线归档清单](ARCHIVE.md)。
