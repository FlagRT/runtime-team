# 镜像索引

> 本文件 = 全量历史版本归档（追加式，新增版本在对应表尾追加一行）：有哪些镜像、各自状态、归档目录在哪。
> 现行生效一页见 [`USAGE_MATRIX.md`](USAGE_MATRIX.md) / [`RELEASE_INDEX.yaml`](RELEASE_INDEX.yaml)，导航见 [`README.md`](README.md)。

---

# 昇腾 910C

## 版本线：FlagTree ascend3.5

**BAAI·FlagTree 官方指南**：FlagTree ascend 用户手册 <https://github.com/flagos-ai/FlagTree/wiki/User-manual-for-ascend>
（分 ascend3.5 / ascend3.2 两条线）。本目录归档的三个系列整套栈均落在 **ascend3.5** 线。其中
`ascend-infer-vllm`（现行推理腿）基于华为昇腾官方 vllm-ascend 镜像（v2 = 官方镜像 + 本组三组件固化派生）：版本纪元对齐 ascend3.5
（CANN 9.0.0 / Python 3.11 / torch 2.10.0 / vLLM 0.20.2），但**不是 FlagTree 构建物**。

| 轴 | 本组镜像 | ascend3.5 | ascend3.2 |
|---|---|---|---|
| CANN | 9.0.0 | 9.0.0 | 8.5.0 |
| Python | 3.11 | 3.11 | 3.11 |
| torch (910C) | 2.10.0 | 2.10.0 | 2.6.0 |
| triton | 3.5.0 | 3.5.x | 3.2.x |
| vLLM | 0.20.2 | 0.20.2 | — |

两个反复引起误读的点：

- `triton_ascend 3.2.1` 是**华为昇腾官方** Triton 插件 `triton-ascend` 的版本号，与 `triton` 是两个独立包
  （wheel 从 `quay.io/ascend/vllm-ascend:v0.20.2rc1-a3` 拷出，import 自报 `3.2.0`）。它不随 `triton` 或
  FlagTree 线号推进，**不代表 ascend3.2 线**。
- 全组通用 dev 底座（`VERSIONS.md` §2）是另一套东西，不用于原型结论性验证。日后若要在 ascend3.5
  镜像里引入 FlagTree 构建物，其 fork 须先从 `triton_v3.2.x` 切到 `triton_v3.5.x`。

## 版本索引

> v1 未按官方手册路径构建（推理腿直接用华为昇腾官方 `vllm-ascend`，训练腿为 BAAI 内部底座 + pip
> wheel 组合），v2 起按手册路径构建；详见 `PROCESS.md`。

**`ascend-operator-runtime` 系列**（昇腾工具链 + FlagOS 组件底座）

| 版本 | tag（image id） | repro_status | 目录 |
|---|---|---|---|
| v1 | `flagrt/ascend-operator-runtime:0.2.0-cann9.0-py311-torch2.10-arm64`（`d948410966b0`） | 🟢 functional-repro | `ascend-operator-runtime/v1/` |
| v2 | `flagrt/ascend-operator-runtime:1.0.0-flagtree3.5-cann9.0-py311-torch2.10-arm64` | 🟢 functional-repro（真机 2 卡） | `ascend-operator-runtime/v2/` |
| v3 | `flagrt/ascend-operator-runtime:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-arm64`（npu1-11 `62bcaae3f839`） | 🟡 partial-repro | [`ascend-operator-runtime/v3/`](ascend-operator-runtime/v3/README.md) |

**`ascend-operator-runtime-comm` 系列**（在上表基础上叠加 FlagCX 通信层）

| 版本 | tag（image id） | repro_status | 目录 |
|---|---|---|---|
| v1 | `flagrt/ascend-operator-runtime-comm:0.1.3-cann9.0-py311-torch2.10-flagcx0.13.0g55eb2ffp2-arm64`（`3b9e08f231d0`） | 🟢 functional-repro | `ascend-train-comm/v1/` |
| v2 | `flagrt/ascend-operator-runtime-comm:1.0.0-flagtree3.5-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-arm64` | 🟢 functional-repro（真机 2 卡 40/40） | `ascend-train-comm/v2/` |
| v3 | `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-arm64`（npu1-11 `e13a15d0d02b`） | 🟡 partial-repro | [`ascend-train-comm/v3/`](ascend-train-comm/v3/README.md) |
| v4 | `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`（910c-11 `9d3b597d60b6`） | 🟡 partial-repro | [固化镜像](ascend-train-comm/v4/README.md) |

> 训练腿发布物为 v4 固化镜像，现行运行环境为 [env/v0](ascend-train-comm/v4/env/v0/docker-compose.yml)。
> 已验范围、使用限制和获取方式见[训练腿发版说明](../../docs/基座发版说明-20261218-昇腾训练.md)。

