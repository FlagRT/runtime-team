# VERSIONS.md —— 物资起始清单与版本事实源

> 用途：**新成员起步 + 组级版本事实源**——只记仓库、设备层构成与公共环境变量；各芯片可复现的镜像 / venv 组合以对应子方向 README 为准。
> 定位：通用开发底座说明；基座镜像栈的版本事实以 [`dev/images`](dev/images/README.md) 两锚点（USAGE_MATRIX.md / RELEASE_INDEX.yaml）为准。
> 设备层 = 各芯片厂商设备插件（昇腾 `torch_npu`、昆仑芯厂商 CUDA 兼容 torch）；其上 FlagGems（算子）/ FlagCX（通信）/ vllm-plugin-FL（推理插件）/ vLLM。

## 0. 物资起始清单（一屏）

要准备的东西：

| # | 物资 | 数量 | 明细见 |
|---|---|---|---|
| 1 | 组织主干仓（FlagRT 组织下，成员直接 clone） | 7 个（6 子库 + runtime-team） | §1.1 |
| 2 | GitHub 账号（SSH key + 组织成员 write 权限） | 1 个 | §1.1 |
| 3 | 基础镜像 | 见 §2 | §2 |
| 4 | 运行组合（容器内，按芯片） | 见 §3 + 子方向 README | §3 |
| 5 | 公共环境变量（昇腾 910C） | `compose.base.yml` 注入 | §4 |
| 6 | 容器启动参数（子方向专属） | 见对应的 `dev/<子方向>/README.md` | 子方向目录 |

## 1. 开源代码仓（6 个；原 5 个 fork 基线于 2026-08-17 锁定）

> 原 5 个仓的基线 commit 与上游一致（见 §1 表格）；FlagPerf 同步上游用 `main`，团队协作开发在 `dev-1.0`。成员直接 clone FlagRT 组织仓，无需 fork。
> **注**：PyTorch-Plugin-FL 上游已改名 **Torch-FL**（2026-08-18 确认，旧名 301 重定向）；本地目录/容器路径沿用 PyTorch-Plugin-FL（clone 时指定目录名）。
> **FlagTree 版本线**：**BAAI·FlagTree 官方指南**（非华为）见 **FlagTree ascend 用户手册** <https://github.com/flagos-ai/FlagTree/wiki/User-manual-for-ascend>（分 ascend3.5 / ascend3.2）。本表 FlagTree 行的 `triton_v3.2.x` 是通用 dev 底座口径，与 910C 原型镜像所走的 ascend3.5 线是两套东西；两条线的对照、`triton_ascend` 版本号的常见误读、fork 分支切换的前置条件统一见 `dev/images/image_list.md`「版本线」节，此处不重复。

| 仓（fork 名） | 上游链接 | 基线 | 版本标识 | 角色 | 依赖（源码核实） |
|---|---|---|---|---|---|
| Torch-FL（本地目录 PyTorch-Plugin-FL） | github.com/flagos-ai/Torch-FL | main@caefaae | torch_fl 0.1.0 | 设备接入层参照实现（`csrc/runtime/`：设备句柄 / 显存池 allocator / Stream·Event 抽象） | torch 2.10 固定（setup.py TORCH_PIN `>=2.10,<2.11`）；Python≥3.8 |
| FlagCX | github.com/flagos-ai/FlagCX | main@0a747f6 | flagcx 0.13.0 | 多卡通信 + KV 传输 | torch（构建期自动检测，`TORCH_DEVICE_BACKEND_AUTOLOAD=0`）；源码构建需 make + git submodule（plugin/torch 为 torch 插件） |
| FlagGems | github.com/flagos-ai/FlagGems | master@c22f8eb | flag_gems 0.0.0（editable） | 多芯片 triton 算子库 | packaging≥26.0、PyYAML==6.0.1、sqlalchemy==2.0.48、numpy；昇腾组合 torch==2.10.0+cpu + torch_npu（厂商设备插件） |
| vllm-plugin-FL | github.com/flagos-ai/vllm-plugin-FL | main@db9afd6 | vllm-plugin-fl 0.0.0（editable） | 推理插件（KV Cache 挂载点、Platform 层） | 运行时 pyyaml；配套 vllm==0.20.2；Python 3.10~3.13；构建需 torch≥2.7.1 |
| FlagTree | github.com/flagos-ai/FlagTree | 分支 triton_v3.2.x | triton_ascend 3.2.1（import 报 3.2.0，已知差异） | 编译层（triton kernel 编译） | 构建 setuptools/wheel/cmake≥3.18/ninja≥1.11.1；triton_ascend 3.2.1 wheel 无 PyPI 发行，**从 vllm-ascend 镜像拷出**（cp311）。**原型口径与手册链接见上方 FlagTree 版本线注**及 `dev/images/image_list.md` |
| FlagPerf | github.com/flagos-ai/FlagPerf | main（上游同步）+ dev-1.0（团队开发，已发 Tag v0.3.1 / dev-1.0@a35bc331） | flagperf-inference 0.3.1 | AI 硬件评测与监控诊断 | FlagPerf 整体不固化进基座镜像（避免镜像过大且非运行必需）：核心监控诊断包 `flagperf-inference`（`flagprof`）为纯 Python 零强依赖发行 wheel（已随 Release `v0.3.1` 发布，制品锁 `dev/performance/package.lock.json`），在启动容器时安装或宿主机离线安装（见 `dev/performance/BAKE-REQUEST.md`）；`base/`、`operation/` 等基准套件按 `dev/performance/README.md` 运行 |

