# kunlun-infer-vllm v2

昆仑芯 P800（XPU）推理腿运行环境（vLLM 服务化 + KV connector 宿主栈），在厂商 FlagRelease 发布镜像
之上固化运行时三组件的发行 wheel 与一行插件修复。

## 用途与现状

- **镜像**：`flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64`
  完整镜像 ID 见 [`image.baseline.yaml`](image.baseline.yaml)（该文件由 `dev/lib/baseline.py export`
  生成，不手工编辑，是版本事实的唯一来源）。
- **父镜像**：厂商 FlagRelease 发布镜像，配方以**镜像仓摘要**固定（摘要见
  [`image.baseline.yaml`](image.baseline.yaml) 的 `base_image.digest`；`build.sh` 在构建前核对本机
  解析到的镜像确实带该摘要，不符即拒绝构建）。厂商产物不可重建，是设计边界不是缺陷。
  上一版同血统的登记式基线见 [`../v1/`](../v1/)。
- **本层固化内容**：
  1. 三个纯 Python 发行 wheel（`py3-none-any`），以 `--no-index --no-deps` 装入底座目标 env 解释器；
  2. 一行插件修复，施加在**底座自带的 vllm-plugin-FL 源码树**上（见下「插件修复」）。

  底座的 torch / xmlir / vllm / flag_gems / flagcx / triton 等资产原样保留，本层不改底座任何其它内容。

| 固化包 | 顶层模块 | 版本 | 发布轴 |
|---|---|---|---|
| `flagos-device-context` | `runtime` | 0.5.0 | 设备执行上下文 `runtime-v0.5.0` |
| `flagmemory` | `flagmemory` | 0.3.0 | 显存池管理器 `v0.3.0` |
| `flagrt-framework-adapter` | `flagrt_adapter` | 0.4.0 | 框架接入 `v0.4.0` |

版本锚为 `version` + `wheel.sha256` 双锚，由基线工具自配方与构建上下文自动产出；来源与校验值登记在
[`assets/wheels.lock`](assets/wheels.lock)（三字段：SHA-256、文件名、发布页直链）。

- **目标解释器**：`/root/miniconda/envs/python310_torch29_cuda/bin/python`（Python 3.10.18）。
  conda 多环境底座，`PATH` 上的 `python3` 是 miniconda base 的 3.13.11，不是目标 env。
  该解释器无 `PYTHONSAFEPATH` / `-P`（3.11 起才有），搜索路径收紧的等效办法见 [`smoke.py`](smoke.py) 文件头。
- **底座包面**（镜像内实读）：vllm 0.20.2+empty（含 `simple_cpu_offload_connector`）/
  torch 2.9.0+cu129 / transformers 4.57.6 / **triton 3.0.0+f69a5406**（通用 PyPI 版，tag 明示 treenone）/
  flag_gems 5.0.0 / xmlir 1.0.0.1 / flagcx 0.13.0 / vllm-plugin-fl 0.2.0+g38e7dbc。
  `vllm_kunlun` 不存在。
- **运行环境**：现行推荐 = [`env/v0/`](env/v0/)（镜像基线的 `image.env_current` 指向它）。
- **环境层包**：`env_packages: []`。三个组件已在镜像内，环境层不得以同名包或源码挂载覆盖
  （`dev/ENV-SPEC.md` §3.3 规则 1）。
- **容器调用形态**：镜像 `Entrypoint=["/bin/bash"]` 且**不带 `-c`** ⇒ 容器命令必须以 `-c` 开头，
  或显式覆盖 entrypoint；不给 `-c` 时 bash 把第一个参数当脚本文件执行，退出码 126。
  本目录的运行环境与冒烟脚本都已按此口径调用。
- **限制**：本腿未新建多段验收套件（差异作为限制如实登记）。

## 插件修复（固化内容之二）

- **缺陷**：总组阻塞号 **B26**（登记处：控制台仓 `state/anchors.yaml` 的 blockers 台账；case 包
  [`../../../issues/vllm-plugin-fl-pooling-dispatch/`](../../../issues/vllm-plugin-fl-pooling-dispatch/)；
  命名空间＝总组阻塞号）。一句话释义：我方 vLLM 插件在 `execute_model()` 里的输出类型判断漏判
  异步输出类型，在本芯片上跑 embedding/pooling 任务必崩。
- **修复内容**：`vllm_fl/worker/worker.py` 的那一处 `isinstance` 判断补入 `AsyncModelRunnerOutput`
  （该名字在文件头部已 import，不新增 import）。补丁文件
  [`assets/vllm-plugin-fl-pooling-dispatch.patch`](assets/vllm-plugin-fl-pooling-dispatch.patch)
  入库，其 sha256 由基线工具记在 `baked_resources`。
- **固化载体**：补丁施加在**底座自带的那棵插件树**（`/workspace/vllm-plugin-FL`，以可编辑方式安装，
  真实源码不在 site-packages），**不换成别的插件仓** —— 底座那棵树带着厂商的「支持昆仑芯后端」提交，
  换仓有丢昆仑芯支持的实在风险。