**`ascend-infer-vllm` 系列**（华为昇腾官方镜像血统：v1 官方镜像，v2 官方镜像 + 本组三组件固化派生）

| 版本 | tag | repro_status | 目录 |
|---|---|---|---|
| v1 | `quay.io/ascend/vllm-ascend:v0.20.2rc1-a3`（`@sha256:5cf8a2b6…`） | 🟢 digest 锁定、已归档、已验证可拉；登记式基线（ADR-0007/0008）；`superseded_by: v2`（**非废弃**：仍是 v2 的父镜像层，可按 digest 拉取） | `ascend-infer-vllm/v1/` |
| v2 | `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`（910c-11 `69db39d9…`） | 🟡 partial-repro（固化形态冒烟通过；完整重建等价性待验证） | [`ascend-infer-vllm/v2/`](ascend-infer-vllm/v2/README.md) |

> 该系列为**现行推理腿**：v2 = 本组派生固化镜像（父镜像 = 华为官方 vllm-ascend，🟡），经离线包
> 与仓内配方分发；不携带训练腿限制 A-2~A-4 任何一条。起服务纪律（`unset VLLM_PLUGINS`、经
> `dev/device-context/prototype/scripts/serve_standard.sh`）见 [`../stack.lock.910c.v4.yaml`](../stack.lock.910c.v4.yaml)
> 的 `lock.infer` 与 `per_leg.infer`。`triton_ascend 3.2.1` wheel 取自父镜像（v1）。

---

# 昆仑芯 P800

## 版本线：FlagTree xpu3.6

**BAAI·FlagTree 官方指南**：FlagTree xpu 用户手册 <https://github.com/flagos-ai/FlagTree/wiki/User-manual-for-xpu>
（线号 xpu3.6，无多线分叉）。本条目显式 pin 在 `flagtree 0.6.1+xpu3.6`，不跟随手册当前最新版本——
memory、device-context 两个子方向已各自验证该组合可用，理由与实测证据见该版本 REBUILD.md。

## 版本索引

**`kunlun-operator-runtime` 系列**（昆仑芯工具链 + FlagGems 底座）

| 版本 | tag（image id） | repro_status | 目录 |
|---|---|---|---|
| v1 | `flagrt/kunlun-operator-runtime:1.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`（`466ee5c61793`） | 🟡 配方在手，未实机验证 | `kunlun-operator-runtime/v1/` |
| v2 | `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`（`cac5ddae5f62`） | 🟢 functional-repro（实机 docker build 重建 + 带卡自判定 `overall: PASS`） | `kunlun-operator-runtime/v2/` |
| v3 | `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64`（`c7f5fae79012`） | 🟡 partial-repro（**训练腿发布物**，本组派生：v2 底座 + 固化运行时三件） | [镜像说明](kunlun-operator-runtime/v3/README.md) · [发版说明](../../docs/基座发版说明-20261227-昆仑芯训练.md) · [env/v0](kunlun-operator-runtime/v3/env/v0/docker-compose.yml) |

> v1 2026-10-11 由 🟢 降为 🟡：归档镜像经查实是 `docker commit` 产物，不是其
> `Dockerfile.repro` 的构建产物，🟢 的定义（README §5）不成立；镜像本身可用，其运行时
> 验证结论（771 passed、训练 6/6、推理 PASSED）仍然成立。证据与影响见
> 依据见 `docs/裁定备忘-20261014-总组.md`。
> v2 用修正后的配方走正规 `docker build` 重建，组件集合与 pin 与 v1 完全相同，**从零重建用 v2**。
> v1 未接入环境基线机制（无 `image.baseline.yaml` 与 demo 运行环境目录）；v2 已接入
> （`kunlun-operator-runtime/v2/image.baseline.yaml` + `kunlun-operator-runtime/v2/demo/`）。
>
> v3 起为本组派生固化镜像（以 v2 为父镜像，三个运行时组件以发行 wheel 固化入镜像），
> 训练腿现行生效版本 = v3；v2 仍是 v3 的父镜像层，可按完整镜像 ID 核对与使用。
> 分发走仓内配方重建与离线包（见该目录 `ARCHIVE.md`）；两者均未推镜像仓，更上游的
> 厂商基座可按 Harbor digest 公开匿名拉取。
>
> **现行运行环境（昆仑芯训练腿）**：`kunlun-operator-runtime/v3/env/v0/` —— 环境层包为空
> （三组件已在镜像内），GEMM 编译修复经挂载补丁版 FlagGems + 编译组 compat 包显式 opt-in
> （ADR-0010）；K-1 编译维度已修、数值缺口 K-5 见发版说明。v2 的 `env/v1/` 与 `demo/` 为
> 冻结的历史运行环境记录，不再承担推荐用法。

