# 重建 kunlun-infer-vllm v2

## 父镜像与构建输入

- **父镜像**：厂商 FlagRelease 发布镜像，配方以**镜像仓摘要**固定（`ARG PARENT_IMAGE` 写成
  `<repo>@sha256:…` 形式）。摘要与完整镜像 ID 见 [`image.baseline.yaml`](image.baseline.yaml)。
  `build.sh` 在构建前做两件事：配方里的父镜像引用必须按登记摘要固定；`docker image inspect` 列出的
  镜像仓摘要里必须出现该摘要。任一不符即拒绝构建。
  **本机观测**：该镜像的完整镜像 ID 与其镜像仓摘要是同一串（本机为 containerd snapshotter 存储后端）。
  两个读数分别核对，互不派生；[`smoke.py`](smoke.py) 的身份判据同样分两条写。
  厂商产物不可重建，父镜像不在本机时须按镜像仓摘要重新拉取。
- **构建输入**：
  - 三个发行 wheel，来源、文件名与 SHA-256 登记在 [`assets/wheels.lock`](assets/wheels.lock)。
    `build.sh` 按清单取回（已在 `assets/wheels/` 则只校验），逐个 `sha256sum --check --strict`；
    `.whl` 实体不入仓（见 [`.gitignore`](.gitignore)），入仓的是锁定清单。
    无外网的构建机须事先把三个文件放进 `assets/wheels/`。
  - 插件补丁 [`assets/vllm-plugin-fl-pooling-dispatch.patch`](assets/vllm-plugin-fl-pooling-dispatch.patch)
    **入仓**（不是取回件），`build.sh` 只校验其 sha256，不取回。
- **目标解释器**：`/root/miniconda/envs/python310_torch29_cuda/bin/python`（Python 3.10.18），
  由配方的 `ARG PYTHON_BIN` 给出；基线工具读镜像内 pip 元数据也以它为入口。

## 准备与构建

```bash
# 仓根执行
bash dev/images/kunlun-infer-vllm/v2/build.sh --prepare-only   # 只取回并校验构建输入
bash dev/images/kunlun-infer-vllm/v2/build.sh                  # 校验 + 构建
```

- 构建以 `DOCKER_BUILDKIT=0 docker build --network=none` 进行：三个 wheel 与补丁都已在构建上下文，
  构建期不需要外网。
- `PARENT_IMAGE`、`PYTHON_BIN` 的默认值取自配方的 `ARG`，可用同名环境变量覆盖；`PYTHON_BIN` 必须是
  镜像内解释器的绝对路径。
- 构建耗时以 pip 安装三个纯 Python wheel 与一次 `patch` 为主（分钟级）；镜像体积相对父镜像只增加几层。

## 插件树的版本锚

底座自带的 vllm-plugin-FL 以**可编辑方式**安装，真实源码在镜像内 `/workspace/vllm-plugin-FL`，
不在 site-packages。本配方给这棵树打了一行补丁，因此它的真实状态是**厂商提交 + 我方补丁**。
基线工具把这个事实分两处记录，读的时候必须合起来看：

| 记在哪 | 记的是什么 |
|---|---|
| `baked_repos.vllm_plugin_fl` 的 `commit` | **厂商提交**。来源是底座 pip 元数据，`check` 另以镜像内 `.git` HEAD 作镜像自证的第二锚 |
| `baked_resources` 的补丁条目 | **我方补丁**的文件名与 sha256，由配方 `COPY` 带入 |

**工具表达不了的部分，如实写在这里**：

1. **没有「父提交 + 补丁」的合成锚字段。** 工具的 `baked_repos.<repo>.patches` 子字段只挂在
   「配方以 `COPY src/<Repo>/` 带入、再非 editable 安装」的 repo 上；底座自带的 editable 安装走的是
   另一条代码路径，不接受补丁归属。要让补丁进那个字段，就得把底座那棵树换成本组带进去的副本 ——
   那正是本轮明确不采取的做法（底座那棵树带着厂商的昆仑芯后端支持提交，换仓有丢支持的风险）。
2. **打完补丁那棵树的 `.git` 工作区是脏的，这是如实状态，不消除。** 具体为：被补丁改动的
   `vllm_fl/worker/worker.py` 处于 modified；另有六个 `*_bak` / `*.before_npu` 未跟踪文件，是厂商侧
   手改残留、随底座继承而来，本层不碰。
   **没有为了让锚干净而往那棵树里提交或伪造提交号。** `.git` 的 HEAD 仍是厂商提交原值，
   `check` 的镜像自证第二锚因此仍然对得上 —— 它核的就是 HEAD，不核工作区。
