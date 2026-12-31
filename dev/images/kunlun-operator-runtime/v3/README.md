# kunlun-operator-runtime v3

昆仑芯 P800（XPU）运行时底座，在 `kunlun-operator-runtime v2` 之上固化运行时三组件的发行 wheel。

## 用途与现状

- **镜像**：`flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64`
  完整镜像 ID 见 [`image.baseline.yaml`](image.baseline.yaml)（该文件由
  `dev/lib/baseline.py export` 生成，不手工编辑，是版本事实的唯一来源）。
- **父镜像**：`flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`
  （本组自构建、未推镜像仓 ⇒ 无镜像仓摘要，身份以完整镜像 ID 核对，构建入口在构建前先核对该 ID）。
  配方见 [`../v2/Dockerfile.repro`](../v2/Dockerfile.repro)，本镜像基线的 `image.recipe` 同时列出两份配方。
- **本层固化内容**：三个纯 Python 发行 wheel（`py3-none-any`），以 `--no-index --no-deps` 装入底座
  目标 env 解释器。底座的 torch / torch_xmlir / flagtree / FlagGems 等资产原样保留，本层不改底座
  任何已有内容。

| 固化包 | 顶层模块 | 版本 | 发布轴 |
|---|---|---|---|
| `flagos-device-context` | `runtime` | 0.5.0 | 设备执行上下文 `runtime-v0.5.0` |
| `flagmemory` | `flagmemory` | 0.3.0 | 显存池管理器 `v0.3.0` |
| `flagrt-framework-adapter` | `flagrt_adapter` | 0.4.0 | 框架接入 `v0.4.0` |

版本锚为 `version` + `wheel.sha256` 双锚，由基线工具自配方与构建上下文自动产出；来源与校验值登记在
[`assets/wheels.lock`](assets/wheels.lock)（三字段：SHA-256、文件名、发布页直链）。

- **目标解释器**：`/root/miniconda/envs/python310_torch29_cuda/bin/python3`（Python 3.10.18）。
  conda 多环境底座，`PATH` 上的 `python3` 是 miniconda base 的 3.13.11，不是目标 env。
  该解释器无 `PYTHONSAFEPATH` / `-P`（3.11 起才有），搜索路径收紧的等效办法见 `smoke.py` 与
  `env/v0/verify-env.sh` 的文件头。
- **运行环境**：现行推荐 = [`env/v0/`](env/v0/)（镜像基线的 `image.env_current` 指向它）。
- **环境层包**：`env_packages: []`。三个组件已在镜像内，环境层不得以同名包或源码挂载覆盖
  （`dev/ENV-SPEC.md` §3.3 规则 1）。
- **限制**：本腿未新建多段验收套件；真卡验收取的是 `env/v0/verify-env.sh` 的四项判据
  （判据自 v2 的 `env/v1/verify-env.sh` 原样移植）加固化物口径的加载位置断言。
  GEMM 类算子（mm/bmm/addmm）的数值限制见 [`env/v0/README.md`](env/v0/README.md)「数值限制」。

## 复现

```bash
# 仓根执行。构建输入按 assets/wheels.lock 取回并逐个校验；父镜像 ID 在构建前核对。
bash dev/images/kunlun-operator-runtime/v3/build.sh                 # 构建
bash dev/images/kunlun-operator-runtime/v3/build.sh --prepare-only  # 只备齐构建输入
```

完整步骤（构建输入、构建、基线导出与核对、归档）见 [`REBUILD.md`](REBUILD.md)；
离线包的制作、校验与载入见 [`ARCHIVE.md`](ARCHIVE.md)。

### 启动运行环境

```bash
docker ps                       # 共享机礼貌：先看本机有哪些容器（不要动他人容器）
xpu_smi | head -45              # 挑 0% 利用率 / 0MiB 显存的空闲卡
FLAGRT_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh \
  dev/images/kunlun-operator-runtime/v3/env/v0 --strict
```

挂载口径与设备纪律见 [`env/v0/docker-compose.yml`](env/v0/docker-compose.yml) 文件头。

## 验证

```bash
IMAGE_DIR=dev/images/kunlun-operator-runtime/v3
ENV_DIR=$IMAGE_DIR/env/v0
IMAGE_REF=flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64

python3 dev/lib/baseline.py export --image "$IMAGE_DIR" --image-ref "$IMAGE_REF" \
    --env-current "$ENV_DIR"            # 父镜像无镜像仓摘要 ⇒ 显式给 --image-ref
python3 dev/lib/baseline.py check --image "$IMAGE_DIR"
python3 dev/images/kunlun-operator-runtime/v3/smoke.py      # 固化形态冒烟（无设备、无挂载）
```

- **构建期自检**（写在配方的同一条 `RUN` 里，断言不过即构建失败）：三个发行包的版本等于登记值；
  三个顶层模块都自镜像内 `site-packages` 加载。
- **固化形态冒烟** `smoke.py`：在无设备映射、无挂载、无网络的短期容器内，对三个固化包核发行包身份、
  版本面、加载位置落在镜像内 `site-packages`、`shadow_paths` 为空、发行包记录拥有该文件及其哈希；
  同样的检查在父镜像上跑一遍作对照（三个包在父镜像中查不到）。结果落
  [`evidence/summary.json`](evidence/summary.json)、加载证据落 `evidence/imports.json`、
  原始日志落 `evidence/smoke-log.txt`。
- **真卡验收**：证据见 [`evidence/baked-20261227/`](evidence/baked-20261227/)（原始日志 + 机器可判
  结果 + 加载证据），同机同卡的固化前对照见
  [`../v2/evidence/pre-baked-20261227/`](../v2/evidence/pre-baked-20261227/)。

<!-- changelog:
2026-12-27 首版建立（ADR-0038 §9.2 / §3.4 / §9.6）：以 v2 镜像为父镜像固化三个纯 Python 发行 wheel
（设备执行上下文 0.5.0 / FlagMemory 0.3.0 / framework-adapter 0.4.0），不改底座；版本锚走扩展后的
基线工具自动产出的 baked_packages（version + wheel.sha256），不走手工登记路径；首发运行环境只设
env/v0，不建 demo/。
-->