---

**`kunlun-infer-vllm` 系列**（厂商 FlagRelease 发布镜像血统：v1 = 厂商镜像登记式基线，v2 = 厂商镜像 + 本组三组件与插件修复固化派生）

| 版本 | tag（image id） | repro_status | 目录 |
|---|---|---|---|
| v1 | `harbor.baai.ac.cn/flagrelease-public/kunlunxin001-gems5.0.0-treenone-triton3.0.0-cx0.13.0-plugin0.2.0-vllm0.20.2-cp310-pt29-x64-v5.0.21.43:tele4`（`@sha256:e180a0dd…`） | 🟢 厂商发布镜像（公开 Harbor，匿名可按 digest 拉取）；登记式基线（ADR-0007/0026）；`superseded_by: v2`（**非废弃**：仍是 v2 的父镜像层，可按 digest 拉取） | `kunlun-infer-vllm/v1/` |
| v2 | `flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64`（`672ec5d07df4`） | 🟡 partial-repro（**推理腿发布物**，本组派生：厂商发布镜像 + 固化运行时三件 + 一行池化分派修复） | [镜像说明](kunlun-infer-vllm/v2/README.md) · [发版说明](../../docs/基座发版说明-20261227-昆仑芯推理.md) · [env/v0](kunlun-infer-vllm/v2/env/v0/docker-compose.yml) |

> 本系列为**现行推理腿**（vLLM 服务化 + 显存池 KV connector 宿主栈）：选它而不选训练腿的判据在
> vLLM 这一项 —— 本血统的 `vllm` 0.20.2 自带 `simple_cpu_offload_connector`，训练腿内置的
> `vllm` 0.13.0 没有、import 链会断（ADR-0026 定档，选项 A）。
>
> v1 为登记式基线：镜像整体为厂商产物、无仓内配方、不可重建（设计边界），版本主锚 = Harbor
> digest `sha256:e180a0dd…`；2026-11-09 在 P800-A 真卡三件验证通过。
> v2 起为本组派生固化镜像（有仓内 `Dockerfile.repro` 与构建输入锁定清单），推理腿现行生效版本 = v2：
> 在同一厂商发布镜像之上固化设备上下文 0.5.0、FlagMemory 0.3.0、框架接入 0.4.0 三个发行 wheel
> （sha256 `ef24fd35…` / `38fa973f…` / `11bf3699…`），并把池化分派修复（总组阻塞号 B26）打进
> **镜像自带的那棵 `vllm-plugin-FL` 源码树**（不换仓 —— 那棵树带着厂商的昆仑芯后端支持提交）。
> **该插件树的版本锚两条合读**：厂商 commit `38e7dbc2…` + 我方补丁 sha256 `7dec461e…`。
> 分发走仓内配方重建与离线包（见该目录 `ARCHIVE.md`）；本层标签未推镜像仓，父镜像可按 Harbor
> digest 公开匿名拉取。
>
> **现行运行环境（昆仑芯推理腿）**：`kunlun-infer-vllm/v2/env/v0/` —— 零组件仓挂载（三组件与插件
> 修复都在镜像内，挂同名源树即构成遮蔽）、环境层包为空、映射全部 8 张卡的设备节点与控制节点、
> `network_mode: none` 且三个回环变量钉入、宿主模型目录只读挂入。v1 的 `env/v1/`（单卡授予 +
> 挂 FlagMemory 源树）保留为固化前基准与缺陷复现用环境，不再承担推荐用法。
>
> ⚠️ **本机读数陷阱**：设备节点名与 `xpu-smi` 监控索引不是同一套编号（映射见 [`TODO.md`](TODO.md) 待办 #26）。
> 按监控索引授 `CUDA_VISIBLE_DEVICES`（八卡全映射时容器内枚举顺序与监控索引一致）；写死
> `/dev/xpu<N>` 授卡会授到另一张卡上。

---

# 寒武纪 MLU590

## 版本线：FlagOS cambricon-neuware（无 FlagTree 线）

寒武纪在 **BAAI·FlagTree 官方手册中无条目**（无 cambricon 用户手册、无 flagtree 镜像线），
本芯片走 **FlagOS 官方运行时线**（`harbor.baai.ac.cn/flagos-runtime`，上游配方 `flagos-ai/build-infra`）。
镜像内的 `triton` 是**厂商 triton-mlu 变体**，不是 FlagTree 构建物 —— 勿按昇腾/昆仑芯的
flagtree 线号理解；其模块树在 `/opt/triton`，经镜像 `BASH_ENV` 在 shell 启动时才进 `PYTHONPATH`。

