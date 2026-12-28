# 重建 thead-ppu-runtime v4

## 父镜像与构建输入

- 父镜像 tag 为 `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-x86_64`，image ID 为 `sha256:1ba7ead15378160ba9aa1dafcfb77686de6b16732590ffab062bab19c60c32b8`。
- 父镜像在本组内构建、未推送镜像仓库，因此没有 registry digest，构建机上的副本 `RepoDigests` 为空；构建入口与冒烟一律以完整 image ID 核对，不按 registry digest 核对。父镜像的配方与版本事实见 [`v2`](../v2/README.md) 及其[镜像基线](../v2/image.baseline.yaml)，其自身的 FlagTree 官方基座与 registry digest 由该基线登记。父镜像缺失时按 [`v2` 的归档清单](../v2/ARCHIVE.md)从离线包载入后核对 image ID。
- 目标 Python 为 `/usr/local/bin/python3`，版本 3.12.3，`site-packages` 位于 `/usr/local/lib/python3.12/site-packages`。
- 三个 wheel 为纯 Python，格式为 `py3-none-any`，运行期均无强制依赖；整套输入要求 Python ≥3.10。[输入锁定清单](assets/wheels.lock)每行分别登记 SHA-256、文件名与原始下载链接，三个 wheel 的三个值与各自发布页登记的校验值一致。
- wheel 文件保存在 `assets/wheels/`，按本目录与镜像目录的 Git 忽略规则不入库。重建和基线复核均须保留该路径的已校验文件；离线时可从同版本离线存档补齐。

## 准备与构建

在本版本目录执行：

```bash
./build.sh --prepare-only     # 校验并按需下载构建输入
./build.sh                    # 在允许构建的窗口执行，生成下文的镜像 tag
```

可指定 `./build.sh [--prepare-only] <构建上下文目录>`。脚本会将配方和三个锁定 wheel 复制到指定目录，并保留本版本目录的 wheel 供基线工具读取。使用专用的构建上下文目录。

构建输入已在 `assets/` 下时，脚本只校验、不联网。构建机无外网时，先在可联网的机器上按[锁定清单](assets/wheels.lock)取回三个 wheel，放入 `assets/wheels/`。

`PARENT_IMAGE` 可指定指向同一锚定 ID 的本地镜像名，`PYTHON_BIN` 可指定镜像中的 Python 绝对路径。发布构建用配方默认值，使构建参数与基线导出器静态读取的默认值一致。构建脚本在执行前核对父镜像 image ID，执行时使用本地父镜像和 `--network=none`。

## 构建后验证和基线导出

在仓根导出镜像基线并执行离线核对：

```bash
python3 dev/lib/baseline.py export --image dev/images/thead-ppu-runtime/v4
python3 dev/lib/baseline.py check --image dev/images/thead-ppu-runtime/v4
```

检查三个 `baked_packages` 条目的实装版本、`wheel.filename`、`wheel.sha256` 和 `wheel.source`。镜像基线以工具导出结果为准。宿主默认 `python3` 低于基线工具的版本要求时，改用满足要求的解释器执行上述命令；平头哥两台机器的默认 `python3` 为 3.6.8，用 `python3.11` 执行。该解释器须装有 `PyYAML`，固化形态为 wheel 时另须 `packaging`（wheel 文件名解析与 wheel 校验值核对用它），否则导出与核对在 wheel 相关路径上直接报错退出。

固化形态冒烟以导出的镜像基线为锚，使用短生命周期、无网络、无 PPU 设备映射、无挂载的容器。要求三个包版本匹配、可以导入、加载路径属于镜像内 `site-packages` 且匹配发行包的安装记录，父镜像对照查不到三个包。三个包的发行包名分别为 `flagos-device-context`、`flagmemory` 和 `flagrt-framework-adapter`，顶层模块名分别为 `runtime`、`flagmemory` 和 `flagrt_adapter`。

