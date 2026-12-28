# 重建 kunlun-operator-runtime v3

## 父镜像与构建输入

- **父镜像**：`flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`
  完整镜像 ID `sha256:cac5ddae5f62b356622858dd4f0ea0f82d489cf0cb71e7230f0f97797c25605a`（约 37.2 GB）。
  本组自构建、未推镜像仓 ⇒ 无镜像仓摘要；`build.sh` 在构建前以 `docker image inspect` 核对该完整
  镜像 ID，不符即拒绝构建。父镜像不在本机时按 [`../v2/REBUILD.md`](../v2/REBUILD.md) 先重建 v2。
- **构建输入**：三个发行 wheel，来源、文件名与 SHA-256 登记在 [`assets/wheels.lock`](assets/wheels.lock)。
  `build.sh` 按清单取回（已在 `assets/wheels/` 则只校验），逐个 `sha256sum --check --strict`；
  `.whl` 实体不入仓（见 [`.gitignore`](.gitignore)），入仓的是锁定清单。
  无外网的构建机须事先把三个文件放进 `assets/wheels/`。
- **目标解释器**：`/root/miniconda/envs/python310_torch29_cuda/bin/python3`（Python 3.10.18），
  由配方的 `ARG PYTHON_BIN` 给出；基线工具读镜像内 pip 元数据也以它为入口。

## 准备与构建

```bash
# 仓根执行
bash dev/images/kunlun-operator-runtime/v3/build.sh --prepare-only   # 只取回并校验构建输入
bash dev/images/kunlun-operator-runtime/v3/build.sh                  # 校验 + 构建
```

- 构建以 `DOCKER_BUILDKIT=0 docker build --network=none` 进行：三个 wheel 已在构建上下文，构建期
  不需要外网。
- `PARENT_IMAGE`、`PYTHON_BIN` 的默认值取自配方的 `ARG`，可用同名环境变量覆盖；`PYTHON_BIN` 必须是
  镜像内解释器的绝对路径。
- 构建耗时以 pip 安装三个纯 Python wheel 为主（分钟级）；镜像体积相对父镜像只增加三层。

## 构建后验证和基线导出

```bash
IMAGE_DIR=dev/images/kunlun-operator-runtime/v3
ENV_DIR=$IMAGE_DIR/env/v0
IMAGE_REF=flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64

python3 dev/lib/baseline.py export --image "$IMAGE_DIR" --image-ref "$IMAGE_REF" --env-current "$ENV_DIR"
python3 dev/lib/baseline.py check --image "$IMAGE_DIR"
python3 dev/images/kunlun-operator-runtime/v3/smoke.py

python3 dev/lib/baseline.py export "$ENV_DIR" --require-clean
python3 dev/lib/baseline.py check "$ENV_DIR"
FLAGRT_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh "$ENV_DIR" --strict
```

- **`--image-ref` 是必须的**：父镜像无镜像仓摘要，镜像身份全部落在完整镜像 ID 上，`export` 的镜像
  引用显式给出，不靠推断（`dev/ENV-SPEC.md` §4.1）。
- **`check --image` 的离线核对**：`baked_packages` 的 `wheel.source` 为构建上下文文件路径时，
  `check` 重算该文件的 sha256 并与基线逐字比对，不联网。
- **构建期自检**写在配方的同一条 `RUN` 里（版本等于登记值 + 三个顶层模块自镜像内 `site-packages`
  加载），断言不过即构建失败，不依赖构建后的任何人工步骤。
- **固化形态冒烟** `smoke.py` 在无设备映射、无挂载、无网络的短期容器内跑，并在父镜像上跑同样的
  检查作对照；它自己核对镜像 ID 与基线、父镜像 ID 与配方登记值逐字一致，不一致即拒绝继续。

## 踩坑

- **`sys.flags.safe_path` 在 Python 3.10 不存在**：直接读该属性会抛 `AttributeError`，在 3.10 的目标
  解释器上必崩。本目录的脚本一律用 `getattr(sys.flags, "safe_path", 0)` 读，并把
  `safe_path_supported` 一并落档；搜索路径收紧改用等效办法（冒烟用 `-I` 隔离模式，装置自证用 `-s`
  加受控的 `PYTHONPATH`），其在进程内确已生效由机器可判结果自证。
- **父镜像列出的镜像仓摘要等于它自己的镜像 ID**：本机 `docker image inspect` 对父镜像给出一条
  `RepoDigests`，其摘要与该镜像的完整镜像 ID 逐字相同。镜像仓的 manifest 摘要绝不等于镜像 ID，
  故该条目不是推送过镜像仓的证据。`smoke.py` 的判据据此写成「列出的每条摘要都等于该镜像自己的
  镜像 ID（即都不来自镜像仓）」，并把原始列表一并落档。
- **`FROM` 自建父镜像时父镜像基线的 `baked_packages` 不进本镜像基线**：基线工具展开自建父镜像时
  继承 `base_image` / `baked_repos` / `baked_resources` / `recipe`，不继承父镜像基线的
  `baked_packages`。父镜像的 flagtree `0.6.1+xpu3.6` 版本锚因此只登记在
  [`../v2/image.baseline.yaml`](../v2/image.baseline.yaml)，本镜像基线的 `image.recipe` 列出
  两份配方可追溯到它。

## 产物登记时点

- `image.baseline.yaml` 与 `env/v0/env.baseline.yaml` 由基线工具生成，构建与启动核对通过后即为
  该版本的版本事实；镜像仓摘要在推送到镜像仓后才存在，当前未推送。
- 证据目录只新增不覆盖：固化形态冒烟落 `evidence/`，真卡验收落 `evidence/baked-<日期>/`。

<!-- changelog:
2026-12-27 首版建立：记录父镜像 ID 核对、构建输入锁定清单与离线校验、基线导出必给 --image-ref、
构建期自检与固化形态冒烟的位置，以及本轮实测到的三个坑（py3.10 无 safe_path、父镜像的 RepoDigests
等于其镜像 ID、自建父镜像的 baked_packages 不被继承）。
-->