**档位由宿主驱动决定**（本芯片独有的选型第一判据）：FlagOS 寒武纪镜像按 NEUWARE 档位分线，
各档官方标注宿主驱动前置 —— `cambricon-neuware4.4.3` → 6.2.15；`cambricon-neuware4.7.2` → 6.5.48。
现行锁定取 4.7.2 档（两机宿主驱动与固件实测 v6.5.52），依据与实测见
`../stack.lock.cambricon.v2.yaml` 的 `device_registration.selection`；4.4.3 档为历史档，其条目留档备查。

## 版本索引

**`cambricon-mlu-runtime` 系列**（FlagOS 官方寒武纪运行时基座，登记式基线）

| 版本 | tag（image id） | repro_status | 目录 |
|---|---|---|---|
| v1 | `harbor.baai.ac.cn/flagos-runtime/flagos-runtime-cambricon-neuware4.4.3:2.2.0`（`e887e0ca4333`） | 🟢 FlagOS 官方镜像（公开 Harbor，匿名可按 digest 拉取） | `cambricon-mlu-runtime/v1/` |
| v2 | `flagrt/cambricon-mlu-runtime:2.3.0-neuware4.7.2-py312-torch2.11-torchmlu1.33.1-triton3.4.0mlu2.1.1-components-v2-x86_64`（`c96c30abca14`） | 🟡 partial-repro（**训练腿发布物**，本组派生：4.7.2 档官方基座 + 固化运行时三件） | [镜像说明](cambricon-mlu-runtime/v2/README.md) · [发版说明](../../docs/基座发版说明-20261227-寒武纪训练.md) · [env/v0](cambricon-mlu-runtime/v2/env/v0/docker-compose.yml) |

> 本系列为登记式基线（ADR-0007）：镜像整体为上游官方产物，无仓内 `Dockerfile.repro`、不可重建；
> 版本主锚 = Harbor digest `sha256:e55b420e…`，辅锚 = pip 版本号与镜像 Label 的上游配方 commit
> `827dc613…`。运行时镜像**不含 vLLM**，推理服务化用下方 `cambricon-infer-vllm` 系列（推理腿发布物）。
> v2 起为本组派生镜像（有仓内 `Dockerfile.repro` 与构建输入锁定清单），训练腿现行生效版本 = v2；
> 分发走离线包（见该目录 `ARCHIVE.md`）与仓内配方重建，父镜像可按 Harbor digest 公开匿名拉取。

**`cambricon-infer-vllm` 系列**（FlagOS 官方寒武纪推理应用镜像，推理腿发布物，登记式基线）

| 版本 | tag（image id） | repro_status | 目录 |
|---|---|---|---|
| v1 | `harbor.baai.ac.cn/flagos-app/vllm0.20.2-cambricon-neuware4.4.3:2.2.0-0.2.2`（`4f298aa57807`） | 🟢 FlagOS 官方镜像（公开 Harbor，匿名可按 digest 拉取；2026-10-24 serve_standard 口径验收 PASS） | `cambricon-infer-vllm/v1/` |
| v2 | `flagrt/cambricon-infer-vllm:2.3.0-0.3.0-neuware4.7.2-py312-vllm0.24.0-pluginfl0.3.0-torch2.11-torchmlu1.33.1-components-v2-x86_64`（`7a36b76811b2`） | 🟡 partial-repro（**推理腿发布物**，本组派生：4.7.2 档官方 vLLM 应用镜像 + 固化运行时三件；厂商推理插件沿用父镜像自带版本） | [镜像说明](cambricon-infer-vllm/v2/README.md) · [发版说明](../../docs/基座发版说明-20261227-寒武纪推理.md) · [env/v0](cambricon-infer-vllm/v2/env/v0/docker-compose.yml) |

> v1 为登记式基线（ADR-0007）：版本主锚 = Harbor digest `sha256:76a673a8…`；vllm 0.20.2+flagos +
> vllm-plugin-FL 0.2.2（寒武纪线必需）+ neuware4.4.3 栈。
> v2 起为本组派生镜像，推理腿现行生效版本 = v2：vllm 0.24.0+flagos + vllm-plugin-FL 0.3.0
> （寒武纪线必需，本组不固化、沿用父镜像自带版本）+ neuware4.7.2 栈，并固化运行时三件。
> 两版服务起停均走 serve_standard.sh（DC_BACKEND=cambricon，embed 形态）；v2 的就绪预算
> 按实测 360s 建议 ≥420s，v1 按实测 149.5s 建议 ≥300s。

---

---