### 1.1 协同开发链接（FlagRT 组织主干）

> 协作模式（同仓分支 PR，GitHub Flow）：成员 clone FlagRT 组织仓（无需 fork）→ 本地分支（`<名字>/<功能>`）→ push 组织仓同名分支 → 同仓 PR；`dev-1.0` 为当前公共开发集成分支（宽松，日常合并），`main` 为稳定主线（唯一变更来源：fork sync + dev-1.0 验收 PR）；flagos-ai 上游由组织仓 Sync fork 统一同步，成员无需各自配置

| 仓 | 上游（只读参照） | 组织仓（共同开发主干） | 主干分支 |
|---|---|---|---|
| Torch-FL（本地目录 PyTorch-Plugin-FL） | github.com/flagos-ai/Torch-FL | github.com/FlagRT/Torch-FL | main + dev-1.0 |
| FlagCX | github.com/flagos-ai/FlagCX | github.com/FlagRT/FlagCX | main + dev-1.0 |
| FlagGems | github.com/flagos-ai/FlagGems | github.com/FlagRT/FlagGems | main + dev-1.0 |
| vllm-plugin-FL | github.com/flagos-ai/vllm-plugin-FL | github.com/FlagRT/vllm-plugin-FL | main + dev-1.0 |
| FlagTree | github.com/flagos-ai/FlagTree | github.com/FlagRT/FlagTree | triton_v3.2.x（与上游同步） |
| FlagPerf | github.com/flagos-ai/FlagPerf | github.com/FlagRT/FlagPerf | main + dev-1.0 |

## 2. 基础镜像

> 昇腾 910C 用途分两类：**开发 / 构建**（在容器内装 torch_npu + 编译 FlagCX / FlagGems 等）与**推理结论性测试**（直接用华为官方昇腾 vLLM 镜像自带栈）。昆仑芯 P800 一律在厂商官方发布镜像内做，tag 见 `dev/memory/README.md`。

| 用途 | 地址 | tag | 大小 | 获取方式 |
|---|---|---|---|---|
| 昇腾 910C 开发 / 构建（harbor 源） | harbor.baai.ac.cn/flagos-dev/pytorch-plugin-fl | manual-20260807-ascend-dev | 11.2GB | 私有 harbor，需 BAAI 账号 |
| 昇腾 910C 开发 / 构建（本地重建，`compose.base.yml` 默认） | flagos-dev/pytorch-plugin-fl | manual-20260807-ascend-dev-hostnet | 11.2GB | 2026-08-13 快照重建（同 commit）；CANN 9.0.0 + Python 3.12 + 昇腾工具链全套（通用昇腾 dev 底座，A 线在容器内装 torch_npu） |
| 昇腾 910C 推理结论性测试 | quay.io/ascend/vllm-ascend | v0.20.2rc1-a3 | 18GB | 华为官方，公开可直接 pull（本机现有 `nightly-main-a3`，tag 以实拉为准）；自带 torch_npu + vllm 0.20.2 + vllm_ascend；triton_ascend wheel 来源 |
| 平头哥 PPU 基座（现行锁定） | harbor.baai.ac.cn/flagtree/flagtree-ppu-py312-torch2.10.0-sdk2.1.0-cu130-ubuntu24.04 | 202607-3.6-base | 40.3GB | FlagTree 官方，公开 Harbor 按 digest 拉取（`@sha256:50a906e6…`）；自带 PPU SDK v2.1.0 + torch 2.10.0 + vllm 0.19.0+cu130；血统与锁定见 dev/images/thead-ppu-runtime/v1/ 与 dev/stack.lock.thead-ppu.v2.yaml |
| 寒武纪 MLU590 基座（现行锁定） | harbor.baai.ac.cn/flagos-runtime/flagos-runtime-cambricon-neuware4.4.3 | 2.2.0 | 2.5GB | FlagOS 官方，公开 Harbor 匿名按 digest 拉取（`@sha256:e55b420e…`）；自带 NEUWARE 4.4.3 + torch 2.7.1+cpu + torch_mlu 1.29.2 + triton 3.2.0+mlu1.7.2 + flag_gems 5.4.0rc2.post3，**不含 vLLM**；档位由宿主驱动决定（6.2.x 线 → 4.4.3 档）；血统与锁定见 dev/images/cambricon-mlu-runtime/v1/ 与 dev/stack.lock.cambricon.v1.yaml |