```bash
python3.11 dev/images/thead-ppu-runtime/v4/smoke.py
```

脚本在仓根执行，先在父镜像、再在本镜像各起一个容器核对，版本锚取自[镜像基线](image.baseline.yaml)：三个包的版本与 wheel SHA-256；本镜像的 image ID 与基线逐字一致、父镜像 image ID 与配方锚定值逐字一致才起容器。两侧均记录实际解释器、搜索路径与安全路径标志：`sys.flags.safe_path` 为真，搜索路径上站点目录之外没有同名模块（`shadow_paths` 为空），容器内 PPU 设备节点不可打开、`torch` 枚举不到设备。脚本输出 `"overall": "PASS"` 时退出码为 0，并把结果写入[固化形态冒烟结果](evidence/summary.json)、运行日志 [smoke-log.txt](evidence/smoke-log.txt) 与加载证据 [imports.json](evidence/imports.json)。

冒烟容器设 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 与 `PYTHONSAFEPATH=1`，这是无设备冒烟的专设条件；真卡样例沿用其运行环境与实际后端，不沿用这两个设置。

三个固化包也可按下列命令单独核对：

```bash
image='flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64'
docker run --rm --network none --runtime runc --entrypoint /usr/local/bin/python3 "$image" -m pip show flagos-device-context flagmemory flagrt-framework-adapter
docker run --rm --network none --runtime runc --entrypoint /usr/local/bin/python3 "$image" -P -c 'import importlib.util as u, pathlib; print(*[(m, str(pathlib.Path(u.find_spec(m).origin).resolve())) for m in ("runtime", "flagmemory", "flagrt_adapter")], sep="\n")'
```

依次应得到：三个发行包的版本为 0.5.0、0.3.0 与 0.4.0；三个顶层模块的加载路径都在 `/usr/local/lib/python3.12/site-packages/` 下。父镜像上同样两条命令应报包不存在与模块找不到。

完整重建等价性验证需在同一解释器下采集、排序并比对父镜像与目标镜像的 `pip freeze`，检查差异限于上述三个包，保留完整快照用于重建比对。真卡验收时用派生镜像的运行环境配置验证，不得以源码挂载或环境层包覆盖镜像内的三个 wheel。用于发布验收的环境配置就绪后，按规范登记运行环境基线，并用 `up.sh --strict` 核对。

## 产物登记时点

| 字段 | 当前值 | 何时填写 |
|---|---|---|
| 镜像 tag | `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64` | 依据构建配方和 Docker 本机登记。 |
| 构建时间（UTC） | `2026-12-28T06:48:14.69546896Z` | 读取 `docker image inspect` 的 `.Created`。 |
| 完整 image ID | `sha256:4b323eb773e5eca08c7c74958d715005449ea5b3b1c7eac4d1dd40439df3e03b`（平台 `amd64/linux`，未压缩体量 41,747,796,395 字节，`RepoDigests` 为空） | 核对 Docker 本机 ID 与镜像基线 `image.baseline.yaml`。 |
| 固化形态冒烟 | 总判定 `PASS` | 见[固化形态冒烟结果](evidence/summary.json)。 |
| 首发运行环境 | `env/v0`，严格启动装前装后两轮核对通过、退出码 0 | `env/v0` 的装配文件与环境基线就绪、`up.sh --strict` 通过后登记。 |
| 目标 registry digest | `待发布到镜像仓库后登记` | 镜像推送 registry 后按 `RepoDigests` 或 registry manifest 查询并核对；纯离线发布时登记无 registry digest。 |
| 归档大小、SHA-256 | 离线包尚未产出，见[归档清单](ARCHIVE.md)「当前状态」 | 平台一致的独立 Docker 存储回读、镜像 ID 核对通过后，用 `stat -c %s` 和 `sha256sum` 登记压缩包。 |

归档方式与文件名见[离线归档清单](ARCHIVE.md)。
