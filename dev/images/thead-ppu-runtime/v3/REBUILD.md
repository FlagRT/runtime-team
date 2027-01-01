# 重建 thead-ppu-runtime v3

## 父镜像与构建输入

- 父镜像 tag 为 `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`，image ID 为 `sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527`。父镜像 registry digest 为 `sha256:399937f1d77a0565ffcfae386d6abc0b9f4f16b1546e9ae46f49d7d75355bb03`，即该 tag 在 Harbor 上的 Docker 清单摘要。
- 该清单的配置摘要与上述 image ID 逐字相同，父镜像按此对应。可用 `docker pull harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540@sha256:399937f1d77a0565ffcfae386d6abc0b9f4f16b1546e9ae46f49d7d75355bb03` 获取，再确保上述 tag 指向该镜像。构建机上的父镜像副本 `RepoDigests` 为空，构建入口以 image ID 核对为准。
- 目标 Python 为 `/usr/local/bin/python3`，版本 3.12.3，`site-packages` 位于 `/usr/local/lib/python3.12/site-packages`。
- 三个 wheel 为纯 Python，格式为 `py3-none-any`，运行期均无强制依赖；整套输入要求 Python ≥3.10。[输入锁定清单](assets/wheels.lock)每行分别登记 SHA-256、文件名与原始下载链接，三个 wheel 的三个值与各自发布页登记的校验值一致。
- wheel 文件保存在 `assets/wheels/`，按镜像目录的 Git 忽略规则不入库。重建和基线复核均须保留该路径的已校验文件；离线时可从同版本离线存档补齐。
- 父镜像内的 vllm-plugin-fl 为 editable 安装：`vllm-plugin-fl 0.3.0rc2.post3`，源码树位于镜像内 `/opt/vllm-plugin-FL`，提交 `f1052770d3ff2666d86f46d1779648dba62b2cbc`，即标签 `v0.3.0-rc2.post3` 所指的树。`site-packages` 内只有 dist-info，`vllm_fl` 经 `.pth` 与查找器映射到该目录。
- vllm-plugin-fl 的固化输入是该树之上的一个提交 `b15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`（`FlagRT/vllm-plugin-FL`），唯一父提交就是上述 `f1052770`，只改 `vllm_fl/worker/worker.py` 一行。输入文件是 GitHub 按该提交号生成的源码压缩包，保存在 `assets/src/`，同样不入库；直链与 SHA-256 见[锁定清单](assets/wheels.lock)。压缩包不带 `.git`，只有一个顶层目录，共 461 个文件，内容与该提交的 git 树一致。
- 源码压缩包的内容按提交号核对：在含该提交的检出里取 `git ls-tree -r <提交号>` 列出的各文件 blob 标识，对解包后的同名文件执行 `git hash-object --no-filters`，逐项比对。GitHub 不保证按提交号生成的压缩包字节长期不变，取回后 SHA-256 不符时先按此法核对内容，再更新锁定清单。
- 插件的构建依赖用镜像内已有的（pip 24.0、setuptools 81.0.0、setuptools-scm 10.3.4、wheel 0.45.1），配方以 `--no-build-isolation` 安装，不从网络取构建依赖。setuptools-scm 从 git 元数据取版本；源码压缩包不带 `.git` 时会落到 pyproject 的 `fallback_version`（`0.0.0`），故配方经 `SETUPTOOLS_SCM_PRETEND_VERSION` 给定版本串 `0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`：公开版本与父镜像内插件一致，local 段是提交号。

## 准备与构建

在本版本目录执行：

```bash
./build.sh --prepare-only     # 校验并按需下载构建输入，解包插件源码
./build.sh                    # 在允许构建的窗口执行，生成下文的镜像 tag
```

可指定 `./build.sh [--prepare-only] <构建上下文目录>`。脚本会将配方和三个锁定 wheel 复制到指定目录，把插件源码压缩包解到该目录的 `src/vllm-plugin-FL/`，并保留本版本目录的 wheel 供基线工具读取。使用专用的构建上下文目录。

构建输入已在 `assets/` 下时，脚本只校验、不联网。构建机无外网时，先在可联网的机器上按[锁定清单](assets/wheels.lock)取回三个 wheel 与源码压缩包，分别放入 `assets/wheels/` 与 `assets/src/`。上下文为本版本目录时，解出的 `src/` 按本目录 `.gitignore` 不入库。

`PARENT_IMAGE` 可指定指向同一锚定 ID 的本地镜像名，`PYTHON_BIN` 可指定镜像中的 Python 绝对路径。发布构建用配方默认值，使构建参数与基线导出器静态读取的默认值一致。构建脚本在执行前核对父镜像 image ID，执行时使用本地父镜像和 `--network=none`。

## 构建后验证和基线导出

在仓根导出镜像基线并执行离线核对：

```bash
python3 dev/lib/baseline.py export --image dev/images/thead-ppu-runtime/v3
python3 dev/lib/baseline.py check --image dev/images/thead-ppu-runtime/v3
```

检查三个 `baked_packages` 条目的实装版本、`wheel.filename`、`wheel.sha256` 和 `wheel.source`。vllm-plugin-fl 的条目是 `baked_repos` 下的 `vllm-plugin-FL`，`commit` 为 `b15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`，`install` 为 `pip (non-editable)`。镜像基线以工具导出结果为准。宿主默认 `python3` 低于基线工具的版本要求时，改用满足要求的解释器执行上述命令。