# 平头哥 PPU

## 版本线：FlagTree ppu3.6

**BAAI·FlagTree 官方 PPU 线**（ppu3.6：PPU SDK v2.1.0 / Python 3.12 / torch 2.10.0 / vLLM 0.19.0+cu130）。
本系列四版：**v1 = 官方基座登记式**（未改一字节）；**v2 = 在 v1 之上加一层本组派生**（把服务化前置
`triton` 固化进镜像）；**v3 = 推理腿固化版本**（厂商 vLLM 0.24 系基座 + 本组固化层）；
**v4 = 训练腿固化版本**（v2 之上固化运行时三件）。与昇腾/昆仑芯的差别：本系列训练腿的血统锚在
上游 Harbor digest（厂商基座）、**单 wheel sha256**（v2 派生层）与三个发行 wheel 的 sha256（v4 固化层），
没有 FlagTree git commit 式构建。

## 版本索引

**`thead-ppu-runtime` 系列**（训练腿 = FlagTree 官方基座 + 本组派生层；推理腿 = 厂商 vLLM 0.24 系基座 + 本组固化层）

| 版本 | tag（image id） | repro_status | 目录 |
|---|---|---|---|
| v1 | `flagtree-ppu-py312-torch2.10.0-sdk2.1.0-cu130-ubuntu24.04:202607-3.6-base`（`@sha256:50a906e6…`） | 🟢 FlagTree 官方镜像（Harbor digest 锁定，登记式基线 ADR-0007）；`superseded_by: v2`（**非废弃**：仍是 v2 的基座层，可按 digest 拉取） | `thead-ppu-runtime/v1/` |
| v2 | `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-x86_64`（`1ba7ead15378`） | 🟢 functional-repro（实机 `docker build` 6 轮，**末轮产物即交付镜像**；全新容器 `TRITON_PPU_SMOKE_PASS` + `SERVE_STANDARD_PASS`；离线包三重核验） | [`thead-ppu-runtime/v2/`](thead-ppu-runtime/v2/README.md) |
| v3 | `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64`（`12186e4d1773`） | 🟢 functional-repro（**末轮产物即交付镜像**；固化形态冒烟 `overall: PASS`；13 段验收全部达标） | [`thead-ppu-runtime/v3/`](thead-ppu-runtime/v3/README.md) |
| v4 | `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64`（`4b323eb773e5`） | 🟡 partial-repro（**训练腿发布物**；末轮产物即交付镜像，配方内构建期自检随构建通过；固化形态冒烟 `overall: PASS`；真卡 13 段总判定通过；完整重建等价性未验证，限制条目 `P-6`） | [`thead-ppu-runtime/v4/`](thead-ppu-runtime/v4/README.md) |

> v2 解决的是一件会让整条腿不可用的事：官方基座**不含 `triton`**，而 vLLM 起服务前门控
> `find_spec("flash_attn") and find_spec("triton")` ⇒ 服务化腿必然起不来；此前靠手工 `docker cp`
> 从共享目录补三件、**容器重建即丢**。v2 用共享盘既有 flagtree wheel（sha256 `b57daff7…`，
> 一个 wheel 同时提供 `triton` + `flagtree`）经 `pip install --no-index --no-deps` 固化成一层，
> 做到「拉起镜像即可服务化」。派生层**只做加法**：不升级/降级基座任何包、不装本组运行时。
>
> 分发：本机构建、**未 push**（`RepoDigests` 为空）⇒ 走离线包（[`thead-ppu-runtime/v2/ARCHIVE.md`](thead-ppu-runtime/v2/ARCHIVE.md)）
> + 仓内配方重建，与训练腿镜像同口径。跨机 image id 不同属预期，版本锚 = `image.baseline.yaml` 的 `image.id` + wheel sha256。
> 离线包实测：17.15 GiB · sha256 `6ab0dfb9…` · `pigz -t` rc=0 · `docker load` 回读 image id 与发布物逐字相同。
>
> 流程状态：**训练腿生效版本 = v4，推理腿生效版本 = v3**
> （[`../stack.lock.thead-ppu.v2.yaml`](../stack.lock.thead-ppu.v2.yaml) 的 `lock.train` 与 `lock.infer`
> 分别指向这两版）。v2 为训练腿的父镜像层，非废弃。
>
> v3 是推理腿的固化版本：基座为厂商发布的 `flagrelease_ppu_vllm024_gems_540:1012`
> （vLLM 0.24.0、FlagGems 5.4.0、triton 3.5.0、torch 2.11.0+v0.1.0.ppu2.1.0.oe、transformers 5.19.0），
> 配方在其上固化设备上下文 0.5.0、FlagMemory 0.3.0、框架接入 0.4.0 三个发行 wheel
> （sha256 `ef24fd35…` / `38fa973f…` / `11bf3699…`），并以非可编辑安装替换 `vllm-plugin-FL`
> （提交 `b15ff43d…`，含池化输出类型判断修复）。三件组件在镜像内 `site-packages`，不经挂载；
> 向量模型服务化可用，无已知限制条目。
>
> 分发：本机构建、**未 push**（`RepoDigests` 为空）⇒ 仓内配方重建（`Dockerfile.repro` + `build.sh`，
> 输入锁定清单 [`thead-ppu-runtime/v3/assets/wheels.lock`](thead-ppu-runtime/v3/assets/wheels.lock)
> 逐项登记 SHA-256 与直链）。版本锚 = `image.baseline.yaml` 的 `image.id` + 各 wheel sha256。
>
> 运行环境 [`thead-ppu-runtime/v3/env/v0/`](thead-ppu-runtime/v3/env/v0/docker-compose.yml) 声明
> `NCCL_SOCKET_IFNAME=lo` 与 `VLLM_HOST_IP=127.0.0.1`，**适用范围为单机**；跨节点使用须另行
> 声明接口与监听地址。
>
> ⚠️ **两个会误判的版本标签**（2026-10-27 实测）：① `pip show triton` **无输出** —— `triton` 是
> flagtree wheel 内部的一段，没有独立 `dist-info`，用 `pip show`/`pip freeze` 判"装没装"会判成没装；
> ② `flagtree.__version__` 自报 **3.6.0**（跟随 triton 线号），而 pip 元数据是 **0.7.0+ppu.gite223f42c**。
> 版本锚一律用 pip 元数据 + wheel sha256，不用 `__version__`。