> **910C 原型阶段（2026-09 起）另有一套锁定镜像**，与本节的通用 dev 底座不同：训练腿 `flagrt/ascend-operator-runtime-comm:0.1.3-…`（candidate，torch_fl 例外线）、推理腿 `quay.io/ascend/vllm-ascend:v0.20.2rc1-a3`。血统与内置版本见 `dev/images/image_list.md`，锁定状态见 `dev/stack.lock.910c.*.yaml` 现行版本。本节 dev 底座不用于原型结论性验证。

> **本镜像 = 昇腾工具链底座**（非设备层交付物）：预装 torch_fl 0.1.0，但 A 线（厂商 torch_npu）不使用它——A 线在容器内自建 torch_npu venv，结论性测试改用华为昇腾官方镜像（见各子方向 README）。
> 镜像名 `pytorch-plugin-fl` 与 `compose.base.yml` 的 `/data_lib/PyTorch-Plugin-FL` 挂载均为 B 线（torch_fl，已冻结归档）血统残留，保留无害，勿据此误判底座绑定 B 线。
> harbor 源与本地重建副本为**同一镜像**（IMAGE ID 一致，均 11.2GB），换用 harbor 地址不改变任何栈行为。

## 3. 运行组合（容器内按芯片组装；权威 pin 在子方向 README）

**昇腾 910C**
- 推理结论性测试：`quay.io/ascend/vllm-ascend` 镜像自带 python 3.11 + torch 2.10.0+cpu + **torch_npu 2.10.0** + vllm 0.20.2 + vllm_ascend（device-context P0–P3 在此验证）
- 训练 / device-context / conformance / 通信：容器内装 **torch_npu 2.10.0** + FlagCX（`plugin/torch`）+ FlagGems（± vllm-plugin-FL）；具体镜像与 venv 组合以 `dev/device-context/README.md`、`dev/communication/README.md` 为准
- **候选血统（Route A 默认 + 训练/推理统一基座，v3）**：版本事实见 `dev/images/ascend-train-comm/v3/image.baseline.yaml`；运行环境 `dev/images/ascend-train-comm/v3/env/v2/`（`env/v1/` 为第 1 版、`demo/` 为冻结验收记录），用 `dev/lib/up.sh <env-dir> [--strict]` 启动（启动前核对基线）；机制见 `dev/ENV-SPEC.md`，构建与验证记录见 `dev/images/ascend-operator-runtime/v3/lock.yaml`、`dev/images/ascend-train-comm/v3/lock.yaml`

**昆仑芯 P800**（厂商官方发布镜像内）
- python 3.10 + 厂商 CUDA 兼容 torch 2.9 + vllm 0.13 + **vllm-plugin-FL** + FlagGems + FlagCX + triton 3.0.0；口径见 `dev/memory/README.md`
- **候选血统（flagtree xpu3.6 统一底座，v2）**：版本事实见 `dev/images/kunlun-operator-runtime/v2/image.baseline.yaml`；运行环境 `dev/images/kunlun-operator-runtime/v2/demo/`，用 `dev/lib/up.sh <env-dir> [--strict]` 启动（启动前核对基线）；机制见 `dev/ENV-SPEC.md`。v1 的归档镜像仍可用，但其 `repro_status` 2026-10-11 由 🟢 降为 🟡（归档镜像是 `docker commit` 产物，其 `Dockerfile.repro` 从未验证能重建它，见 `dev/images/kunlun-operator-runtime/v1/lock.yaml`）；**从零重建用 v2**。索引与状态见 `dev/images/image_list.md`

> `clone_all.sh` 会将 FlagPerf 源码收拢到 `/workspace/FlagPerf`；FlagPerf 整体不固化进上述基座镜像（避免镜像过大且非运行必需），核心监控诊断包 `flagperf-inference`（`flagprof`）提供纯 Python 零强依赖发行 wheel（`dev/performance/package.lock.json`），在启动容器时按需安装或宿主机离线安装，`base/`、`operation/` 基准套件按 `dev/performance/README.md` 独立运行。

## 4. 公共环境变量（昇腾 910C，由 `dev/compose.base.yml` 注入）

> 均为容器内路径约定：`/workspace` = `compose.base.yml` 相对路径 `../` 自动挂载的公共仓根。其他芯片的专属变量（如昆仑芯 `GEMS_VENDOR=kunlunxin` / `VLLM_PLUGINS=fl`）见对应子方向 compose。