固化形态冒烟以导出的镜像基线为锚，使用短生命周期、无网络、无 PPU 设备映射、无挂载的容器。要求三个包版本匹配、可以导入、加载路径属于镜像内 `site-packages` 且匹配发行包的安装记录，父镜像对照查不到三个包。三个包的发行包名分别为 `flagos-device-context`、`flagmemory` 和 `flagrt-framework-adapter`，顶层模块名分别为 `runtime`、`flagmemory` 和 `flagrt_adapter`。

```bash
python3.11 dev/images/thead-ppu-runtime/v3/smoke.py
```

脚本在仓根执行，先在父镜像、再在本镜像各起一个容器核对，版本锚取自[镜像基线](image.baseline.yaml)：三个包的版本与 wheel SHA-256、vllm-plugin-fl 的提交号；本镜像的 image ID 与基线逐字一致才起容器。vllm-plugin-fl 的核对项为：版本串 `0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`，非 editable 安装且不在可编辑安装清单中，`vllm_fl` 自镜像内 `site-packages` 加载并匹配安装记录，`worker.py` 含 `AsyncModelRunnerOutput` 那一行，`site-packages` 内无基座 editable 安装的 `.pth` 与查找器；父镜像对照为 editable 安装，版本串 `0.3.0rc2.post3`，自 `/opt/vllm-plugin-FL` 加载。两侧均记录实际解释器、搜索路径与安全路径标志：`sys.flags.safe_path` 为真，搜索路径上站点目录之外没有同名模块（`shadow_paths` 为空），容器内 PPU 设备节点不可打开。脚本输出 `"overall": "PASS"` 时退出码为 0，并把结果写入[固化形态冒烟结果](evidence/summary.json)、运行日志 [smoke-log.txt](evidence/smoke-log.txt) 与加载证据 [imports.json](evidence/imports.json)。

冒烟容器设 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 与 `PYTHONSAFEPATH=1`，这是无设备冒烟的专设条件；真卡样例沿用其运行环境与实际后端，不沿用这两个设置。

vllm-plugin-fl 按下列三条核对，父镜像对照的版本串为 `0.3.0rc2.post3` 且出现在 `pip list --editable` 中：

```bash
image='flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64'
docker image inspect --format '{{index .Config.Labels "io.flagrt.vllm_plugin_fl.ref"}}' "$image"
docker run --rm --network none --entrypoint /usr/local/bin/python3 "$image" -m pip list --editable
docker run --rm --network none --entrypoint /usr/local/bin/python3 "$image" -c 'import importlib.metadata as m, pathlib; d = m.distribution("vllm-plugin-fl"); w = pathlib.Path(d.locate_file("vllm_fl/worker/worker.py")); print(d.version, w.resolve()); print([l.strip() for l in w.read_text().splitlines() if "AsyncModelRunnerOutput, NoneType" in l])'
```

依次应得到：标签值等于 `b15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`；可编辑安装列表里没有 `vllm-plugin-fl`；版本串 `0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977` 与 `worker.py` 的路径，路径位于 `/usr/local/lib/python3.12/site-packages/vllm_fl/worker/` 下；最后一行是含 `AsyncModelRunnerOutput` 的那一行。

完整重建等价性验证需在同一解释器下采集、排序并比对父镜像与目标镜像的 `pip freeze`，检查差异限于上述三个包与 vllm-plugin-fl 的版本串，保留完整快照用于重建比对。真卡验收时用派生镜像的运行环境配置验证，不得以源码挂载或环境层包覆盖镜像内的三个 wheel 与 vllm-plugin-fl。用于发布验收的环境配置就绪后，按规范登记运行环境基线，并用 `up.sh --strict` 核对。

## 产物登记时点

| 字段 | 当前值 | 何时填写 |
|---|---|---|
| 镜像 tag | `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64` | 依据构建配方和 Docker 本机登记。 |
| 构建时间（UTC） | 待构建后登记 | 读取 `docker image inspect` 的 `.Created`。 |
| 完整 image ID | 待构建后登记 | 核对 Docker 本机 ID 与镜像基线 `image.baseline.yaml`。 |
| 固化形态冒烟 | `PASS`，三个包与 vllm-plugin-fl 均通过版本、导入、加载位置和安装记录核对，父镜像查不到三个包 | 见[固化形态冒烟结果](evidence/summary.json)。 |
| 首发运行环境 | 待建成并经严格启动核对后登记 | `env/v0` 的装配文件与环境基线就绪、`up.sh --strict` 通过后登记。 |
| 目标 registry digest | `待发布到镜像仓库后登记` | 镜像推送 registry 后按 `RepoDigests` 或 registry manifest 查询并核对；纯离线发布时登记无 registry digest。 |
| 归档大小、SHA-256 | 见[归档清单](ARCHIVE.md) | 平台一致的独立 Docker 存储回读、镜像 ID 核对通过后，用 `stat -c %s` 和 `sha256sum` 登记压缩包。 |

归档方式与文件名见[离线归档清单](ARCHIVE.md)。