# 当前生效版本

> 2026-10-14 发版后口径。锁定声明见 [`../stack.lock.910c.v4.yaml`](../stack.lock.910c.v4.yaml)
> 与 [`../stack.lock.kunlunxin.v2.yaml`](../stack.lock.kunlunxin.v2.yaml)；平头哥 PPU 见
> [`../stack.lock.thead-ppu.v2.yaml`](../stack.lock.thead-ppu.v2.yaml)；寒武纪 MLU590 见
> [`../stack.lock.cambricon.v2.yaml`](../stack.lock.cambricon.v2.yaml)；限制清单、规避配置与
> 删除条件见 [`../../docs/基座发版说明-20261014.md`](../../docs/基座发版说明-20261014.md)。

| 芯片 | 系列 | 生效 tag | 目录 |
|---|---|---|---|
| 昇腾 910C | ascend-operator-runtime | `flagrt/ascend-operator-runtime:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-arm64`（**基座镜像：内部构建层，不对外发布**） | `ascend-operator-runtime/v3/` |
| 昇腾 910C（训练腿） | ascend-operator-runtime-comm | `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`（**训练腿发布物**，🟡） | [镜像说明](ascend-train-comm/v4/README.md) · [发版说明](../../docs/基座发版说明-20261218-昇腾训练.md) · [env/v0](ascend-train-comm/v4/env/v0/docker-compose.yml) |
| 昇腾 910C（推理腿） | ascend-infer-vllm | `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`（**推理腿发布物**，🟡，父镜像 = 华为官方 vllm-ascend） | [镜像说明](ascend-infer-vllm/v2/README.md) · [env/v0](ascend-infer-vllm/v2/env/v0/docker-compose.yml) |
| 昆仑芯 P800（训练腿） | kunlun-operator-runtime | `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64`（**训练腿发布物**，🟡，`c7f5fae7…`，父镜像 = 本组自构建底座 v2 `cac5ddae…`；内置 vllm 0.13.0 缺 simple_cpu_offload_connector，推理与 KV connector 场景见现行锁定声明的 `lock.infer`） | [镜像说明](kunlun-operator-runtime/v3/README.md) · [发版说明](../../docs/基座发版说明-20261227-昆仑芯训练.md) · [env/v0](kunlun-operator-runtime/v3/env/v0/docker-compose.yml) |
| 昆仑芯 P800（推理腿） | kunlun-infer-vllm | `flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64`（**推理腿发布物**，🟡，`672ec5d0…`，父镜像 = 厂商 FlagRelease 发布镜像 `@sha256:e180a0dd…`，公开可按摘要拉取；vllm 0.20.2 自带 simple_cpu_offload_connector，vLLM 服务化与 KV 缓存卸载场景用本腿） | [镜像说明](kunlun-infer-vllm/v2/README.md) · [发版说明](../../docs/基座发版说明-20261227-昆仑芯推理.md) · [env/v0](kunlun-infer-vllm/v2/env/v0/docker-compose.yml) |
| 平头哥 PPU（训练腿） | thead-ppu-runtime | `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64`（**训练腿发布物**，🟡，`4b323eb7…`，父镜像 = 本组自构建派生底座 v2 `1ba7ead1…`，两者均未推镜像仓、身份以完整 image id 核对；固化设备上下文 0.5.0、FlagMemory 0.3.0、框架接入 0.4.0 三件；分发 = 配方重建，离线包未产出见限制条目 `P-4`） | [镜像说明](thead-ppu-runtime/v4/README.md) · [发版说明](../../docs/基座发版说明-20261228-平头哥训练.md) · [env/v0](thead-ppu-runtime/v4/env/v0/docker-compose.yml) |
| 平头哥 PPU（推理腿） | thead-ppu-runtime | `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64`（**推理腿发布物**，🟢，`12186e4d…`，厂商 vLLM 0.24 系基座 + 固化运行时三件与 vllm-plugin-FL 池化修复；分发 = 配方重建） | [镜像说明](thead-ppu-runtime/v3/README.md) · [发版说明](../../docs/基座发版说明-20261222-平头哥推理.md) · [env/v0](thead-ppu-runtime/v3/env/v0/docker-compose.yml) |
| 寒武纪 MLU590（训练腿） | cambricon-mlu-runtime | `flagrt/cambricon-mlu-runtime:2.3.0-neuware4.7.2-py312-torch2.11-torchmlu1.33.1-triton3.4.0mlu2.1.1-components-v2-x86_64`（**训练腿发布物**，🟡，`c96c30ab…`，父镜像 = FlagOS 官方 4.7.2 档运行时基座；不含 vLLM） | [镜像说明](cambricon-mlu-runtime/v2/README.md) · [发版说明](../../docs/基座发版说明-20261227-寒武纪训练.md) · [env/v0](cambricon-mlu-runtime/v2/env/v0/docker-compose.yml) |
| 寒武纪 MLU590（推理腿） | cambricon-infer-vllm | `flagrt/cambricon-infer-vllm:2.3.0-0.3.0-neuware4.7.2-py312-vllm0.24.0-pluginfl0.3.0-torch2.11-torchmlu1.33.1-components-v2-x86_64`（**推理腿发布物**，🟡，`7a36b768…`，父镜像 = FlagOS 官方 4.7.2 档 vLLM 应用镜像） | [镜像说明](cambricon-infer-vllm/v2/README.md) · [发版说明](../../docs/基座发版说明-20261227-寒武纪推理.md) · [env/v0](cambricon-infer-vllm/v2/env/v0/docker-compose.yml) |