- `GEMS_VENDOR=ascend`
- `TRITON_ENABLE_TASKQUEUE=false`
- `FLAGCX_PATH=/workspace/FlagCX/plugin/torch`
- `DO_NOT_TRACK=1`
- `HCCL_NPU_SOCKET_PORT_RANGE=16666,16676`（多进程 HCCL 必需，compose 已注入）

## 5. 变更记录

- 2026-12-29：§1 / §3 更新 `FlagPerf` 交付口径——经与基座管理员确认，FlagPerf 整体不再固化进基座镜像（避免镜像过大且非运行必需），`flagperf-inference 0.3.1` wheel 改为启动容器时按需安装（制品锁 `dev/performance/package.lock.json` `delivery_mode: container-startup-install`，安装说明见 `dev/performance/BAKE-REQUEST.md`）
- 2026-12-21：§1 / §3 更新 `FlagPerf` 发版与固化口径——同步 Tag `v0.3.1`（`dev-1.0@a35bc331`，`flagperf-inference 0.3.1` 稳定版 Release 已附可复现纯 Python wheel 与 sdist，制品锁 `dev/performance/package.lock.json` `published: true`，拟随下一版基座镜像固化），独立基准套件（`base/`、`operation/`）不入基座镜像
- 2026-12-16：§1 / §1.1 将 `FlagPerf` 协作分支由 `main` 对齐为 `main + dev-1.0`（同步 `dev/repos.yaml`），版本标识更新为 Tag `v0.3.0`（`dev-1.0@7ea7b031`，`flagperf-inference 0.3.0`）
- 2026-11-15：§3 昇腾 910C 候选血统 v3 运行环境指针改指 `env/v2/`（`env/v1/` 为第 1 版），与现行锁定声明同步；推理腿现行运行环境同步为 `dev/images/ascend-infer-vllm/v1/env/v2/`
- 2026-10-11：§3 昆仑芯 P800 增加候选血统指针（`dev/images/kunlun-operator-runtime/v2/` 的 `image.baseline.yaml` + `demo/`）；同步 v1 状态变化（`repro_status` 🟢 → 🟡，归档镜像为 `docker commit` 产物）。版本号与索引不在本文件重复，仍以 `dev/images/image_list.md` 和各 `image.baseline.yaml` 为准
- 2026-09-09：§2 加注——910C 原型阶段锁定镜像自成一套，索引见 `dev/images/image_list.md`，状态见 `dev/stack.lock.910c.v1.yaml`；本节通用 dev 底座不用于原型结论性验证。不新开 VERSIONS 版本文件（镜像索引归 `dev/images/image_list.md`）。
- 2026-09-03：§2 基础镜像加注——明确该镜像为「昇腾工具链底座」而非设备层交付物；`pytorch-plugin-fl` 名与 `/data_lib` 挂载为 B 线（已冻结）血统残留、保留无害；harbor 源与本地副本同一 IMAGE ID；大小订正 13.7GB→11.2GB。同步 `compose.base.yml` 顶部与 `/data_lib` 挂载注释
- 2026-09-03：§2/§3 按芯片口径整理——设备层以各芯片厂商设备插件为准（昇腾 torch_npu、昆仑芯厂商 torch），其上 FlagGems / FlagCX / vllm-plugin-FL / vLLM；各芯片镜像 / venv / 环境变量的权威 pin 归对应子方向 README
- 2026-09-02：新增 performance 性能评测协调入口；FlagPerf 正式代码仍由独立仓库维护，宿主入口、运行环境与验证边界见 `dev/performance/README.md`
- 2026-08-27：**公共配置对齐（组级）**——`DO_NOT_TRACK=1` 补注入 `compose.base.yml`（原"待补注入"）；子方向 compose 必须声明独立 `name:`（默认 project 取首个 -f 文件目录名 `dev`，会跨方向重建 `runtime-dev`）；`!override` 覆盖设备约束与昇腾 vLLM 通用坑写入根 README
- 2026-08-20：`clone_all.sh` 纳入 FlagPerf（FlagRT/FlagPerf，main）；同步更新仓库清单、目录约定、模板和 `.gitignore`
- 2026-08-18：上游 PyTorch-Plugin-FL 改名 **Torch-FL**（旧名 301 重定向）；组织仓/文档链接改用 Torch-FL，本地目录与容器路径沿用 PyTorch-Plugin-FL
- 2026-08-18：**WORKSPACE_HOST 机制删除**——`dev/compose.base.yml` 挂载改用相对路径 `../` 自动解析公共仓根（compose 相对路径按首个 -f 文件所在目录解析，已实测），`.env` 无需再填任何宿主路径
- 2026-08-18：**include 改为 -f 多文件合并**——compose v2 实测 include 不允许同名 service 覆盖（报 conflicts）；子方向启动命令改为 `docker compose -f ../compose.base.yml -f docker-compose.yml up -d`（后文件覆盖前文件）