3. **配方声明的 `io.flagrt.vllm_plugin_fl.ref` 标签当前不被工具交叉核对。** 工具的标签登记表以
   repo 名 `vllm-plugin-FL` 为键，而底座自带 editable 安装在基线里的条目名是 pip 发行名
   `vllm_plugin_fl`，两者对不上，`check` 因此只报
   `未登记 commit 标签（COMMIT_LABEL），由 image id 兜底`。该标签仍有价值（人读的声明），
   而**厂商提交这一断言的强制力由配方自己承担**：构建期自检在打补丁**之前**先断言
   `git rev-parse HEAD` 等于登记值，厂商换了底座内容即在构建期炸。

## 构建后验证和基线导出

```bash
IMAGE_DIR=dev/images/kunlun-infer-vllm/v2
ENV_DIR=$IMAGE_DIR/env/v0
IMAGE_REF=flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64

python3 dev/lib/baseline.py export --image "$IMAGE_DIR" --image-ref "$IMAGE_REF" --env-current "$ENV_DIR"
python3 dev/lib/baseline.py check --image "$IMAGE_DIR"
python3 dev/images/kunlun-infer-vllm/v2/smoke.py

python3 dev/lib/baseline.py export "$ENV_DIR" --require-clean
python3 dev/lib/baseline.py check "$ENV_DIR"
FLAGRT_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh "$ENV_DIR" --strict
```

- **`--image-ref` 是必须的**：本层产物只有本组自建标签、未推镜像仓，镜像身份落在完整镜像 ID 上，
  `export` 的镜像引用显式给出，不靠推断（`dev/ENV-SPEC.md` §4.1）。
- **`check --image` 的离线核对**：`baked_packages` 的 `wheel.source` 为构建上下文文件路径时，
  `check` 重算该文件的 sha256 并与基线逐字比对，不联网。
- **构建期自检**写在配方的同一条 `RUN` 里（父镜像身份 + 补丁已生效 + 三个包装上了），断言不过即构建
  失败，不依赖构建后的任何人工步骤。
- **固化形态冒烟** `smoke.py` 在无设备映射、无挂载、无网络的短期容器内跑，并在父镜像上跑同样的
  检查作对照；它自己核对镜像 ID 与基线、父镜像摘要与配方登记值逐字一致，不一致即拒绝继续。

## 踩坑

- **`sys.flags.safe_path` 在 Python 3.10 不存在**：直接读该属性会抛 `AttributeError`，在 3.10 的目标
  解释器上必崩。本目录的脚本一律用 `getattr(sys.flags, "safe_path", 0)` 读，并把
  `safe_path_supported` 一并落档；搜索路径收紧改用等效办法（`-I` 隔离模式），其在进程内确已生效由
  机器可判结果自证。
- **镜像 `Entrypoint=["/bin/bash"]` 且不带 `-c`**：`docker run <镜像> echo X` 等于让 bash 把
  `/usr/bin/echo` 当脚本文件执行，报 `cannot execute binary file`、退出码 126。
  给 `-c` 或显式 `--entrypoint` 一切正常；父镜像与本镜像行为相同。
  配方的自检、`smoke.py`、`env/v0` 的 `command` 都已按此口径写。
- **基线工具的补丁归属不覆盖「底座自带 editable 树」**：见上「插件树的版本锚」。
- **基线工具的缓存目录**：工具默认把 repo 元数据缓存写到 `~/.cache/flagrt-baseline`。本机
  `~/.cache` 是指向一个不存在目标的符号链接，直接跑会在 `mkdir` 上失败；
  用 `FLAGRT_BASELINE_CACHE=<可写目录>` 指定缓存目录即可，不必改动那个链接。
- **`baked_packages` 的三个 wheel 与同批次其它腿为同一批文件**：校验值与
  `kunlun-operator-runtime/v3`、`cambricon-*/v2`、`thead-ppu-runtime/v3` 逐字相同。

## 产物登记时点

- `image.baseline.yaml` 与 `env/v0/env.baseline.yaml` 由基线工具生成，构建与启动核对通过后即为
  该版本的版本事实；镜像仓摘要在推送到镜像仓后才存在，当前未推送。
- 证据目录只新增不覆盖：固化形态冒烟落 `evidence/`，真卡验收落 `evidence/baked-<日期>/`。

<!-- changelog:
2026-12-27 首版建立：记录父镜像摘要核对、构建输入锁定清单与离线校验、基线导出必给 --image-ref、
构建期自检与固化形态冒烟的位置；「插件树的版本锚」一节如实记下工具表达不了的三点（无合成锚字段、
打完补丁工作区必然变脏且不消除、配方标签当前不被交叉核对而由构建期自检承担断言）；
本轮实测到的四个坑（py3.10 无 safe_path、entrypoint 不带 -c 的 126、补丁归属不覆盖底座 editable 树、
基线工具缓存目录）。
-->