> 昇腾 910C **两腿分栈**：训练腿 = `ascend-train-comm` v4 固化镜像，推理腿 = `ascend-infer-vllm`
> v2 固化镜像（华为官方镜像 + 本组三组件固化派生）；使用方按腿选镜像，结论性验证须注明所在腿。
> 三条自建训练血统与推理镜像血统均已接入基线机制（推理 v1 为登记式，ADR-0007；v2 为本组配方基线）。
> 三条自建血统 v1/v2/v3 并存归档，v1/v2 供历史结论追溯。`kunlun-operator-runtime v1` 已
> `superseded_by: v2`，**不得用于从零重建**（其归档镜像是 `docker commit` 产物，见该目录
> `docs/裁定备忘-20261014-总组.md`）。
> 分发方式：组内镜像（训练腿与推理腿固化镜像）无 registry 要求，走离线包与仓内配方重建；
> 华为官方父镜像（推理 v1）可按 digest 公开拉取。

<!-- changelog: 2026-10-14 —— 本文件对齐 dev/stack.lock.910c.v4.yaml 口径（依据指挥台
<!-- changelog: 2026-10-27 —— 平头哥 PPU 新增 v2（在官方基座之上加一层派生，把服务化前置 triton 固化进镜像；
     官方基座不含 triton ⇒ vLLM 起服务必挂、此前靠手工 docker cp 且容器重建即丢）。新增「平头哥 PPU」一级节与
     版本索引表；v1 加 superseded_by: v2（非废弃，仍是 v2 基座层）；「当前生效版本」表按 stack.lock 口径写 v1 生效、
     v2 为候选（candidates 已登记，生效切换待总组裁定）。⚠️ 该「v2 已在用」仅指 device-context 方向运行容器。 -->