- **版本锚怎么读**：这棵树是底座自带的可编辑安装，基线工具按 `install: editable-in-image` 记
  `baked_repos.vllm_plugin_fl`，其 `commit` 是**厂商提交**；我方补丁记在 `baked_resources` 的补丁条目。
  **两条记录合起来才是这棵树的真实状态：厂商提交 + 我方补丁。** 工具没有把二者合进一个字段的表达
  方式，原因与读法见 [`REBUILD.md`](REBUILD.md)「插件树的版本锚」。
- **底座层里还自带** `worker.py.before_npu`、`worker.py.commit_bak` 两个备份文件（厂商侧手改残留，
  非本组留下），它们不在 import 路径上，本层不改动，其中那处判断仍是未修原文。

## 复现

```bash
# 仓根执行。构建输入按 assets/wheels.lock 取回并逐个校验；父镜像摘要在构建前核对。
bash dev/images/kunlun-infer-vllm/v2/build.sh                 # 构建
bash dev/images/kunlun-infer-vllm/v2/build.sh --prepare-only  # 只备齐构建输入
```

完整步骤（构建输入、构建、基线导出与核对、归档）见 [`REBUILD.md`](REBUILD.md)；
离线包的制作、校验与载入见 [`ARCHIVE.md`](ARCHIVE.md)。

### 启动运行环境

```bash
docker ps                       # 共享机礼貌：先看本机有哪些容器（不要动他人容器）
xpu-smi | head -45              # 挑 0% 利用率 / 0MiB 显存的空闲卡
FLAGRT_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh \
  dev/images/kunlun-infer-vllm/v2/env/v0 --strict
```

挂载口径与设备纪律见 [`env/v0/docker-compose.yml`](env/v0/docker-compose.yml) 文件头。

## 验证

```bash
IMAGE_DIR=dev/images/kunlun-infer-vllm/v2
ENV_DIR=$IMAGE_DIR/env/v0
IMAGE_REF=flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64

python3 dev/lib/baseline.py export --image "$IMAGE_DIR" --image-ref "$IMAGE_REF" \
    --env-current "$ENV_DIR"            # 本层自建标签无镜像仓摘要 ⇒ 显式给 --image-ref
python3 dev/lib/baseline.py check --image "$IMAGE_DIR"
python3 dev/images/kunlun-infer-vllm/v2/smoke.py      # 固化形态冒烟（无设备、无挂载）
```

- **构建期自检**（写在配方的同一条 `RUN` 里，断言不过即构建失败）：底座自带插件树的 `.git` HEAD
  等于本组登记的厂商提交；补丁已生效（那处判断已纳入异步输出类型、修复前原文已不存在、
  异步输出类型确已 import）；三个发行包的版本等于登记值且三个顶层模块都自镜像内 `site-packages`
  加载；底座关键包面版本未被本层改动。
- **固化形态冒烟** [`smoke.py`](smoke.py)：在无设备映射、无挂载、无网络的短期容器内，对三个固化包核
  发行包身份、版本面、加载位置落在镜像内 `site-packages`、`shadow_paths` 为空、发行包记录拥有该
  文件及其哈希；**另核插件补丁那一行的原文**。同样的检查在父镜像上跑一遍作对照（三个包在父镜像中
  查不到，插件那一行在父镜像中是未修原文）。结果落 [`evidence/summary.json`](evidence/summary.json)、
  加载证据落 `evidence/imports.json`、原始日志落 `evidence/smoke-log.txt`。
- **真卡验收**：已完成，原始读数见 [`evidence/baked-20261227/`](evidence/baked-20261227/) —— KV 卸载
  五判据固化前后各 5/5、池化修复功能级双向实证（本镜像未复现 / 父镜像复现）、真实 vLLM 服务端到端
  六段全过。固化前基准见 [`../v1/evidence/pre-baked-20261227/`](../v1/evidence/pre-baked-20261227/)。
  **四项读数落在三张不同物理卡上**（设备节点名与 `xpu-smi` 监控索引不是同一套编号，映射与影响面见
  [`../../TODO.md`](../../TODO.md) 待办 #26，卡身份证据见
  [`evidence/baked-20261227/card-identity/`](evidence/baked-20261227/card-identity/)）⇒ 按「同机不同卡」
  理解，定性见现行锁定声明限制条目 `K-14`；端到端那一段的历史读数还另在 P800-D 取得。
- **限制**：本腿命中 `K-3`、`K-12`~`K-17`，清单与解除条件见
  [发版说明](../../../../docs/基座发版说明-20261227-昆仑芯推理.md)。

<!-- changelog:
2026-12-27 首版建立（ADR-0038 §9.2 / §3.4 / §3.5 / §9.6）：以厂商 FlagRelease 发布镜像为父镜像
（digest 固定）固化三个纯 Python 发行 wheel（设备执行上下文 0.5.0 / FlagMemory 0.3.0 /
framework-adapter 0.4.0），外加 B26 的一行插件修复（打在底座自带插件树上，不换仓）；版本锚走基线
工具自动产出的 baked_packages（version + wheel.sha256）与 baked_resources（补丁 sha256），不走手工
登记路径；首发运行环境只设 env/v0，不建 demo/。v1 为同血统的登记式基线（无仓内配方）。
-->
