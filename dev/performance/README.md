# performance — 性能评测与诊断

最近更新：2026-12-21。总组通过 [STATUS](STATUS.md) 查看验收进度和当前阻塞。本目录维护性能方向的使用入口、环境和实测记录，生产代码由独立仓库 [FlagRT/FlagPerf](https://github.com/FlagRT/FlagPerf) 维护。

使用支持 `flagprof run` 的推理工作流，在一张昇腾芯片上验证正常请求、执行停滞、退出回执和诊断重放，可运行[单卡运行时诊断示例](docs/inference/runtime-diagnosis/README.md)。

## FlagPerf 生产进展

**P0 发行包与基座镜像固化就绪（2026-12-21）**：`FlagRT/FlagPerf` 已合入 [PR #23](https://github.com/FlagRT/FlagPerf/pull/23)（`dev-1.0@a35bc331`）并发布稳定版 Release [`v0.3.1`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.1)（`flagperf-inference 0.3.1`），正式收编训练外部观察适配器 `flagprof.training.ObservationSession` 并提供可复现纯 Python 通用 wheel（`785 KiB`，零强依赖，已在 `ascend-infer-vllm/v2` 与 `ascend-train-comm/v4` 通过断网固化形态冒烟）。基座镜像接入与宿主机离线安装见[制品锁](package.lock.json)、[基座固化接入清单](BAKE-REQUEST.md)、[固化冒烟脚本](tools/smoke_wheel.py)与[冒烟实测证据](evidence/wheel-smoke-0.3.1.json)。

**12 月 910C 阶段交付（第一批至第四批）**累计 **9/9 格全部完成验收**（F01–F06 推理全功能格 + B1/B2/O1 基础/工具链/算子全矩阵，B1 注明含 FlagCX 析构限制，101/101 项真机检查通过）：[第一批（F01 单卡推理 Profiling，固定 `2a4d0197`）](delivery/ascend910c-profile-r1/README.md)、[第二批（F02 Oracle 精度差分与 F03 运行时监控停滞诊断，锁定 Tag `v0.3.0` / `7ea7b031`）](delivery/ascend910c-oracle-diag-r2/README.md)、[第三批（F04 双卡通信分析、F05 设备资源遥测与 F06 组件对照算子重放，锁定 `dev-1.0@039ed9a6`、使用现行团队固化镜像 `ascend-infer-vllm/v2/env/v0` 与 `ascend-train-comm/v4/env/v0`）](delivery/ascend910c-comm-telemetry-replay-r3/README.md)、[第四批（B1 Base Benchmark、B2 宿主机非 root 厂商 Toolkit 与 O1 Operation 代表算子 + 52 算子全矩阵，锁定 `dev-1.0@840971be` PR #22 零 shim）](delivery/ascend910c-base-toolkit-op-r4/README.md)。先看[交付矩阵](delivery/MATRIX.md)，再按[样例索引](cases/README.md)一键复验；详细实测见 [F01 报告](cases/profile-ascend910c/REPORT.md)、[F02 报告](cases/oracle-ascend910c/REPORT.md)、[F03 报告](cases/runtime-diagnosis-ascend910c/REPORT.md)、[F04 报告](cases/comm-tp2-ascend910c/REPORT.md)、[F05 报告](cases/telemetry-ascend910c/REPORT.md)、[F06 报告](cases/components-replay-ascend910c/REPORT.md)、[B1 报告](cases/base-benchmark-ascend910c/REPORT.md)、[B2 报告](cases/toolkit-ascend910c/REPORT.md) 与 [O1 报告](cases/operation-ascend910c/REPORT.md)。

**跨厂商全模块适配（2026-12-17 同步）**：壁仞 BR166 全模块（Base/Toolkit/Operation/Training/Inference）已随 [PR #19](https://github.com/FlagRT/FlagPerf/pull/19) 合入 `dev-1.0`（合入提交 `2a4d01979`，分支 head `2d1a683d9`）；寒武纪 MLU590 全模块适配已提交 [PR #21](https://github.com/FlagRT/FlagPerf/pull/21)（head `56f8a6abf`，46 提交，CI 全绿、`mergeable=clean`），待评审合并。两家运行栈均为 candidate / `validated:false`，实测摘要见 [BR166 全模块实测结果](evidence/BR166-全模块实测结果-20261216.md)、[MLU590 全模块实测结果](evidence/MLU590-全模块实测结果-20261216.md)，使用入口见[适配说明](docs/BR166与MLU590全模块适配说明.md)。

### 11 月公共版快照

**11 月核验版本为 FlagPerf `dev-1.0@46450a2d`，推理包 `flagperf-inference` 版本为 0.2.0。** 对一个 Python 推理任务，`record` 在目标进程采集主机事件，厂商 profiler 记录设备活动。两侧数据封存导入 Store 后，可按请求、设备、模型层或通信调用查阅。精度比较复用固定输入和张量边界，结合算子重放检查差异从哪一层开始。[生产源码](https://github.com/FlagRT/FlagPerf/tree/46450a2dbe3618815faa0ff63460cee5104d6903/inference) · [使用指南](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/usage.md)

| 要解决的问题 | 公共分支已经交付 | 实测范围与入口 |
| --- | --- | --- |
| 芯片和算子的基础性能如何 | Base Benchmark、厂商 Toolkit、Operation 支持按设备和算子运行并保留正确性、路由和失败记录 | P800、PPU 的 Operation 各有 308 个适用组合。PPU 每种运行方式各有 299 项正确性通过、9 项失败。各镜像与 P800 分项结果见[实测索引](evidence/README.md)。 |
| 推理时间花在哪里 | NVIDIA、昇腾、P800、PPU 适配器将设备活动导入统一报告。单机 TP2 报告关联两个 rank，可比较计算、通信和请求窗口 | 登记的 HCCL、FlagCX、NCCL 三组各对齐 2,336 次模型通信。厂商证据的时钟精度和事件归属限制随报告保留。[P2 验收 D55](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/DECISIONS.md#d55) |
| 哪些推理负载已接入 | PR #14 合入模型适配，支持 embedding、rerank、CTR 固定输入和批量 A/A 复跑 | 两台同型 PPU 上主名册 22 行通过，另有 6 个扩展模型的分数指纹跨机逐位一致。P800 的 CTR 对照按架构记录差异。[模型清单与验证结果](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/thead-model-adaptation.md) |
| 精度差异从哪里出现 | 单卡或 TP2 组均可运行 Oracle 比对，从模型输出下钻到指定层和算子，用相同输入重放。支持 FlagTree 单卡、FlagCX 双卡的组件对照 | 11-10 用归档数据复算 1,589 对张量，11 组报告的 331 份结构化文件与原记录一致。P800 OneRec 单卡与 TP2 的第 14 个 token 仍有分歧。[组件复验](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/validation-components-20261110.md) · [P800 实测](evidence/P800-Inference-v2实测结果-20261105.md) |
| 任务停滞或显存异常时看什么 | PR #15 合入独立节点监控 `watch`、昇腾/NVIDIA 资源遥测、OOM、心跳、执行停滞与 TP2 同步通信超时诊断。可查看故障前后的任务阶段、资源曲线及原始事件 | 监控与在线诊断需显式启用。故障检测后可导出证据，自动任务重试、节点隔离与模型热加载仍待交付。[监控与诊断](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/monitoring.md) |
| 如何交付可复查的结果 | 可在 CPU 上导出固定形状 Qwen3-Embedding 的 FX/ONNX 图，生成离线 HTML、Markdown、两路或三路 Oracle 报告，并从保存的结果重绘 | 计算图携带导出条件，性能比较保留输入、计时窗口及可比性。[图导出](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/graph-export.md) · [报告指南](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/user-result-reports.md) |
| 如何比较多卡训练 | PR #16 于 11-25 合入三平台训练适配。DDP/FSDP2 按 rank 保留采集和报告，分列通信与计算，支持逐层精度对照与算子重放 | 双卡 rerank-0.6B 在 PPU、P800、910C 的三组跨平台配对各比较 87 行。11-24 回归为 PPU 392 通过、1 失败、1 跳过（TP2 镜像缺 libaio），P800 与 910C 各 391 通过、3 跳过。[三平台验证记录](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/docs/training/v2-validation.md) · [FlagScale 接入实例](docs/training/FlagScale使用FlagPerf最佳实践.md) |

### 从公共版本开始

在上述提交的 **FlagPerf 仓库根目录**执行以下命令即可查看采集参数，无需设备。运行实际任务时，在目标 Python 环境准备对应的厂商 SDK、模型和输入。0.2.0 默认完整采集使用 ext4，按该版本指南设置 Store、work 和 scratch。单卡从命令返回的 run 路径读取结果，双卡从 `group.json` 进入各 rank。[采集、校验与报告步骤](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/usage.md)

```bash
python3 -B -S inference/run.py record --help
```

### 11 月演进快照（已并入 12 月公共分支 `dev-1.0`）

> 下表保留 2026-11-25 研发演进记录。`0.3.0` 存储/报告优化、YAML 配置化工作流及多厂商遥测已随 PR #17–#19 合入 `FlagRT/FlagPerf dev-1.0`，并在上方 12 月阶段交付（F01–F03）中完成了 910C 锁定环境离线恢复与 28/28 Transformer 层设备归因复验。

| 历史代码状态（11-25 快照） | 变化 | 当时验证 |
| --- | --- | --- |
| 本地 `dev-zkm@c6b2939b`（已随 PR #17 并入 `dev-1.0`），推理包 0.3.0 | 采集和导入用 `--store` 选盘，工具在所选盘管理检查点与索引。完整采集默认源数据上限调至 4 GiB。报告可从概览下钻到原始行，也可重绘历史数据 | 用 12 份既有结果重绘，入口 HTML 总量从 8,479,464 B 降至 5,420,206 B（−36.1%）。CPU 回归 370 项，369 通过、1 跳过。开发工作区验收记录位于 `FlagPerf/inference/results/PLAN/report_update_plan/acceptance/README.md`。 |
| `c6b2939b` 上的配置化工作流原型（已随 PR #17 并入 `dev-1.0`） | `flagprof init` 生成配置，`flagprof run` 执行单任务、对照、图导出或批量运行，保存实际命令和报告 | 11-25 用 CPU DLRM 复跑和昇腾 Qwen3 单卡、TP2 做首用验证。单卡 BF16 两次相同输入的 31 个张量边界、239,616 个元素完全一致，换文本后 Oracle 标记不可比。实测使用宿主共享软件栈，记录位于 `FlagPerf/inference/results/blind-20261125-r1/report.md`。 |

11-25 首用实测记录的两项待处理问题（共享目录离线分析权限与项目调用→模型层归因）已在 12 月 910C 锁定环境阶段交付（F01/F02/F03）中通过临时目录隔离、完整归档恢复与 28/28 层设备关联核验闭环。

<a id="1-当前进展"></a>

## 1. 分项实测与历史交付

下表记录各轮次的版本、实测与当时的交付状态。9–10 月的 Inference V1–V4 与研发目录 `inference_v2` 分别保留原有命令和数据。11 月公共版入口见[生产进展](#flagperf-生产进展)。各厂商的原始验证批次见[实测索引](evidence/README.md)。

| 能力 | 当前状态 | 已验证范围 | 交付状态 |
| --- | --- | --- | --- |
| Base Benchmark | Ascend CANN 9/Torch-FL 适配和统一宿主入口已形成 | 保留原 Case 配置、warmup、计时和结果语义；现有实机证据以具体 Case、设备和报告为准，不外推为全 Case 稳定基线 | 已发布至 `FlagPerf/dev-zkm@3e7c558b`，未进入 `main` |
| Base Toolkit | 厂商工具执行、选卡、证据链和人类可读报告已形成 | MindCluster ToolBox、DMI、`npu-smi`、HCCL；测量、诊断、监控和健康状态独立记录 | 同上 |
| FlagCX P2P | 声明范围内已完成资格验证 | 单机双 rank、NPU6/NPU7、SIO/HCCS_SW、4/16/64/256 MiB；C0–C5 与 30-run compact formal 矩阵 | 公开内容已进入 `FlagPerf/dev-zkm`；不外推到反向、多机或长稳 |
| Operation 公开基线 | 52 Case 已接入厂商中立 CLI | 最新历史矩阵：308 个适用组合中 277 passed、24 blocked、5 failed、2 partial；420 个不适用项单列 | 公开基线来自 `FlagPerf/dev-zkm@8ded0d74`；V3 增量已随 2026-09-27 迁移进入 `FlagPerf/dev-zkm@1eba1052` |
| Operation V3 | 公共诊断、报告、进度、日常指标和可选 Profiling 已实现 | 代表算子硬件验证 + 锁定镜像离线回归；范围见下文 | diagnose、失败补采、日常指标、独立 profiling、进度与报告已于 2026-09-27 选择性公开迁移；研发仓演进至 `FlagPerf_advance/dev-zkm@76f1f733` |
| Inference 精度（单卡） | 向量精度工具已形成：off/on 差分、preview 策略、FX/ONNX 导出 | Qwen3-Embedding-0.6B、BF16、物理设备 0、12 条固定输入；28 候选 26 接受、2 排除；模型＋全部 28 层 360 组记录配对有效、异常 0 | V1 已随 2026-09-27 迁移公开；后续增量仅在 `FlagPerf_advance/dev-zkm` |
| Inference 性能（单卡 total） | 时延、吞吐、显存、传输与独立路由取证链路已实测 | 物理设备 1、每侧 270 批次、无执行失败；off 32.242 ms vs on 4010.026 ms/批（124.37 倍，观察值）；51/51 独立复核 | 同上 |
| Inference TP（性能/通信/精度） | 单机 TP=2 HCCL：全局窗口计时、通信归因、逐 rank 精度已实测 | 性能与通信为物理设备 2、4（218/218 复核、2016/2016 事件归因）；精度为物理设备 4、6（12,200 项独立校验） | 同上 |
| Inference 组件开关与层级性能（V1.4–V1.6） | FlagGems/FlagTree/FlagCX 显式 off/on/both、联合 preview、`performance --level layer`、报告筛选/portable/重分析、preview 续探与分组搜索已实现 | 三组件单轴实机对照（99 项离线＋9 项实机＋2,044 项复算）；层级性能 496,476 项一致性检查；首次完整 preview 墙时单卡 −53.8%/−54.5%、TP −55.4%（周转观察值，非推理加速） | V1.4/V1.5 随 09-27、层级性能与 preview 优化随 09-29 公开迁移至 `FlagPerf/dev-zkm@a5f26fe9` |
| Inference A100 参考（V2/V2.1） | `oracle` 精度参考包、`performance-baseline` 基线包生成与 `--oracle`/`--baseline` 只读导入比较、入口收敛与统一结果精简已实现 | Qwen3 BF16 单卡/TP=2：A100 模型级＋全部 28 层精度参考与同规模性能比较；CPU FP64 逐样本/层指标，倍率＝被测/A100；不设达标阈值 | 仅在 `FlagPerf_advance/dev-zkm`，未同步独立 FlagPerf |
| Inference 推荐模型（V3/V3.1） | DeepFM、DLRM（共享 RecommendationAdapter）与 OneRec-8B 有状态生成契约已接入 | DeepFM TP hidden 差分 max_abs≈5.59e-8；DLRM 398 项回归；OneRec 12 条 token 轨迹一致、每份 profile 2,304 AllReduce＋32 AllGather 全归因 | 同上 |
| Inference 监控旁路与成本优化（V4） | `TelemetryProvider`（A3/910C DCMI）默认秒级采集与 `monitor.html`；schema 4 比较核心包、`--dry-run`/`analyze`/`repack-reference` 离线恢复已实现 | Qwen3 TP=2 监控验收 895 次采集/29,117 条记录；小规模开销对照 +0.0658%（95% 上限 +0.69%）；OneRec 比较核心 18.78 GB→52.12 MB；2.62 GB trace 解析 165.70 s→111.91 s | 同上 |
| inference_v2 观测基座与 Writer（P0，已退出） | 与模型解耦的账本、官方 profiler 接入、原生归属、格式契约、`record`/`attach`/`inspect` 已形成；T9.5b Gate（D39）后 Writer 完成选型与生产接入（T9.5c/T9.6/T9.7），D33 方案 B 形成单进程生产候选，T9.8 完成真实推理闭环校准 | 退出矩阵 13 项全部满足；真实负载轻量记录约 70 条/s、扰动测不出，可感知成本在官方窗口导出与离线 prepare 而非 Writer；W7/W9 合成高负载项按 D45 处置为非阻塞、失败保留 | 2026-10-27 D45 批准 P0 退出、L-字段升至 `1.0`；研发快照演进至 `FlagPerf_advance/dev-zkm@35f94819`，本次仅同步进展、不构成代码发布，见 [§11](#inference-v2-progress) |
| inference_v2 项目探针与 profiling（P1，已退出） | dispatch/module/route/compile 项目探针、低开销档 `perf-lite`、回退清单与主机→设备桥接进入生产路径；报告口径经 T10.4（P1.1）修补 | R3 项目 linked 1,692 条；探针开/关输出逐值相等；FlagGems 命中清单与 v1 一致（23 函数、`route_table_mismatch=0`）；`perf-lite` 对基线吞吐比 1.0032 且输出字节全等；回退清单 28 键/99 行收窄为 5 个主表键并分列处理原因 | 2026-10-28 D49 批准 P1 退出；真机证据限 910C 单卡低负载场景，见 [§11](#inference-v2-progress) |
| inference_v2 精度差分（P4 首批） | 固定输入张量采集（schema 1.2）＋四面板 oracle 分析器：身份声明、块级误差、首个不同边界、算子 `introduced` 判定，误差行可按 sid 连接性能证据 | A100/910C-off/910C-on 三组块级 372/372 配对、首差异均为 `layers.0`，首个 `introduced` 分别为 `mean.dim` 与 `pow.Tensor_Scalar`；独立 NP 采集 82/82 连接；v2 同 venv 复现 v1 A100 参考 360/360 逐字节相等 | 2026-10-28 D50 批准并当天完成三任务；设计者复审提议 D51（含 T11.3/T12.1）待批准，见 [§11](#inference-v2-progress) |
| Base Benchmark（昆仑芯 P800） | 统一入口、设备绑定、正确性、监控与清理已接通 | 历史 114 run 测量与正确性通过；时长例外、健康与不稳定组分别保留 | [PR #1](https://github.com/FlagRT/FlagPerf/pull/1) 已合并；candidate / `validated:false`，[验收入口](evidence/README.md) |
| Base Toolkit（昆仑芯 P800） | 原生 XBLAS/XRE 测量与报告已接通 | 12 Case / 485 目标测量、监控、诊断通过；81 组稳定、20 组不稳定 | PR #1 已合并；性能未取得资格，[实测报告](evidence/P800-Toolkit实测结果-20261009.md) |
| Operation（昆仑芯 P800） | Docker/local、原生/FlagGems 双路径已接通 | 各尝试 308 适用组合；Docker 274 passed / 1 partial / 27 failed / 6 blocked；local 275 passed / 27 failed / 6 blocked | [PR #5](https://github.com/FlagRT/FlagPerf/pull/5) 已合并；计数器等缺口保留，[实测报告](evidence/P800-Operation实测结果-20261021.md) |
| Base Benchmark（平头哥 PPU） | 第三厂商 provider 与冻结验证已完成 | 17 组五次资格＋容量；资格限已测范围，16-rank 独占资格与 rank 上限审计未完成 | [PR #4](https://github.com/FlagRT/FlagPerf/pull/4) 已合并；不含 FP8，[验收入口](evidence/README.md) |
| Base Toolkit（平头哥 PPU） | 官方工具测量、监控、诊断与报告已接通 | 已登记 12/12 Case 通过；INT8 官方工具失败排除在外 | PR #4 已合并；candidate / `validated:false`，[实测报告](evidence/PPU-Toolkit实测结果-20261020.md) |
| Operation（平头哥 PPU） | Docker/local、原生/FlagGems 双路径已接通 | 各 299 项正确性通过、9 项失败；路由 290 passed / 9 partial；任务 299 partial / 9 failed | [PR #6](https://github.com/FlagRT/FlagPerf/pull/6) 已合并；失败未全部闭合，[实测报告](evidence/PPU-Operation实测结果-20261023.md) |
| Inference v2（昆仑芯 P800） | Qwen/OneRec 运行、采集、分析与报告已测 | 整合软件及历史产物复核未见新增回归；klx2 代表性单卡通过；klx1 模型搬运异常、整合版新 TP2 待补 | [PR #12](https://github.com/FlagRT/FlagPerf/pull/12) 已合并；OneRec 单卡/TP2 分歧保留，[实测报告](evidence/P800-Inference-v2实测结果-20261105.md) |
| Inference v2（平头哥 PPU） | Qwen 单卡/TP2、采集分析及归档恢复已测 | 两台同型主机核心链路可用；OneRec 未做设备端生成验证 | PR #12 已合并；性能未取得资格，[实测报告](evidence/PPU-Inference-v2实测结果-20261104.md) |
| 全模块适配（壁仞 BR166） | 五模块适配完成，PR #19 已合入 | Base FP32 43.89 / BF16 72.15 TFLOPS；Toolkit 8 卡正式口径 1230 目标（6 单卡 Case passed，P2P 带宽 825/840、时延 261/280，34 失败为环境瞬态）；Operation 51 算子 × FP32/BF16 矩阵；Training 单卡 4 种 CTR 架构 + classification complete（其余厂商缺口）+ 2/8 rank DDP；Inference 三类 target e2e | [PR #19](https://github.com/FlagRT/FlagPerf/pull/19) 已合并（`2a4d01979`）；candidate / `validated:false`，[实测报告](evidence/BR166-全模块实测结果-20261216.md) |
| 全模块适配（寒武纪 MLU590） | 五模块适配完成，PR #21 待评审 | Base FP32 62.12 / FP16 220.4 / BF16 228.13 TFLOPS；Toolkit 2 卡 150/150 + 8 卡 per-card 110/110 + P2P 1120/1120 全 passed；Operation smoke 96 partial + 8 n/a 零 failed、daily 1 条厂商精度边界、路由 kernel 级 passed；Training 五类零漂移；Inference 三类 within | [PR #21](https://github.com/FlagRT/FlagPerf/pull/21) 已提交（head `56f8a6abf`，CI 全绿）；candidate / `validated:false`，[实测报告](evidence/MLU590-全模块实测结果-20261216.md) |
| Training（FlagPerf 训练部分） | 训练执行协议、观察态采集与多卡画像链路已形成 | 三家芯片（Ascend / THead / Kunlunxin）实测；Top5 模型除多模态外覆盖；单卡 / 多卡 DDP / FSDP 实测；模型层 §5.5 四条全部实现并有实测 | 11-17 报告基于 `zhiyu/perf-train@3d2f8adf`，后续训练交付已随 [PR #16](https://github.com/FlagRT/FlagPerf/pull/16) 合入；交付报告与最佳实践见本目录 [FlagPerf训练适配完成报告.md](docs/training/FlagPerf训练适配完成报告.md)、[FlagScale使用FlagPerf最佳实践.md](docs/training/FlagScale使用FlagPerf最佳实践.md) |
| 两段 Demo 统一验收报告 | 未完成 | Operation/Base/Inference 是支撑能力；Inference 证据为 PyTorch/Transformers 路径与专用固定输入，不等于 vLLM 服务口径验收；训练吞吐与跨方向证据尚未统一收拢 | 对应战略文档 §3 第 5 条，仍为下一阶段交付 |

阅读历史结果时请区分**“研发目录已实现”“某组离线测试通过”“代表算子实机通过”“已发布到独立仓库”是四种不同状态。**
Operation V3 与 Inference V1–V1.6 已于 2026-09-27/29 选择性公开迁移（`FlagPerf/dev-zkm@a5f26fe9`）；截至 10-09，旧 Inference V2–V4（A100 参考、推荐模型、监控旁路、成本优化）仍仅在 `FlagPerf_advance/dev-zkm@76f1f733`；任何一者都不能仅凭提交存在被视为已发布能力，也不能替代两段 Demo 的最终验收。
Inference 的性能数字在采集期间存在同板卡外部负载，属于功能与测量链路验收，不是独占环境基线。
上文 V1–V4 指旧 `FlagPerf_advance/inference/` 的功能版本；新增目录 `inference_v2/` 是另一条观测基座主线，
不能与旧工具的“V2 A100 参考”混同。旧工具在替代条件满足前继续保留，研发快照与已公开迁移版本分别记录。
P800（昆仑芯）与 PPU（平头哥）2026-10 起的进展同样遵循上述四种状态区分：P800 Base 冻结与 Toolkit 全量通过不外推为 Operation 完整验收（`validated:false`）；PPU Base 冻结不含 16-rank 与 FP8，Toolkit 12/12 通过也不使 candidate runtime 晋级。P800 各轮设备占用与外部干扰分别记录，不把分轮补测合并表述为一次连续独占全量运行；结论以各报告的运行身份和边界为准。

### 1.1 Training 训练适配（2026-11）

11-17 的三平台交付报告与配套接入文档如下。

- [FlagPerf训练适配完成报告.md](docs/training/FlagPerf训练适配完成报告.md)：模型层 §5.5 四条需求的逐条完成情况与证据索引、三平台验证矩阵、九个关注模型的支持情况、已知限制；
- [FlagScale使用FlagPerf最佳实践.md](docs/training/FlagScale使用FlagPerf最佳实践.md)：接入方式（含在 FlagScale `train_retrieval.py` 的真实集成与补丁）、典型集成实例、每个功能的输出位置与解读方法、九个模型的使用说明。

该批次的训练实测记录如下。

- 完成 FlagPerf 训练部分的开发（五类训练任务、检查点与恢复、AMP、DDP、FSDP2，观察态采集与多卡画像链路）；
- 训练适配扩展到三家芯片（Ascend、THead、Kunlunxin），覆盖 Top5 模型（暂未覆盖多模态模型），完成单卡、多卡 DDP、FSDP 等多种训练方式的实测；
- 模型层 §5.5 四条需求全部实现并完成实测：通信与计算分列、按 rank 归集、等待与带宽区分、同并行度对比；
- 提供上述两份文档供模型层参考使用；运行证据（算子画像、通信记录、零漂移对照）随交付材料归档。

边界（详见完成报告）：Ascend 平台逐跑非确定，sha 级零漂移判据不适用；P800 设备内核事件受厂商 kineto 限制；DIEN 在 910C 因厂商算子仅支持 FP16 暂不可训；CLIP 多模态训练未覆盖。

## 2. Operation V2/V3 新进展

### 2.1 从一次运行到可复核结论

当前工具不是简单执行算子后打印耗时，而是把原任务、补充检查和事后阅读分开：

```text
run
 ├─ 正确性、路由和日常测量
 ├─ failed / partial 时按条件自动补采公共诊断
 └─ 封存 task/result/summary/artifacts → report

封存的单个任务
 └─ diagnose
     ├─ 默认：离线校验和整理已有证据，不启动 Docker/NPU
     └─ --replay：原输入/原镜像上的参考检查 + 一次原路径 probe
        └─ 写入独立 diagnosis-* 目录，不覆盖原结论
```

`run --diagnostics failures` 默认开启。数值失败补查保存输入、模块状态、CPU 参考和误差分布；仅路由 `partial`
时至多补采一次 CPU profiler 调用链；初始化、OOM、执行异常只整理已有证据，避免在设备状态不确定时重复执行。
`--diagnostics off` 只关闭附加检查，不关闭原正确性、路由、错误和健康门禁。

公共 `diagnose` 默认服务所有 Case/dtype/路径，而非只服务 MM。检查完成表示工具流程完成，不表示原算子通过；
CPU 调用链只是路径线索，不能证明设备 kernel，也不能把 `partial` 提升为 `passed`。当前入口不执行数学模式干预、
专项根因归因、自动修复、重试或节点隔离。

### 2.2 报告、实时进度与终端查询

- 运行报告按“本次结论 → 判断依据 → 异常与下一步 → 性能怎么读 → 输入/计时配置 → 证据附录”组织。
  只有 probe/measurement 正确性、目标路由、无测量回退和中位耗时同时满足时，数据才进入通过性能表；其余耗时标为仅供诊断。
- `run`、Profiling、自动失败补采和 `diagnose` 向 stderr 输出当前组合、阶段、已完成数、任务耗时和累计耗时；
  心跳不进入算子测量窗口，`completed` 表示执行结束数，不是通过数。
- `list` 保留默认完整 JSON，并增加 `--names-only` 和 `--case CASE` 两种 shell 友好查询；查询只读取 catalog，
  不初始化厂商、Docker、NPU 或 legacy SSH。
- `report` 只从封存证据重建 Markdown，不补跑缺失检查，也不修改原 JSON、哈希或状态。

### 2.3 日常指标和 Ascend Profiling

默认 `--workload daily --profiling off`。日常测量新增轮间统计、中位数置信区间、逻辑有效带宽和独立分配器显存窗口；
主指标仍是同步主机批次耗时除以调用次数后取轮次中位数，不是纯设备 kernel 时间。

`--profiling timeline|full` 使用独立复放，不污染日常计时。timeline 通过 CANN HostToDevice 关系把 MSTX 目标窗口关联到
设备任务；full 再分组采集 ArithmeticUtilization、PipeUtilization、Memory、MemoryL0、MemoryUB 和资源冲突计数器。
累计时间、并集时间和首尾跨度分别保存，不能互相替代，也不能用“主机时间减 kernel 累计时间”直接推断提交开销。

性能对比只支持同一次 `--oplib both` 中、共享输入和身份且双方完整门禁通过的 nativetorch/FlagGems 配对。
不支持跨运行拼接、历史基线自动比较或仅凭路径名称判断底层 kernel 不同。

## 3. Inference V1–V1.3 新进展（2026-09-16 → 09-23）

本周把旧 inference 的“任务评分＋性能混合”入口重建为面向 FlagGems 的推理精度与性能工具。模型为 Qwen3-Embedding-0.6B，
执行链路 PyTorch/Transformers → torch_npu → 原生/选择性 FlagGems；vLLM 镜像只提供底座，不参与被测模型执行。
三个提交依次为 `7449aab9`（V1 单卡精度）、`b86ee2c3`（V1.2 单卡性能＋TP）、`d49d3910`（V1.3 TP 精度），均在
`FlagPerf_advance/dev-zkm`。实现细节见 [inference README](../../FlagPerf_advance/inference/README.md) 与
[实现文档](../../FlagPerf_advance/inference/implementation_docs/implementation_1.md)。V1.4 以来的续作（组件开关、
层级性能、A100 参考、推荐模型、监控旁路与成本优化）见下文 §4。

### 3.1 向量精度工具（V1）

- 旧“任务评分”流程与全部旧模型、厂商编译器、SSH 编排整体归档至 `inference/legacy`（184 个文件，SHA256 manifest
  校验一致）；配置集中到 `config/default.yaml`；输入改为参考 x-benchmark 设计的 12 条固定文本；权重需自行下载，
  程序离线加载，不自动下载模型或数据。
- `accuracy` 以同设备原生输出（off）为参照，比较按已验证策略选择性启用 FlagGems 的输出（on）；off/on 复用同一份
  tokenized inputs、独立进程执行。指标覆盖模型级（pooled vector＋归一化 embedding）与层级（全部 28 个 Transformer
  block 或指定模块）的 MSE、MAE、最大绝对/相对误差、余弦相似度，保留逐样本与各指标最差样本；不设精度阈值，
  off 不是数学真值或 NVIDIA Oracle。
- `preview` 自动探测 FlagGems 候选：先跑原生基线并把实际 ATen 调用映射到候选函数，再按稳定顺序逐个加入、以全量
  输入试验；只有完成、输出有限且实际命中的候选被接受。单卡实测 28 个候选接受 26、确认排除 2（`cat`：Triton 编译
  日志后进程 -11；`expand`：不支持 `implicit` keyword 的 TypeError）、未知 0；最终组合复验全部命中。
- 单卡实机（物理设备 0、BF16、batch 4、形状 `[4,20]/[4,16]/[4,256]`）：模型＋全部 28 层共 360 组样本/边界记录
  配对有效、无非有限值；embedding MSE 约 `3.45e-7`、最低逐样本余弦约 `0.9996`。仅模型、指定层分项与 FX/ONNX
  CPU 导出（round-trip 逐元素一致、checker 通过）另见实现文档；36 项 CPU 合同测试通过。

### 3.2 单卡总级性能与 TP 通信归因（V1.2）

新增与 `accuracy` 分离的 `performance` 子命令（total level）和单机张量并行（TP）支持：

- **单卡总级性能**：主时延覆盖设备驻留输入 → 前向/pooling/归一化 → 设备同步，默认 5 轮预热、30 轮测量、3 组重复，
  off/on 交替先后、每重复新进程隔离注册状态。显存按权重 storage（约 1136.35 MiB）、加载增量、预热后基线、测量峰值
  分列；输入/输出拷贝独立计时，不进入主时延；路由取证在独立进程完成，不污染正式计时。物理设备 1 实测
  off 平均 `32.242 ms/批`、on `4010.026 ms/批`，on 约为 off 的 **124.37 倍**（124.061 vs 0.9975 样本/s）；每侧
  270 批次、无执行失败，51/51 项独立复核一致。这是当前镜像、策略和输入下的观察，不是 FlagGems 普遍性能结论；
  同板另一 chip 当时有外部评测负载，本轮为功能与测量链路验收。
- **单机 TP**：`config/tp.yaml` ＋ torchrun，每 rank 独立进程、HCCL 承载模型通信、Gloo 仅用于测试协调；全局批次
  窗口取 `max(end)-min(start)`，样本/token 不按 rank 翻倍。派生镜像 `20260923-tp` 仅追加 `accelerate==1.13.0`
  （父镜像 ID 与 wheel SHA256 校验、逐包比对确认唯一差异）；解决普通用户容器 HCCL `ra init failed[19]`
  （任务专用 UID/GID passwd/group 只读映射）。物理设备 2、4 实测 off `48.257 ms`、on `2214.774 ms`，
  主窗口累计比 **45.895**；218/218 封存数据复核、57 项单元测试通过。
- **通信归因**：正式计时不带 profiler，另起相同配置进程组用 `torch_npu.profiler` 采样；通过
  correlation/connection 链把模块标记 → `Enqueue/Dequeue@HcclAllreduce` → CANN node → 设备事件逐段关联。
  12 份 rank 采样共 **2016/2016** 次 collective 事件全部归因到 Attention/MLP 输出聚合（各 84 次、各约 64 MiB 逻辑
  payload/rank/采样）；链路统计只取 CANN 矩阵 total 视图，避免 HCCS/SDMA 重叠字段重复计数。诊断观察：on 的计算
  任务区间并集（约 6246–6260 ms）远大于 off（约 49–52 ms）而通信区间未相应增加，指向**优先检查 FlagGems 计算路径**；
  未定位具体算子，非根因确认。
- **数值交叉**：同一 tokenized archive 下单卡原生、TP off、TP on 两两 embedding 余弦均 ≥ `0.9996`，描述性差异、
  无阈值判定。

### 3.3 TP 逐 rank 精度与策略身份复验（V1.3）

- `accuracy` 接入 TP：逐 rank 将 off/on 的同名样本与边界配对计算指标，不跨 rank 拼接分片输出，不平均跨 rank 误差；
  单卡策略不能复用于 TP，TP preview 必须覆盖全部 rank。配置迁移为 `config/default.yaml`＋`config/tp.yaml` 覆盖式。
- 实机（物理设备 4、6，普通用户容器 `privileged=false`）：模型＋全部 28 层每 rank 30 个边界、360 条逐样本记录，
  配对有效、异常 0；embedding MSE 约 `2.658e-7`、最大绝对差约 `0.00396`、最低样本余弦约 `0.9996`。另完成仅模型、
  指定 3 个 block＋`layers.0.self_attn.q_proj` 分片（每 rank `[4,20,1024]`，验证本地分片边界）、off-only/on-only
  分项，共 5 组运行。
- 执行源码变化使旧 TP 策略身份失效；本轮以“历史选择作为候选、重跑完整原生基线＋选择组合复验”形成新策略：
  26 接受、0 新确认排除、2 未知（`cat`/`expand` 未在新身份重试，不继承旧排除结论），覆盖状态 `partial`。
  身份差异与复验来源封存于 `reuse-decision.json`，正式入口保持严格身份校验，无自动策略迁移。
- 设备排查：原定设备 2、4 在 prepare 报不可用，syscall 跟踪定位 `/dev/davinci2` 打开返回 EBUSY（另一容器占用）；
  改映射 4、6 后完整运行，rank 0→物理 4、rank 1→物理 6，结论封存于 `device-diagnosis.json`。
- 独立校验脚本只读封存张量重算全部 FP64 误差：5 组运行 **12,200 项校验全部通过**；70 项离线合同测试通过
  （覆盖配置目录迁移、逐 rank 配对、padding 排除、失败证据和报告合同）。

## 4. Inference V1.4–V4 新进展（2026-09-24 → 10-09）

自 V1.3 之后两周，Inference 从“单模型、同设备差分”扩展为“多模型、三组件、A100 跨厂商参考、带监控与成本约束的
比对工具链”。九个功能提交依次为 `8e0091ad`（V1.4 组件开关）、`51de6408`（V1.5 preview 续探）、`0f2acf5b`
（V1.6 preview 分组优化）、`9cc0a57a`/`7c56a5da`（V2/V2.1 A100 精度与性能）、`cb12fb16`（V3 公共契约与
DeepFM）、`7386948f`（V3.1 DLRM 与 OneRec）、`376bf09c`（V3.2 A100 收口与 profiler 优化）、`76f1f733`
（V4 监控旁路），另有 10-07/10-08 的离线成本优化交付，均在 `FlagPerf_advance/dev-zkm`。V1.4–V1.6 已随
09-27/29 公开迁移进入独立 FlagPerf（`a5f26fe9`）；V2–V4 尚未同步。实现细节见
[inference README](../../FlagPerf_advance/inference/README.md) 与[指标来源矩阵](../../FlagPerf_advance/inference/implementation_docs/metrics-source-matrix.md)。

### 4.1 组件开关、层级性能与 preview 效率（V1.4–V1.6，09-26 → 09-29）

- **三组件开关（V1.4）**：FlagGems/FlagTree/FlagCX 显式 `off/on/both`（默认全 off、一次最多一个 both）。FlagTree
  通过新进程实际 triton 导入切换；FlagCX 切换模型通信组、Gloo 保留为测试协调组。联合 preview 各环境探测后取共同
  include 集合并逐侧、逐 rank 完整复验，避免不同算子覆盖混入比较。验收：83 项离线＋三组件单轴实机对照；使用体验
  增量（结果解释层、逐环境策略覆盖、形状/repeat 对照）另完成 99 项离线、9 项实机、2,044 项独立复算。
- **执行身份拆分与续探（V1.5）**：策略升为 schema 3，`identity_key`（执行身份）与 `analysis_key`（纯分析源码）
  分离，完整源码快照防止运行期间修改后发布新 verified 策略；`preview --resume-from --budget-seconds` 复用封存
  进度，恢复顺序含旧接受集合完整复验，未完成复验不发布策略。144 项离线回归、实机窗口 118.56 分钟。
- **层级性能**：`performance --level layer` 在完整模型内观察全部 28 个 block 或指定模块——层级 Event 计时、硬件
  profiler、分组显存分别执行，证据按相同输入、组件状态、repeat、batch 和 rank 关联。报告分摘要/逐层索引/完整明细
  三层，支持 `report --layers/--ranks/--shapes/--portable/--reanalyze`。179 项离线回归＋12,920 项视图核验；
  单卡 FlagGems 封存短测整体 on/off 比 86.89、TP 29.59 作为观察直接呈现并提供逐层追查入口。
- **preview 效率（V1.6）**：默认轻量证据（成功试验输出 tensor 约 4.09 GB → 0，全层有限值检查保留）、同 worker
  编译器身份复用、续探导入封存 Triton 缓存组（同源续探 876.90 s → 475.01 s，−45.8%）；新增分组搜索（最多 8 个
  候选原子接受、失败二分定位）与自适应预算。实机对照：首次完整 preview 墙时单卡 −53.8%/−54.5%、TP −55.4%；
  242 项离线回归＋4,962 项独立证据核验。这些是**搜索周转收益**，不是模型推理加速。

### 4.2 A100 参考与同规模离线比较（V2/V2.1，09-29 → 09-30）

- **精度参考（oracle）**：A100 原生 BF16 参考包保存固定 token/mask/批次、完整原 dtype 输出、模型摘要、环境与
  源码，逐文件 SHA256 校验后长期复用；`accuracy --oracle` 只读导入，新增 `oracle-comparison.json` 沿用 CPU
  FP64 逐样本/层指标；TP 仅接受完整 block/pooled/embedding，各 rank 分别比较、不拼接分片。
- **性能基线（performance-baseline）**：A100 单卡/TP=2 总级＋全部 28 层性能包，包含多次独立测量；`--baseline`
  同规模比较，倍率＝被测/A100；NCCL kernel 与 CANN collective elapsed 不混算时间倍率，不新增业务达标阈值。
- **入口收敛与结果精简（V2.1）**：A100 入口收敛为 `run_inference.py oracle` 与 `performance-baseline`；所有
  普通 accuracy/performance 默认在成功后清理本次原始输出（保留指标、日志、配置与来源），失败/partial/显式 keep
  保留完整现场，中断记为 `cleanup_partial`。
- 这是 **Oracle—Device 逐层差分链路的第一段落地**：A100 参考可复用、可被 910C 离线比较；但比较无阈值，误差
  传播与唯一根因归因仍未闭环。

### 4.3 推荐模型接入（V3/V3.1，10-01 → 10-05）

- **公共契约**：ModelAdapter 必需方法/能力检查、统一 LoadedModel/DeviceSession；参考包升为 schema 2，离线读取
  使用封存 workload 的边界与样本轴，不需要加载模型实现。
- **DeepFM（10-01 接入、10-04 TP＋hidden 差分）**：FP32、封存 421,452 参数、128 离散样本；默认差分对象改为
  MLP 最后隐藏块 `hidden[B,400]`（probability 显式开启）；TP=2 embedding 按特征维 AllGather＋4 个 Linear
  输入列 AllReduce；单卡→TP hidden max_abs 5.59e-8；384 项 CPU 回归＋17 项 Ascend 运行。
- **OneRec-8B（10-02）**：有状态生成契约——ExecutionSession/ExecutionStep、精度遵守 EOS 并截到首次 emitted
  token 分歧、性能分 prefill/decode/生成吞吐与独立 KV/allocator 测量。378 项 CPU 回归＋22 项实机主运行；
  12 条 token 轨迹与原生一致；每份通信 profile 完整归因 2,304 次 AllReduce＋32 次 AllGather。
- **DLRM（10-04）**：EmbeddingBag/dot/cat interaction、每字段变长 ID 袋；与 DeepFM 共享 RecommendationAdapter
  的封存加载/输出/参考/吞吐契约。398 项 CPU 回归；27 项主流程 26 completed、1 partial（TP FlagTree 在线
  profiler trace 截断，副本重导出后 12 份 profile 完整解析、每份 124/124 通信归因，原始 partial 保留）。
- 边界：合成资产验证的是测试工具，不评价真实 CTR/AUC、业务评分或稳定收益。

### 4.4 大 trace 分析、诊断语义与 A100 收口（10-05 → 10-06）

- **CUDA/Ascend 大 trace 分析与恢复**：按主机线程的区间树、作业内共享层归因与 NCCL 上下文，CUDA 分析放入默认
  900 秒独立子进程（`--analysis-timeout-seconds`）；超时/异常保留原始采集与既有计时、分析标记 partial。OneRec
  A100 single/TP2 消费队列按此恢复。
- **诊断语义更新**：零范数余弦、零参考 RMS 的归一化 RMSE 归入 `undefined_metrics`（6 条旧异常更正，绝对误差为
  零），真正 NaN/Inf、shape、空输出仍保留异常语义；性能报告新增独立重复 CV（阈值 0.10）与单次尖峰筛查（比值 5），
  需复查时保留完整现场、不改变执行状态、不剔除尖峰。
- **A100 验收收口**：已完成运行只读复核，原始证据与新视图分别归档。

### 4.5 统一监控旁路（V4，10-06 → 10-07）

- **机制**：`performance` 默认启动独立 collector，模型适配器不增加监控代码；厂商通过 `TelemetryProvider` 提供
  能力（首个实现 A3/910C DCMI＋CLI 降级）。默认每秒采集原生引擎/HBM 带宽活跃度、HBM 容量、共享功率域、频率/温度
  及 worker CPU/RSS；阶段事件关联加载/预热/测量/profiler，生成可离线筛选的 `monitor.html`。`--monitor off`
  关闭、`--monitor-interval-ms` 调间隔；监控状态独立于性能执行/分析状态。
- **实机验收**：Qwen3 TP=2（FlagTree/FlagCX on、FlagGems off/on 各一 repeat）执行/分析/监控均 completed；
  895 次采集、29,117 条记录；360 条逐 rank batch 时间戳与 latency 一致；profiler 冲突利用率保守屏蔽、短阶段
  样本不足保留 partial。
- **小规模开销对照（10-07）**：单卡、三组件全 off、默认 1000 ms 采集，6 组交替 on/off 共 1,080 个正式 batch；
  配对几何平均时延增幅 +0.0658%、单侧 95% t 上限 +0.6888%，通过本场景“平均增幅不超过 1%”判据。不外推 TP=2、
  其他负载或长期稳定性。

### 4.6 比对全流程成本优化与设备续验（10-07 → 10-09）

- **schema 4 存储与离线恢复**：比较核心包与摘要绑定的独立证据附件分离；OneRec single/TP2 比较核心从 18.78/
  72.80 GB 降至约 52.12/112.75 MB（完整附件 17.40/43.82 GB 保留诊断现场）。新入口：`--dry-run` 成本预检
  （不启动设备、输出 estimated 而非 verified）、`analyze` 离线恢复（检查点复用、失败不发布伪完成目录）、
  `repack-reference` 旧包迁移（schema 1–3 只读兼容）。475 项 CPU 回归、15 个旧 A100 包迁移等价检查、8 个正式
  消费任务离线复核通过。
- **10-08 耗时修正**：CUDA 在内存预算允许时整批解码＋直接索引（不足回退 SQLite）、worker 暂停循环 GC、确定性
  gzip level 1；OneRec 同一 2.62 GB trace 解析 165.70 s → 111.91 s（−32.5%），层归因与通信逐字段一致；
  482 项 CPU 回归。为热缓存共享主机单次观察，不外推稳定收益。
- **Ascend 续验（10-08）**：完成 21 个展开任务——DeepFM/DLRM/OneRec 原生单卡/TP2 精度＋层级性能 12 项、DeepFM
  FlagGems 单卡/TP2 新 preview 与 off/on 6 项、FlagTree 单卡 3 项；16,458 项交付检查＋695,910 项原始 trace
  核对通过。Qwen 原共享权重发现非有限值，健康副本按历史摘要恢复至独立输出目录，未改共享原文件。
- **10-09 续验**：Qwen 单卡/TP2 精度与性能 4 项复验通过（275/248/406/323 项交付检查＋3,259/13,133 项层级
  复核）；DeepFM FlagTree TP2 层级性能复核通过（2,125 项），联合 preview 存在候选组失败记录；进度快照状态为
  in_progress。
- **待资源**：DeepFM FlagTree/FlagCX TP2 剩余项与 A100 12 项设备短测。开跑前 A100 SSH 拒绝连接、本地 16 个
  Ascend 芯片被现有服务占用，按约定明确推迟、未停止他人服务；待补矩阵单独保存。

## 5. 验证结论与边界

### 5.1 52 Case 历史矩阵

- 52/52 个 Case 至少有一个输入类型和注册路径实测通过；这不表示完整矩阵全部通过。
- 最新历史汇总为 308 个适用组合：277 passed、24 blocked、5 failed、2 partial；另有 420 个类型组合不适用。
- 相比上一版的 277 passed、18 blocked、11 failed、2 partial，有 6 个 SPLIT_K/标量 mul 组合从 failed 改为 blocked。
  这是依赖错误分类更准确，不是底层执行能力提升或 kernel 修复。
- FP32 数值失败仍集中在 nativetorch 的 `addmm`、`bmm`、`linear`、`mm`、`mv`；当前证据不能确认唯一根因，
  也没有为得到通过结果而放宽原阈值。
- Torch-FL 注册缺口、FlagGems 注册/RNG/重载问题及 Triton `SPLIT_K` 问题继续保留原始错误；测试层不以 CPU 回退或自动切换路径伪装通过。

### 5.2 Operation V3 验证

- 性能与 Profiling 验收在标准 0.2.0 CANN 9 镜像、逻辑 Device14 上覆盖 abs 双路径 daily/full、
  mm/relu 双路径 FP16 timeline 和默认 daily/off/native；相关 99 项回归通过。该范围不是全部 52 Case 的新增硬件验收。
- 当前完整 Operation 文档记录的最终离线回归为 134 项通过，覆盖公共诊断、报告、进度、异常/中断和历史兼容；
  测试使用只读代码、无网络、未映射 NPU，因此只证明工具机制，不证明设备执行。
- 公共诊断曾对历史失败、blocked、partial、随机/离散输出及缺证据任务做离线检查；尚未新增公共 replay 的 NPU、
  多服务器或第二厂商验收。
- 最新报告样例中的合成成功不是硬件结果；历史失败副本和离线诊断只用于检查表达、链接、确定性和兼容性。

### 5.3 Inference V1–V1.3 验证

- 实机范围：单卡（设备 0 精度、设备 1 性能，镜像 `flagperf/inference-ascend:20260922`）与 TP=2（设备 2、4
  性能/通信；设备 4、6 精度，镜像 `20260923-tp`），均为 Qwen3-Embedding-0.6B、BF16、12 条固定输入、batch 4、
  三个形状。TP=4/8、其他模型/dtype/输入、NVIDIA 均无实机证据（NVIDIA 路径只有接口合同测试）。
- 性能数字是观察值不是基线：单卡 on/off 主窗口比 124.37、TP 比 45.895。on 变慢未归因到具体算子（需算子级
  profiling）；调用级路由取证（26 函数全部命中、单卡策略原生占比 35.437%）是 Python 调用证据，
  不是硬件 kernel fallback 率或耗时占比。
- 精度数字是描述性差异：单卡与 TP 的 embedding MSE 在 `e-7` 量级、最低样本余弦 ≥ `0.9996`、异常 0；
  off 是同设备原生参照，不是绝对正确性 Oracle，也不设达标阈值。
- 独立复核：单卡性能 51/51、TP 性能 218/218、TP 精度 12,200/12,200；离线合同测试随版本从 36 项演进到 70 项，
  只证明工具机制，不证明设备执行。
- 环境边界：单卡性能测量时同板另一 chip 有外部评测；TP 运行中被测设备无其他进程但不证明整机隔离。HCCL 通信
  归因适配的是锁定镜像、当前 trace 格式；通信 elapsed/wait/synchronization 字段不可相加、不可当通信占比除以主窗口。

### 5.4 Inference V1.4–V4 验证边界

- 实机范围仍限 Qwen3-Embedding-0.6B、DeepFM、DLRM、OneRec-8B 的固定/封存输入与单卡、TP=2；TP=4/8、其他
  dtype/输入、第三厂商无实机证据。A100 侧仅生成参考/基线包，不在 A100 上运行被测组件路径。
- A100 参考包锁定模型内容、输入与数值语义；oracle/baseline 比较无达标阈值，跨服务器独立重复不配对，NCCL kernel
  与 CANN collective elapsed 不混算倍率。
- preview 轻量证据/缓存续探/分组搜索是**搜索周转收益**，不是模型推理加速；组内成员共享一次组合证据，接受顺序与
  最终集合可能不同于逐个探测。
- 监控：秒级遥测用于趋势与阶段关联，短 batch 和算子耗时仍以原计时/profiler 为准；A3 功率含共享板卡域，不能按
  TP rank 相加；开销判据仅覆盖单卡默认间隔场景。
- 成本优化：核心包缩小与 trace 解析提速为特定任务观察，不宣称普遍降低解析时长或推理提速；`analyze` 恢复不重跑
  设备、不改写原执行状态；10-09 续验快照仍为 in_progress，待补设备矩阵未完成。
- 推荐模型为合成资产功能验收，不代表真实 CTR/AUC、业务评分或稳定收益；OneRec 生成指标不等于推荐质量。

### 5.5 截至 10-28 的验证边界

以下核心进展与待办按 10-28 历史快照保留；11-05 厂商适配的实际范围以[实测索引](evidence/README.md)为准，不以历史“未实现”概括新增已测路径，也不据厂商测试代替核心 Gate。

- Oracle—Device 差分已落地第一段（A100 精度参考与同规模性能基线的只读比较）；inference_v2 P4 首批进一步把
  差分推进到算子级 `introduced` 判定（输入逐字节相同、输出首次不同），并以 ULP 分布区分舍入级/实现级差异，但
  **隔离上游误差的 replay 与唯一根因闭环未实现**（属 P4 第二批）；两侧比较仍不设业务达标阈值。
- 已有 Operation 级设备时间线和计数器、旧 Inference 的 HCCL 通信归因与 CUDA/Ascend 大 trace 分析（含独立时限与
  恢复）；inference_v2 在 P0/P1 退出后已具备原生归属、项目 module/route 探针与主机→设备桥接，但多卡（P2b）、
  设备视图与 generate 场景（以 P2a 导入速度为前置）仍未实现，均不等于
  模型图节点、Backend、通信与运行时状态的完整跨层 Profiling（见 [§11](#inference-v2-progress)）。
- 公共诊断、Inference 运行时与监控旁路均不包含任务自动重试、节点隔离、模型热加载、灰度切换或长期稳定性保障。
- 单机 Device14（Operation）与单机 TP=2/固定输入（Inference）的结果不能外推到更多设备、多机或其他国产设备；
  Inference 性能证据也不构成两段 Demo 的 vLLM 服务口径验收。

## 6. 环境和设备范围

| 类型 | 锁定或验证身份 | 用途与边界 |
| --- | --- | --- |
| Operation 研发/验证 runtime | `flagrt/ascend-operator-runtime:0.2.0-cann9.0-py311-torch2.10-arm64`，本机 ID `sha256:d9484109...d397` | CANN 9、Python 3.11、PyTorch 2.10、Torch-FL、Triton Ascend、FlagGems；用于当前 Operation 证据，不是两段 Demo 的替代验收镜像 |
| 910C 验收训练环境 | [现行 910C 锁定声明](../stack.lock.910c.v4.yaml)的 `lock.train` | 按该条目定位镜像基线和运行环境 |
| 910C 验收推理环境 | [ascend-infer-vllm/v1 基线](../images/ascend-infer-vllm/v1/image.baseline.yaml) | 同一锁文件的 `lock.infer`，用于单卡 vLLM 推理服务 |
| Inference 单卡 runtime | `flagperf/inference-ascend:20260922`，本机 ID `sha256:b4a5b2c8...f003` | 由生效推理腿基镜像派生：git archive 固定 FlagGems `f7ae8e6b` 源码＋ONNX 导出依赖；用于单卡精度/性能证据；被测引擎为 PyTorch/Transformers，vLLM 仅作底座，不等于锁定镜像本身 |
| Inference TP runtime | `flagperf/inference-ascend:20260923-tp`，本机 ID `sha256:16c26e9b...dc6d` | 在 20260922 基础上仅追加 `accelerate==1.13.0`（wheel SHA256＋逐包比对）；用于单机 TP=2 HCCL 性能/通信/精度证据 |
| Inference 三组件/TP runtime | `flagperf/inference-ascend:20260923-tp-flagtree-flagcx`，本机 ID `sha256:1147704d...7bf03` | 在 20260923-tp 基础上提取厂商编译器并集成 FlagTree/FlagCX 依赖；用于组件开关、层级性能、推荐模型、监控旁路与 10-08/10-09 续验证据 |
| A100 采集环境 | 既有 CUDA 容器内的独立虚拟环境（PyTorch/CUDA/NCCL） | 仅用于 `oracle` 精度参考与 `performance-baseline` 基线包生成；锁定身份与合同见实现文档六/七，不参与 910C 被测链路 |
| 昆仑芯 P800 runtime | `flagtree-xpu3.6-py310-torch2.9.0-flaggems-main-dev:202608`（Base runtime 合同含 `XMLIR_MATMUL_FAST_MODE=1`） | 8 卡物理机，共享环境按设备租约用卡；用于历史 P800 Base/Toolkit/Operation 证据；不是新主机默认镜像 |
| 平头哥 PPU runtime | `flagtree-ppu-3.6-dev:202608` | 16× PPU-ZW810E 96GB 单机；用于 thead/PPU Base 资格证据与 Toolkit 官方工具调研 |
| P800 当前默认 FlagRT v2 | `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`，ID `cac5ddae5f62…` | 两台新机 Inference v2 实测与 Base/Operation 最小 smoke；不继承历史全矩阵资格 |
| PPU Operation runtime | `flagperf-ppu-operation:654e2a3a`，ID `b3246f3fa617…` | 10-23 算子矩阵与代表性 profiling；candidate |
| PPU Inference v2 runtime | 默认 ID `1ba7ead15378…`；coverage 变体 `087a234b7abe…` | 模型、镜像与已测范围见 [PPU 报告](evidence/PPU-Inference-v2实测结果-20261104.md)，不混用旧 Base 镜像 |
| 壁仞 BR166 runtime | `biren-kernel-dev:torch-2.8.0-sdk-1.12.0.2-20261104`，`sha256:23f48926…` | 8× BR166（Biren166M），candidate / `validated:false`；BR166 全模块实测，[报告](evidence/BR166-全模块实测结果-20261216.md) |
| 寒武纪 MLU590 runtime | `cambricon-base/pytorch:v26.04.0-torch2.10.0-torchmlu1.32.2-ubuntu24.04-py312-202611`，ID `aaf25d320559…` | 8× MLU590-M9，candidate / `validated:false`；MLU590 全模块实测，[报告](evidence/MLU590-全模块实测结果-20261216.md) |
| 宿主工具 | MindCluster ToolBox 26.1.0 | 通过配置的宿主路径只读挂载；版本门禁与容器镜像身份相互独立 |

Operation 历史实机验收限定为主机 `npu1-27`、逻辑 Device14、物理 NPU7 chip0；P2P 使用 NPU6/NPU7。
Inference 实机设备：单卡精度物理设备 0、单卡性能物理设备 1（同板设备 0 当时有外部负载）；TP 性能/通信物理
设备 2、4；TP 精度物理设备 4、6（设备 2 被其他容器占用，EBUSY）。V1.4 以后轮次：三组件与公开迁移验收单卡
设备 4、TP 设备 4/6（Operation 另用设备 8）；层级性能与 preview 优化对照单卡设备 4、TP 设备 4、8；监控验收
设备 2、4、开销对照设备 2；10-08 续验按任务分配，10-09 续验使用设备 4、5。
两段 Demo 验收使用[现行 910C 锁文件](../stack.lock.910c.v4.yaml)指定的环境。表中各轮设备实测的镜像身份按采集时记录。

## 7. 历史版本使用入口

### 7.1 Operation V3

Operation V3 功能已于 2026-09-27 选择性公开迁移到独立 FlagPerf（自 `dev-zkm@1eba1052` 起）；以下命令是研发仓
`FlagPerf_advance` 对应版本的入口，公开仓入口见 FlagPerf 的 operation README：

```bash
# 终端友好地查看 Case 和支持类型；不访问 Docker/NPU
python3 operation/run.py list --names-only
python3 operation/run.py list --case mm

# 查看默认 52 Case 计划；dry-run 不证明镜像或设备可用
python3 operation/run.py run \
  --vendor ascend \
  --device-ids 14 \
  --dry-run

# 同次双路径日常测试，并单独采集设备 timeline
python3 operation/run.py run \
  --vendor ascend \
  --device-ids 14 \
  --case abs \
  --oplib both \
  --workload daily \
  --profiling timeline \
  --allow-privileged-root

# 默认离线检查一个封存的单任务目录
python3 operation/run.py diagnose \
  --source-task operation/result/<run-id>/<task-dir>

# 显式同输入复放；开始前重新确认原镜像、权限和空闲设备
python3 operation/run.py diagnose \
  --source-task operation/result/<run-id>/<task-dir> \
  --replay \
  --device-ids 14 \
  --allow-privileged-root

# 从现有封存证据重建报告，不重跑硬件
python3 operation/run.py report --run-dir operation/result/<run-or-diagnosis-id>
```

正式执行前必须核验镜像身份、获授权且空闲的物理设备、逻辑 Device 映射、设备租约和 privileged 容器影响。
`nativetorch` 在 Ascend 上对应 Torch-FL；`torch-fl` 不是当前 `--oplib` 的合法取值。
独立 FlagPerf 的公开入口与研发仓参数可能存在版本差（公开迁移基线为 `a5f26fe9`），跨仓使用前先核对各自 README。

### 7.2 Inference V1–V1.3

Inference V1–V1.6 已于 2026-09-27/29 公开迁移到独立 FlagPerf（`dev-zkm@a5f26fe9`）；V2–V4 仅在研发仓。以下命令从
`FlagPerf_advance/inference` 目录执行；宿主需 Python 环境并安装
`requirements.txt`（设备侧依赖在镜像内）：

```bash
# 先构建派生镜像（参数为本地 FlagGems 仓库路径；固定 commit 导出，不含未提交修改）
bash docker_images/ascend/build.sh /path/to/FlagGems

# 单卡：preview 生成策略 → 精度 → 性能（同一份策略）
python run.py list
python run.py preview --output /absolute/new-preview
python run.py accuracy \
  --policy /absolute/new-preview/preview/policy.yaml \
  --levels model layer --output /absolute/new-accuracy
python run.py performance --level total --flaggems both \
  --policy /absolute/new-preview/preview/policy.yaml \
  --output /absolute/new-performance

# 单机 TP（HCCL，设备数 2/4/8；须先构建 TP 镜像）
bash docker_images/ascend/build_tp.sh
python run.py preview --config config/tp.yaml --devices 4 6 \
  --output /absolute/new-tp-preview
python run.py accuracy --config config/tp.yaml --devices 4 6 \
  --flaggems both --levels model layer \
  --policy /absolute/new-tp-preview/preview/policy.yaml \
  --output /absolute/new-tp-accuracy
python run.py performance --config config/tp.yaml --devices 4 6 \
  --level total --flaggems both \
  --policy /absolute/new-tp-preview/preview/policy.yaml \
  --output /absolute/new-tp-performance
```

正式执行前必须核验镜像身份、获授权且空闲的物理设备、设备租约和容器权限。Inference 的策略身份包含模型、输入、
镜像、设备、依赖与执行源码；身份变化须重新完整 preview，`report` 展示层修改除外。`--device`（单卡）与
`--devices`（TP）不混用；TP 的 `export` 不支持。详细口径见
[inference README](../../FlagPerf_advance/inference/README.md)。

### 7.3 Inference V1.4–V4 新入口

以下命令同样从 `FlagPerf_advance/inference` 目录执行；参数口径与身份校验规则同 §7.2：

```bash
# 三组件开关：--flaggems/--flagtree/--flagcx 各自 off|on|both（默认全 off，一次最多一个 both）
python run.py preview --flaggems both --output /absolute/new-preview
python run.py performance --level layer --flagtree both \
  --policy /absolute/new-preview/preview/policy.yaml \
  --output /absolute/new-layer-run

# A100 参考（只读导入；倍率＝被测/A100，不设达标阈值）
python run.py accuracy --oracle /absolute/a100-oracle-package \
  --levels model layer --output /absolute/new-accuracy
python run.py performance --level total --baseline /absolute/a100-baseline-package \
  --output /absolute/new-performance

# preview 续探与分组搜索（周转优化，不是推理加速）
python run.py preview --resume-from /absolute/old-preview \
  --budget-seconds 600 --preview-search grouped --preview-budget adaptive \
  --output /absolute/new-preview

# 连续设备监控（默认 on；秒级趋势，短 batch/算子耗时仍读原计时与 profiler）
python run.py performance --level total --monitor on --monitor-interval-ms 1000 \
  --output /absolute/new-monitored-run

# 成本预检与离线恢复（不启动设备）
python run.py performance --config config/deepfm.yaml --level layer \
  --dry-run --output /absolute/new-run
python run.py analyze --source /absolute/saved-run --output /absolute/recovered-run
python run.py repack-reference --source /absolute/old-package \
  --output /absolute/migrated-reference
```

`--dry-run` 只输出 estimated/verified=false 的阶段与空间估计；`analyze` 仅恢复离线分析、比较与封包，不重跑设备，
失败保留 `.incomplete-*` 与 `recovery-failure.json`；`repack-reference` 输出 schema 4 的 core/evidence 结构。
推荐模型分别通过 `--config config/deepfm.yaml`、`config/dlrm.yaml`、`config/onerec.yaml` 进入，新增模型必须
重新 preview。详细机制见[实现文档十一至十六](../../FlagPerf_advance/inference/implementation_docs/implementation_11.md)。

<a id="inference-v2-usage"></a>

### 7.4 inference_v2 / flagprof 入口

团队公共版已合入核心采集、P800/PPU 适配、组件对照、监控诊断与报告。现行命令见[公共版指南](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/usage.md)，各厂商历史验证见[实测索引](evidence/README.md)。以下命令对应 10 月研发快照。

在含研发快照的 `FlagPerf_advance/inference_v2/` 中运行；采集使用对应厂商已验证环境，`inspect` 只读已有账本，
不启动模型或补跑采集。以下为命令模板：

```bash
cd FlagPerf_advance/inference_v2

# 只读查询封存 run；--verify 同时核验派生产物与原件
python3 -m flagprof inspect /absolute/existing-run --verify --json

# 窗口化采集仍须由目标显式接入（多窗口场景）
python3 -m flagprof record --store /absolute/new-store --vendor ascend \
  --preset perf --active 5 --windows 2 --log-file /absolute/profiler.log \
  -- python3 /absolute/target.py
```

目标可用 `flagprof.current_attachment()` 取得 record 注入的 handle；显式接入则先用
`flagprof.store.create_run()` 初始化 run，再用 `flagprof.attach(run, vendor="ascend")`，在迭代边界
`handle.step()`、结束时 `close()`。自动注入仅覆盖 wrapper 直接启动的 Python 目标，`torchrun`/vLLM workers
及 shell 包装目标须显式接入。`--log-file` 是明确的日志来源，缺失/不可读会独立记录，不能据此假定厂商内部
丢失计数已可用。

D33 方案 B 已于 2026-10-25 形成单进程生产候选：目标无需添加 `handle.step()`（默认 `--capture-mode final`，
官方 profiler 随目标起停），有界导入与恢复整合进 record；多窗口显式步进仍保留。P1/P4 交付后 `record` 提供
`coverage`/`perf-lite`/`perf`/`modules`/`accuracy` 五种预设（`--flaggems off|on`、
`--dispatch off|summary|each-window`、`--layers all|selected`、`--probes none` 关闭项目探针）：

```bash
# 低开销层耗时与回退清单（不请求官方 profiler；dispatch 默认关闭）
python3 -B -m flagprof record --vendor ascend --preset perf-lite \
  --store /absolute/new-store --flaggems off -- \
  python3 -B -m flagprof.runner hf:/models/qwen --task embedding \
  --inputs /absolute/inputs.jsonl --outputs /absolute/outputs \
  --device npu:0 --warmup 0 --forwards 3

# 固定输入精度采集（默认 blob none；差分经公共 StoreView 与 oracle 分析器）
python3 -B -m flagprof record --vendor ascend --preset accuracy \
  --store /absolute/new-acc-store --flaggems on -- \
  python3 -B -m flagprof.runner hf:/models/qwen --task embedding \
  --inputs /absolute/inputs.jsonl --outputs /absolute/acc-outputs \
  --device npu:0 --warmup 0 --forwards 3

# 从 Store 重建报告（只读已有账本）
python3 -B -S -m flagprof report /absolute/store/runs/RUN_ID \
  --out /absolute/reports --work /absolute/scratch
```

预设组合、探针职责与缓存环境变量（`TRITON_CACHE_DIR` 等）见研发快照 `inference_v2/docs/P1-usage.md`。
`inspect` 展示的多种状态按 [§11](#inference-v2-progress) 分别解释；oracle 报告头条的口径修补（T11.3）待
D51 批准，现有报告中的放大倍数/相对误差列按 §11.5 复审说明阅读。

## 8. 结果解释

| 状态 | 含义 |
| --- | --- |
| `passed` | 当前输入、运行身份和固定门禁下，测量及所需证据通过 |
| `partial` | 主测量可能有效，但监控、路由或其他所需证据不完整 |
| `blocked` | 已确认的底层注册、依赖或环境能力缺口阻止执行 |
| `failed` | 执行、正确性或明确门禁失败 |
| `not-applicable` | 该 Case 与输入类型组合不适用，不计为通过或失败 |

性能比较前必须对齐物理设备、workload、输入、rank、warmup、计时边界、软件栈和计算公式。
诊断的 `completed`、进程退出码 0 或一次 replay 通过都不能覆盖原任务的正确性/路由结论。
Inference 沿用同一语义：执行完成不等于精度达标（无阈值），也不等于 FlagGems 被实际调用（以独立路由取证为准）；
TP 样本数不乘卡数，策略 coverage 为 `partial` 时表示未重测候选，不表示已选组合复验失败。
V1.4 以后另区分：零范数余弦、零参考 RMS 等不可定义指标归入 `undefined_metrics`（不是异常）；性能报告的重复
CV/尖峰筛查标记“需复查”时不改变执行状态、不剔除尖峰；监控 `monitoring.status` 与性能执行/分析状态相互独立。

## 9. 历史各批次的后续安排

以下记录对应 10–11 月各批次结束时的安排。当前阻塞与总组验收工作见 [STATUS](STATUS.md)。

1. 收拢待补设备矩阵：资源空闲后补 DeepFM FlagTree/FlagCX TP2 剩余项与 A100 12 项短测，收口 10-09 in_progress
   快照，并更新交付索引。
2. 将 Inference V2–V4（A100 参考、推荐模型、监控旁路、成本优化）审查后以最小增量选择性同步到 FlagPerf 个人
   分支并通过独立 PR 交付；Operation/Base 公开内容保持随 V1.4–V1.6 的迁移基线 `a5f26fe9` 演进。
3. Inference 优先补算子级 profiling 归因单卡 124×/TP 46× 变慢（A100 参考已可对照），并在无共享负载环境复测
   性能基线；新增证据继续与历史矩阵分开记录。
4. 按生效训练/推理镜像采集两段 Demo 的吞吐和时延：Inference 已有 PyTorch/Transformers 路径总级数据与 A100
   同规模比较，仍需 vLLM 服务口径与统一预热、并发、计时及状态口径。
5. 汇总 device-context、communication、memory、调度和监控证据，生成战略 §3 第 5 条要求的统一验收报告；基础
   验收稳定后，再逐步推进 Oracle—Device 误差传播与敏感算子归因闭环、完整跨层 Profiling、故障恢复和长稳/热加载
   能力。
6. P800：Base/Toolkit 与 Operation 已合并；继续复核传输不稳定、六组计数器、路由与统计记录缺口。Inference v2 适配已随 PR #12 合入，设备侧需补 klx1 健康设备实测和整合版 TP2，保留 OneRec 分歧。
7. PPU：Base/Toolkit 与 Operation 已合并；补 16-rank 独占资格、16-target 监控和 rank 上限审计，继续联合复核九项算子失败及缓存路由缺口；Inference v2 的 OneRec 设备验证待补。官方全设备 P2P 共享实测已完成，但不是独占资格。
8. inference_v2：P0/P1 已退出、P4 首批已完成并交付复审。先裁决 D51（P4 首批复审＋T11.3/T12.1 下发）：T11.3
   修补报告口径（掩码哨兵假性放大、ULP 可读性、oracle HTML 表格化）并重出六份报告，T12.1 对三份封存采集
   （9.7 万/52 万/240 万条）做 P2a 导入 prepare 定点分析（无需设备）；随后按 P4 第二批补 replay 与
   `layers.27` 下钻，P2a 提速后推进设备视图与 OneRec generate，P2b 承接多卡/FlagCX，详见
   [§11](#inference-v2-progress)。

## 10. 昆仑芯 P800 与平头哥 PPU 未解决问题（更新至 2026-11-05）

以下列出尚未解决的问题及需保留的已修复历史缺陷；原始日志与探针证据原样保留，失败不改写、不放宽容差、
不绕过执行。

| 设备 | 问题 | 现象与证据 | 已排除 | 状态与去向 |
| --- | --- | --- | --- | --- |
| P800 | P2P/AllReduce 带宽偏小（XPULink 反差） | 单机 XL 直连对（物理 4+7）256 MiB float32 AllReduce 28.85 GB/s、BKCL 构建 6 条 XL ring，反而低于 PCIe 对（3+4）的 37.88 GB/s（12 rings） | 官方文档候选共 11 个环境变量变体全部无效（BKCL_CLUSTERS_PER_RING/MAX_CLUSTERS/XLINK_BW/P2P_FORCE_XLINK，及 XLINK_C2C、ENABLE_XDR+USE_XDR_COPY、RING_OPT+FLAT_RING、RING_BUFFER 16MiB+GM、CUDA_ENABLE_P2P_NO_UVA、全组合），带宽与 ring 数均不变 | 非用户侧环境变量可解；BKCL 对 XL 拓扑的 ring 构造属厂商行为，待厂商反馈 |
| P800 | XBLAS BF16 快内核缺口 | Toolkit computation BF16≈FP32（118.85 TFLOPS，同 shape FP16 268.9）；Base 侧 `XMLIR_MATMUL_FAST_MODE=1` 修复后 223.88 TFLOPS，XBLAS 预编译内核路径不受益 | XMLIR 快路径开关实测对该预编译内核路径无效（Base 侧修复不覆盖 XBLAS） | 待厂商在 XBLAS 层提供 BF16 MMA 快路径 |
| P800 | Toolkit XRE 传输厂商路径 | 整块 pinned `xpu_memcpy_async` 返回 -999（被迫 1 MiB×512 分块且更慢）；同步 memcpy 全家族 ~10 GB/s（对照 Base clone 核 2235.9 GB/s） | 口径/内核/共享卡三类归因已定案（同机制处 1.01× 重合），剩余为厂商路径问题 | 按归因文档向厂商反馈 |
| P800 | Operation 完整能力对齐未完成 | 52 case/728 组合；Docker、本地两种方式各有 308 个适用组合，420 项 not-applicable；精度、编译、运行失败均保留。六组硬件计数器没有可信定义/采集链路；另有 trace 记录缺口与报告元素计数缺口 | PR #5 已合并；不代表完整验收，`validated:false` 保持 | 计数器需继续查找厂商信号定义与采集接口；已知偶发 trace 记录缺失按采集前后证据分层追查；算子精度/编译/运行缺陷交对应算子组 |
| P800 | Base 统一入口端到端复测待窗口 | 2026-10-20 观察：外部训练进程持全 8 卡设备句柄（xpu-smi 显示空闲），按约定不停止他人服务；8 卡健康 degraded（卡 2 历史 ECC） | 设备级修复证据以 2026-10-19 直接复测为准 | 独占窗口后按手册流程补跑 |
| PPU | Toolkit INT8 厂商数学库路径失败 | `acblasGemmEx` INT8 输出错误；`acblasLtMatmul` INT8 SIGSEGV。Base 的 `torch._int_mm` INT8 路径已通过，不能据此推断 Toolkit 厂商库路径通过 | 两条失败均在官方库调用中复现，记录于 `docs/thead/acblas-issues.md` ISS-1/ISS-2；未放宽检查或绕过执行 | 保留复现与厂商问题记录，交 PPU 算子/数学库团队处理；不计入 Toolkit 最终 12 项通过范围 |
| PPU | Toolkit harness 历史缺陷（已修复） | BF16 correctness 曾复用测量规模 layout 导致小缓冲越界；P2P 双 rank stdout 曾交错撕裂 | 纯 torch 对照 17/17 干净；P2P 每 rank 独立落盘后按 rank 拼接；修复分别有 `41d329a1`、`14f6b356` 和守护测试，最终验收 run `20261020T140938Z` 12/12 | 属于 FlagPerf 测试工具问题，修复与误判撤回记录保留；不再归因给 PPU 厂商内核或官方工具 |
| PPU | 16-rank 资格与 11-rank 审计 | 16-rank 待独占窗口（R5 降级 8-rank 记录在案）；11-rank collect 94.56 GB/s 审计被 qualification.py `ranks<=8` 上限阻塞 | 8-rank 全套资格已通过；基础回归 390 passed、1 skipped | 16-rank 独占窗口与 rank 上限审计仍待补，不因 Toolkit 12/12 通过而关闭 |
| PPU | Operation 九项失败与 PPU-TRACE-001 | 精度、dtype 兼容及首次调用超时未全部闭合；缓存路由缺口 9 项 | linear 最小脚本实际 301.2 秒完成；已撤回“根因全部闭合、全部非框架” | [结果与归因边界](evidence/PPU-Operation实测结果-20261023.md)，按原协议联合复核 |
| P800 | Inference v2 精度与资格 | P800-INF-007 OneRec 第 14 token 单卡/TP2 分歧；P800-INF-006 性能证据缺口 | 原计算策略保留，不通过精度/选词调整对齐输出 | [实测报告](evidence/P800-Inference-v2实测结果-20261105.md)；性能 not_qualified |
| P800 | 整合版新设备验收 | klx1 模型搬运在纯 Transformers 中也阻塞；整合新 TP2 未运行 | klx2 代表性单卡通过，不外推两机全部通过 | 健康可用设备上接续，驱动/硬件细分因果未闭合 |
| PPU | Inference v2 覆盖与资格 | Qwen 已测，OneRec 未设备验证；时钟一致性未验收 | 同栈 A/A 不代替独立参考；P800 整合复核不替代 PPU 实机 | [实测报告](evidence/PPU-Inference-v2实测结果-20261104.md)，保持性能 not_qualified |


**壁仞 BR166 与寒武纪 MLU590 未解决边界（2026-12-17）**：BR166 的 FP16/FP64/TF32/INT8、SuBlas/SuDNN 缺陷、Scopy 排除、Training 任务缺口与无 kineto 设备事件见 [BR166 实测结果](evidence/BR166-全模块实测结果-20261216.md)；MLU590 的 `log_softmax BF16` 边界、FP64/INT8/TF32 不注册、FlagGems 主镜像缺包与 cnperf 格式后续见 [MLU590 实测结果](evidence/MLU590-全模块实测结果-20261216.md)。原始日志与失败样本原样保留，不放宽容差、不改写证据。

<a id="inference-v2-progress"></a>

## 11. inference_v2 / flagprof：与模型解耦的观测基座（2026-10-09 → 10-28）

**10-28 研发快照：P0 已退出（2026-10-27 D45，L-字段升至 `1.0`），P1 已退出（10-28 D49，附 P1.1 报告口径修补），
P4 首批三任务当天完成（10-28 D50 批准下发；设计者复审提议 D51、含 T11.3/T12.1，待用户批准）。下一阶段建议
转 P2a 导入速度。** 随后的决策已记入公共仓。至 11-02，P0、P1、P2 和 P4 均已在各自登记范围退出。[后续决策 D55](https://github.com/FlagRT/FlagPerf/blob/46450a2dbe3618815faa0ff63460cee5104d6903/inference/docs/DECISIONS.md#d55)

本节 §11.1–§11.4 依据 2026-10-21 快照 `FlagPerf_advance/dev-zkm@a66356b57edc4757fbb160c07c646298a42f9c31`；
§11.5 依据 2026-10-28 快照 `dev-zkm@35f94819` 与设计者复审材料（后者在工作区、尚未提交，随 D51 待批准）。
它与旧 `inference/` 的精度/性能任务工具并行，先解决“观测证据来自哪里、怎样关联、缺失如何显式保留”，再支撑
Profiling、差分与故障分析。跨厂商统一的是记录与读取契约；目前的 NVIDIA A100、Ascend 验证不代表五家设备均适配。
本次 runtime-team 提交只记录这些进展，没有迁移或发布研发代码、原始 trace 与实验归档。

### 11.1 从风险验证到生产入口收口

| 阶段 | 解决的问题与机制 | 已有证据与边界 |
| --- | --- | --- |
| S1 Spike-C（10-10） | 验证 Python 调用经显式 ID、队列接续连到设备 kernel，避免按时间邻近猜归属 | 已测带标记范围内 46,145/46,145 个计算 kernel 关联；覆盖单卡、TP=2、任务队列与 A100 对照。不是全 run 覆盖率；TP2 为 24 次尝试、18 成功 |
| T1–T6（10-11） | 消融暴露“规则先成功就吞掉冲突”；改为所有规则求值、候选取并集，冲突保留为歧义；补形状正控制与签名参考实现 | T4 的 417 用例、50,040 次乱序比较逐字节稳定；形状核验仍有同元素数异形、同签名互换盲区。旧 51.7% 是跨 run kernel 条数比，不是覆盖率 |
| T7、T8–T8.3（10-11 → 10-16） | 打通写入/崩溃/读取/导入/证据回查；复用官方 profiler，建立原生关系、来源处置、硬件/采集/解析身份、taxonomy 与格式契约 | T8.3 首轮曾把 Kineto 设备轨认成主机轨；返工改为结构优先、unknown 与轨道角色同源，空轨和角色冲突显式报告。返工 Gate 通过，遗留判定与测试问题转 T9 |
| T9.0–T9.3（10-17 → 10-18） | 收敛判定与格式一致性套件，补采集事实生产者，接通 Context/attach/registry/record/inspect 并完成真机窗口测量 | 正常窗口 A100 9,265/9,265、Ascend 10,120/10,120 个设备事件有原生归属；不表示已关联模型层。设计者指出验收脚本与生产入口存在差距，转 T9.4；旧吞吐失败保留 |
| T9.4（10-20） | inspect 接通 run/capture/退出码/tail_unknown；record 接通显式日志来源；离线导入用初始屏障与分批 flush 避免默认队列满后丢连续尾部，补当前读取校验和冲突边界 | 用户授权独立 Gate 在 M1–M9/A1–A10 范围通过；生产入口 100,000 个设备事件零丢弃，固定镜像 store/correlate/conformance 为 186/79/21。只证明登记的有限输入规模；不包含 T9.5 容量批准或 P0 退出 |

### 11.2 一条设备事件怎样形成可回查的结论

下面是机制示意，不是一次运行的耗时图；从左到右跟踪同一份原件及其派生记录：

```mermaid
flowchart LR
    A["目标推理进程"] --> B["官方 profiler：窗口采集"]
    B --> C["原始 trace、日志与采集身份封存"]
    C --> D["厂商导入：规范事件、原生关系、来源处置"]
    D --> E["统一 store：分片、签名、原件引用、完成标记"]
    F["显式 Context；自动 module/route 探针待 P1"] --> E
    E --> G["StoreView / inspect：只读核验与状态展示"]
```

例如 A100 的 `aten::mean → cudaLaunchKernel → reduce_kernel`：官方 trace 的显式关系支持把 kernel
归给发起它的 PyTorch 调用，账本保存原生关系与原件位置；读取时可按引用回查原始字节。没有项目探针建立的
模型层/调用编号，就不制造项目 `corr`。因此“原生已归属”与“项目未关联”可以同时成立；规则之间的冲突也必须保留。
时间可用于保守排除候选，不能作为选择某个归属的依据。

| 需要分别阅读的状态 | 能说明什么 | 不能据此推出什么 |
| --- | --- | --- |
| run 状态、导入 `complete` 与读取完整性 | 进程/窗口如何结束，已有产物是否导入并通过相应校验 | 厂商采集阶段没有漏事件；SIGKILL 后已完成窗口与 run 的截断状态须一起看 |
| 格式 `within / outside / indeterminate` | 当前事实是否满足这套解析契约；缺事实时保留无法判定 | `complete` 自动等于 `within`；不在已测支持范围的输入也已适配 |
| 原生归属 `owned` | 设备工作由哪个原生主机调用发起 | 已定位到模型层、FlagGems 路由或唯一瓶颈 |
| 项目关联 `linked` | 有显式证据接到项目调用/上下文 | 原生归属存在就自动 linked；演示脚本的手工聚合等于正式分析器 |
| 时钟与 `capture_completeness` | 时钟是否可信，以及采集丢失是否确实检查 | `ts=null` 可以放上统一时间轴；`unchecked` 等于完整 |

T9.3 正常窗口中两家都能展示原生归属，但项目模块/路由探针、正式算子聚合与诊断仍待 P1，统一主机/设备时钟
仍属后续设备关联工作。官方 profiler 本身在已测同步 forward 场景使耗时约翻倍；包装层增量小，不能解读为常开
采集没有代价。秒级导出/封存停顿、导入规模耗时和 Reader 全量缓存成本也需独立评估。使用入口见
[§7.4](#inference-v2-usage)。

### 11.3 T9.5：重新测量 Writer 容量，保留不成立的结论

原 Writer 的后台线程与被测线程共享 GIL，被测线程持续占用解释器时，空闲阶段测出的排空速率不能代表并发能力。
D31（10-19 已采纳）把 ③ 改为三项并报：**③a 热路径成本、③b 被测线程繁忙时无损落盘、③c 突发吸收能力**。
500k accepted/s 退役为历史基准，T7/T9.3 在旧口径下的失败记录保留；新口径仍需实际验收。

Stage 0 比较 A（同进程成块写）和 B（进程外消费）。首包登记 3,091 项、执行 3,076 项，15 个 kill 项因
`baseline_mu_op_not_established` 未执行并列明原因；5% A/A 时间校准未成立，单窗时间比只作描述。
A 的连续十窗仍丢弃，B 有 `ring_busy` admission drop、接受工作量不等、PSS 超预算及语义缺口，二者均未满足全部
条件。随后设计者的 B2 系列 smoke 提供了重做线索，不能替代正式验收；后续 T9.5b 才对 B2X 做登记补充取证。

**B2X 为什么有改善、为什么仍不能放行。** 生产端先攒批，经 mmap 环交给独立 Python 消费进程，校验、编码和写盘
移出目标解释器；快速校验缓存检查计划，每条事件的值仍须检查。`emit=True` 仅表示接受，`flush` 必须等同一通道
上的有序屏障取得实例、请求、计数完全匹配的确认。交接成本、完整落盘、资源预算与故障响应因此分别验收。

G0 是休眠节拍对照，G1 在发射间隔持续执行纯 Python 工作，G2 再增加一个竞争线程；R 是相对空 sink 的工作
进度比，R(3013,G1) 中的 3013 指每秒发射事件数。op/span 是两类被测事件，不能把这些合成画像等同于真实模型。

| T9.5b 判断维度 | 已封存结果 | 适用范围与未通过项 |
| --- | --- | --- |
| 容量主矩阵 | P-perf G0/G1/G2 与连续十窗 G1/G2 各三次，共 15/15 零 drop、flush/逐条内容一致；十窗起点积压均为 0 | 仅在登记画像、时长与资源内成立，不是无限长稳保证 |
| 持续速率 μ 与内存 | op/span 最高三次无损登记档均为 70,000/s，100,000/s 均丢弃；三次 Gate PSS 增量为 21,165,056 / 21,262,336 / 21,164,032 B，均低于固定预算 23,916,544 B | μ 是最高已测通过档；PSS 是保守采样口径，不是全状态硬上界 |
| 热路径与进度 | 受控 emit 三次中位数 1,640 / 1,630 / 1,640 ns；R(3013,G1) 中位数 0.995237 | R 是纯 Python 合成工作进度比，不是模型加速比；未计消费进程全部 CPU 成本。G2 还须看全线程进度与实际供给，不能以丢弃或少做工作换“低扰动” |
| 消费者死亡 | 5 个样本中 4 个在工具口径内 ≤100ms，另一个 **102.312728ms** | 严格 100ms 条件失败，保留有效反例；检测周期常量不等于实际响应上限 |
| 生产者 kill 与差分 | 四档各 5 个有效 kill 样本，损失区间上端最大 47 / 53 / 59 / 355 条；六组字节差分一致，百万条校验差分覆盖 13 类合法记录 | 保留 active 与 `tail_unknown`，样本上端不升级为最坏损失保证；原无效 checkpoint 及一次登记补测均保留 |
| aarch64 压力 | 同一 worker 完整采集 600.000008s，46,212,288 条 accepted 全部比对一致，CRC/帧号可见性重试为 0 | 同时有 13,787,711 条过载 admission drop，不是零丢长稳或内存序证明；正常 close 后有界接管验证，原 worker 最后的 -9 不写成正常退出 |
| 最终检查与完整性 | store **243/244**，唯一失败为严格死亡时限；correlate 79/79、conformance 21/21；405 个顶层 case 独立复算零算术/索引错误，409 份归档 SHA 一致 | 包含 404 基础 case 与 1 次无效补测，另有 5 次 matched empty；取证完整不等于候选全部通过或 Gate 批准 |

实验使用 `flagperf/inference-ascend:20260922`（本机 ID `b4a5b2c8…`）、Python 3.11.15、4 CPU/16 GiB、
固定 CPU8/10/12/14、mem0、ext4、共享宿主；原型测量快照为 `163cf5a9`，与本节的交付快照分开登记。
完整画像定义、供给、单窗分布与失败以 protocol、observations 和复算原件为准，不把观察扩大为真实模型结论。

### 11.4 当前 Gate、下一步与复核入口（2026-10-21 时点）

> 本小节保留 10-21 快照时点的表述作为历史记录；下述三项 Gate 问题已由 D39（10-22）裁决、D33/T9.5c–T9.8
> 已相继交付，最新状态以 [§11.5](#115-本周进展p0-退出--p1-退出--p4-首批2026-10-22--10-28) 为准。

T9.5b 仍须由设计者裁决三项关键问题：严格死亡时限反例；纯 Python SPSC 缺少跨进程 acquire/release 屏障的
残余风险；在途容量口径——过载扫描实际观测 `pending=enqueued-written` 达 66,046，大于登记 C=65,536。
admission 计数与“全部尚未写出事件”的上限不能混用，满队列停放时的采样内存也不能证明活跃消费下的联合硬边界。

下一步先依据这份证据修订实现/契约和验收，再按授权讨论 Stage 1 的代理登记、唯一性监督、启动回退及
record/attachment/inspect 接入。T9.5b 没有替换生产 Writer，也没有做真实模型或设备性能验收。只有相应任务通过后，
才进入 P0 退出复审；P1 项目探针与分析器、P2 设备关联，以及后续差分/故障恢复/热加载均不能提前记为完成。
D33 自动步进与导入规模成本另按各自任务推进，不因容量原型取证完成自动获得放行。

以下路径均相对研发快照中的 `FlagPerf_advance/inference_v2/`，需要本地研发 checkout；不是本协调仓内已发布的文件。
跨机器复核还须携带 Git 忽略目录中的原始归档，仓内数值和 SHA 不能替代缺失原件。

| 核验对象 | 快照内入口 |
| --- | --- |
| 阶段设计与历史范围 | `docs/PLAN/00-requirements.md`、`02-architecture.md`、`DECISIONS.md`（后两者同在 PLAN）；`docs/Report_for_human_reading/progress/` 的 S1、T1–T7、T8–T8.3、T9 记录 |
| 当前入口与读取语义 | `flagprof/runtime.py`、`record.py`、`cli.py`（后两者同在 flagprof）；`docs/validation/t9.4/independent-final-gate.json` |
| Stage 0 历史首包与设计者复审 | `docs/validation/t9.5/stage0/gate-package/`；`docs/reviews/claude_reviews/2026-10-21-t9.5-stage0-gate-review.md` |
| T9.5b 最终交付及判定 | `docs/validation/t9.5/stage0b/gate-report.md`、同目录 `mechanism.md`、`status.json`、`protocol.json`、`observations.md`、`recomputed.json`、`coverage.md` |
| T9.5b 原件与失败处置 | 同目录 `archive-map.json`、`raw-file-index.json`、`validation/kill-retry-preregistration.md`、`validation/a5-postcapture-interception.json`；原始归档在 `spikes/data/t9.5/stage0b-formal-01/`（Git 忽略） |

**本次文档核对范围**：已对照上述封存结论、状态 JSON 与当前入口核对数字和权限边界；没有重跑设备实验、压力采集
或完整研发 CI。历史通过与失败按各轮原环境引用，不能当作本次重新测得的性能或验收结果。

<a id="11-5-weekly-20261028"></a>

### 11.5 本周进展：P0 退出 → P1 退出 → P4 首批（2026-10-22 → 10-28）

依据研发快照 `FlagPerf_advance/dev-zkm@35f94819`（`a66356b5..35f94819` 共 166 个提交）；标注“复审”的条目
来自设计者对封存制品的重读（工作区未提交材料），随 D51 待用户批准。

| 日期 | 事件 | 已封存证据与边界 |
| --- | --- | --- |
| 10-22 | D39 设计者 Gate（用户裁决 T9.5b 三项） | Writer 选 B2X 类、不保留 A；Stage 1 前插 T9.5c（死亡检测时限等）；T9.6 Reader 流式化列为 P0 退出前置 |
| 10-23 → 10-26 | T9.5c/T9.6 交付与复盘、Stage 1 准备 | 死亡检测/内存序/在途口径按裁决修订；Reader 流式化落地 |
| 10-25 | D33 方案 B 单进程生产候选 | 官方采集＋有界导入＋恢复整合；目标无需 `handle.step()`（默认 final 捕获）；原吞吐失败由用户接受为非阻塞 |
| 10-26 → 10-27 | T9.7 Writer Stage 1 生产接入＋T9.8 真实推理闭环校准 | B2X 进程外代理写者接入生产，正确性/生命周期/资源全部通过；真实负载轻量记录约 70 条/s、扰动测不出、可感知成本＝官方窗口导出＋离线 prepare；W7/W9 合成高负载项非阻塞处置、失败保留 |
| 10-27 | **D45：P0 退出** | 退出矩阵 13 项全部满足；写入容量判“登记低负载范围达标”；L-字段升至 `1.0` |
| 10-27 | T10.1–T10.3（P1 交付） | 探针生命周期、有界分析、小规模 profiling：主机→设备桥接在生产路径成立（R3 项目 linked 1,692 条，抽样 `aten::cat → aclnnCat` 等）；探针开/关输出逐值相等；FlagGems 命中清单与 v1 一致（23 函数、`route_table_mismatch=0`） |
| 10-28 | **D49：P1 退出**（用户批准，附 P1.1 修补） | C1–C8 功能链路门全部通过；两类头条误导由 T10.4 修补：耗时头条改按测量前向并排除已归属编译，回退清单 28 键/99 行收窄为 5 个主表键并分列 device_unsupported/not_registered/policy_excluded |
| 10-28 | **D50：P4 首批下发并当天完成**（T10.4/T11.1/T11.2；原时限 10-31 至 11-10） | 见下文 |

**P4 首批三任务的关键数字：**

- **T10.4 / P1.1 报告可信度**：runner 写实际 phase、编译按 op/module scope 归属；`perf-lite` 默认关闭
  dispatch——L1/L0 吞吐比 1.0032、最终输出字节全等；L1 根层均值 268.185 ms 与 runner 同步前向
  1,312.631 ms 分列，两个数回答不同问题。
- **T11.1 固定输入张量采集**：校验参考包输入与模型摘要后直接加载同一份输入张量、不再重新分词；每侧 372 个
  唯一键（12 样本 × 31 边界）、完整 blob 约 21.48 MiB/侧、探针错误 0；两侧 smoke 探针开/关输出字节全等。
- **T11.2 oracle 分析器与跨芯片差分**：四面板（身份声明/块级误差/首个不同边界/算子 introduced）。三组对照
  （A100 vs 910C-off、A100 vs 910C-on、910C off vs on）块级 372/372 配对、embedding 三组字节相等、首差异
  均在 `layers.0`；首个 `introduced` 分别为 `mean.dim`（FP32）与 `pow.Tensor_Scalar`；每份下钻 129 个唯一键、
  来源未知 0；独立 NP 采集 82/82 算子行按 sid 连接性能证据、路由一致 82。
- **验收与计账**：Python 3.9/3.11 各 485 Store、79 correlate、21 conformance 通过；T4 历史 417 条件、
  50,040 次比较、280,688,324 字节输出保持一致；910C 设备计账 1,543.393/3,600 秒（含一次冷编译超时重跑，
  FlagGems 三形状冷编译 368–376 s 已写入用法）、A100 78.689/3,600 秒。

**设计者复审发现（工作区未提交，随 D51 待批准）：**

- 三处会误导读者的数：因果掩码哨兵值造成 `softmax` 假性 1.0e38 放大（所有 decoder 模型都会出现，P4 第二批
  按放大倍数选 replay 目标前必须先修）；BF16 下 `relative_mean/relative_max` 两列读不出信息（v1 公式原样
  移植，退出头条）；`max_abs` 需换算 ULP 才能读（“32”实为 1 ULP，`layers.27` 的“128”为 24 ULP、是全模型
  唯一超出舍入量级的差异）。
- 一条可直接交 FlagGems 组的发现：`pow_tensor_scalar` 对指数 2 未做 `x*x` 特化，910C 开 FlagGems 后同一输入
  87.9% 元素偏离 1–14 个 FP32 ULP（两家原生实现逐字节相等）；这是项目目标“采集可归因指标反馈算子库”的第一条
  精度反馈，正式版本随 T11.3 交付。
- 下一阶段建议转 P2a 导入速度：它挡在 v1 已有的 OneRec generate（默认 32 步）与设备视图前面；已有线索为
  prepare 单条耗时随规模上升（9.7 万条约 0.36 ms/条、52 万条约 0.60 ms/条）与 SQLite 页缓存 2 MiB 固定上限
  候选（`flagprof/offline/disk.py`）。

**边界**：P4 首批为 Qwen3-Embedding-0.6B、固定 12 输入、单卡、A100 参考比较，不含业务容差裁决；跨设备下钻
各 8 行布局/stride 配置不同、只标 partial 不判 introduced；replay 未实施（P4 第二批）；百万级来源记录导入
耗时（2,401,518 条曾于 900 秒上限退出）未重新验收。D51 与 T11.3/T12.1 任务单尚未经用户批准，不因材料存在
视为已下发；FlagPerf_advance 的 `dev-zkm` 与其远端已分叉，此处记录 10-28 的研发快照。