<!-- changelog: 2026-10-15 —— 新增平头哥 PPU 行：thead-ppu-runtime v1（FlagTree 官方基座，登记式基线 ADR-0007 同款，Harbor digest 锚），锁定声明 dev/stack.lock.thead-ppu.v1.yaml。 -->
     ADR-0004「推理腿切回官方 vllm-ascend」，取代 ADR-0003 §3.5）。修订点：
     ① 版本线节补明 ascend-infer-vllm 为版本纪元对齐 ascend3.5、非 FlagTree 构建物；
     ② ascend-infer-vllm 系列加表注，标为现行推理腿（官方镜像 / digest 锁定 / 🟢 / 不带 A 条目）；
     ③ 「当前生效版本」表新增昇腾 910C 推理腿行；ascend-operator-runtime-comm 行与
        ascend-train-comm 版本索引表注统一改为「训练腿发布物（🟡 带 4 条已知限制）」
        —— 单一发布物（推理+训练超集）的旧口径作废，对外发布物按腿两件；
     ④ 表下说明段删除「两腿收敛到同一基座 / 官方推理镜像降为历史血统」整句，改为两腿分栈现状；
        锁定声明指针 v3 → v4（v3 已标 LEGACY）；分发方式按腿分述。
     过程痕迹只留在本注释段，渲染后不可见。 -->

<!-- changelog: 2026-12-27 —— 寒武纪两腿换锁到 NEUWARE 4.7.2 档的本组派生固化镜像：
cambricon-mlu-runtime 系列追加 v2 行（训练腿发布物，c96c30ab…，🟡），cambricon-infer-vllm 系列
追加 v2 行（推理腿发布物，7a36b768…，🟡），「当前生效版本」段两行由 v1 改为 v2 并补发版说明与
env/v0 链接，寒武纪锁定声明指针改指 stack.lock.cambricon.v2.yaml，版本线小标题去掉 4.4.3 档号、
档位段按两机实测驱动 6.5.52 改写。依据指挥台 ADR-0044 与 ADR-0038。 -->

<!-- changelog: 2026-10-15 —— 新增寒武纪 MLU590 行与同名一级节：cambricon-mlu-runtime v1
（FlagOS 官方运行时基座，登记式基线 ADR-0007 同款，Harbor digest 锚），锁定声明
dev/stack.lock.cambricon.v1.yaml. -->

<!-- changelog: 2026-10-23
ADR-0008 落地：910C 两腿现行运行环境由 demo/ 改记 env/v1（demo/ 冻结为第 0 版验收记录）；
ascend-train-comm v3 行同步修正已知限制计数口径（A-1 已退出，A-2 按运行环境版本分述）。
-->

<!-- changelog: 2026-12-19 —— 推理腿换锁：ascend-infer-vllm 版本索引追加 v2 行（本组派生固化镜像，
     真卡验收两项样例已归档）；v1 行标 superseded_by: v2（非废弃，仍是 v2 父镜像层）。「当前生效版本」
     表推理腿行换 v2；系列表头、版本线句、表下两腿分栈与分发方式说明按现行口径同步。 -->

<!-- changelog: 2026-12-28 —— 昆仑芯 P800 推理腿换锁：新增 `kunlun-infer-vllm` 系列一节（此前本文件
     没有这个系列的版本索引表），含 v1（厂商发布镜像登记式基线，标 superseded_by: v2，非废弃）与 v2
     （本组派生固化镜像，🟡 partial-repro，推理腿发布物，672ec5d0…）两行，并写入现行运行环境 env/v0、
     插件树版本锚两条合读、设备节点名与监控索引不是同一套编号这条读数陷阱；「当前生效版本」表新增
     昆仑芯 P800（推理腿）一行。依据指挥台 ADR-0038 与 ADR-0026。 -->

<!-- changelog: 2026-12-27 —— 昆仑芯 P800 新增 v3（在本组自构建底座 v2 之上固化运行时三件的发行 wheel），
     版本索引表加 v3 行（🟡 partial-repro，训练腿发布物）、表注改写现行运行环境为 v3/env/v0；
     「当前生效版本」表昆仑芯行按腿标注并改指 v3，该段锁定声明指针由 kunlunxin.v1 改指 v2。 -->

<!-- changelog: 2026-12-28 —— 平头哥 PPU 训练腿换锁到 thead-ppu-runtime v4（本组 v2 派生底座 + 固化设备上下文 0.5.0、
     FlagMemory 0.3.0、框架接入 0.4.0，`4b323eb773e5`，🟡 partial-repro，训练腿发布物）：版本线描述由「本系列两版」
     改写为四版；版本索引表加 v4 行；流程状态改为训练腿 v4、推理腿 v3，锁定声明指针由 thead-ppu.v1 改指 v2；
     「当前生效版本」表平头哥一行按腿拆为训练腿与推理腿两行，各带镜像说明、发版说明与 env/v0 指针；该段锁定声明
     指针同步改指 v2。 -->
