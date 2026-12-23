# communication — 多卡通信项目

[三平台训练对照与通信监控联调（C15）](docs/THREE_PLATFORM_C15.md)：昇腾 910C 上完成 Qwen3-VL-Embedding-8B 分块同步短训，FlagPerf 双端记录配对 2,984 次。含复测命令、验收条件和不同训练范围的说明。

12 月双卡训练功能覆盖 **18/18**：[昇腾 910C](docs/SIX_MODEL_TRAINING_GATE.md)、[平头哥 ZW810E](docs/PPU_SIX_AND_C14.md)、[昆仑芯 P800](results/20261217-p800/) 各 6 款，按芯片和模型去重。OneRec-8B 在三个平台均使用同一批 General-SFT 对话完成全参数短训，核对梯度和两卡权重；推荐任务需另用 RecIF 评估。见[输入要求和复测命令](docs/FORMAL_INPUT_GATES.md)。

## 11 月原型验证

本周交付：[TP/PP最小执行原型](docs/PARALLEL_MINIMAL_20261111.md)在910C/HCCL **12/12**通过，DeepFM三路径 **9/9**严格通过。追加[P800执行状态定位与恢复](docs/P800_EXECUTION_STATE_ROOTCAUSE_20261111.md)：经授权仅复位物理卡7后，原样跨镜像计算恢复；修正旧分桶日志不代表实际回调的验收工具缺陷，P800双卡三路径 **9/9**严格通过。主机回归 **115/115**。

## 📋 当前范围

新增的是两层合成网络的张量拆分和串行微批两阶段执行，不是完整模型TP/PP、流水重叠或性能提升。继续复用设备统一API和已有通信组，不修改公共镜像锁。十一月TP/PP最小原型、完整模型受控同步三项阶段交付有实测（3/4=75%）；三芯片消费接口仍待PPU验证。整体仍沿用已核准7/37，阶段原型不直接等同终态功能验收。P800默认原生DDP、设备异常原始触发条件未关闭，卡4未复位继续排除。原始结果见[首批证据](results/20261111-parallel-and-preflight/manifest.json)及[P800追加证据](results/20261111-p800-rootcause/manifest.json)。

## 📚 历史功能进展：新机迁移与异常退出

上一轮复核：[受控DDP开发、三轮功能记录与严格验收边界](docs/WEEKLY_AUDIT_DDP_CONTROLLED_20261104.md)。其中P800默认DDP与受控严格验收的未完成边界本周仍保留。

P800新机DeepFM显式同步两路径各三轮×50步通过；完成单侧进程退出、整组终止和新进程重新建组验证。框架自动同步接入仍未完成：DeepFM原生DDP梯度参考失败，独立Linear最小例重复运行亦复现错误，继续定位，不放宽精度标准。本方向旧机3.4 MiB资料已备份Mac并复制至新机。见[通俗结论与技术证据](docs/COMMUNICATION_PROGRESS_20261104.md)。下游消费确认仍待完成。

## 📚 上周更新：长序列重复验收与FlagCX自有分支

OneRec-8B序列16→64，64/128 MiB各三轮×50步，6/6通过，399个参数张量最终哈希在两端、两档和三轮之间一致。非首步平均耗时0.750±0.015 / 0.693±0.022 s，结束显存均约35.9 GiB，当前配置建议128 MiB。DeepFM新版原型复验6/6通过；新增P800消费侧适配后主机回归72/72。见[本周报告](docs/TRAINING_REGRESSION_20261028.md)。

库层回归已交付[FlagCX自有分支并合入dev-1.0](https://github.com/FlagRT/FlagCX/tree/dev-1.0/test/regression/training_consumer)：每Rank3033次检查、3次正常组重建、30步原生DDP通过。公共推荐训练环境现已正式采用FlagCX挂载覆盖；模型组织仍在本目录。新增[P800 DeepFM单卡准备实测](docs/P800_DEEPFM_PREPARATION_20261028.md)：两模式各50步、17/17梯度参考、最终哈希一致，修正容器无网络导致的BKCL初始化失败；尚不计双卡迁移验收。原始MiB与周报GiB换算已对齐，历史实验见[上周报告](docs/FLAGCX_FIX_AND_BOUNDED_BUCKETS_20261021.md)与[当前状态](STATUS.md)。

## 📚 历史交付

此前交付 [DeepFM 双卡训练接入](docs/DEEPFM_INTEGRATION_20260923.md)：复用公共模型、设备统一API与DDP，
在910C/HCCL完成原生/观测模式各50步验证，17/17梯度对照通过、跨Rank参数差0。
[本周周报](docs/WEEKLY_REPORT_20260923.md) · [当前状态](STATUS.md) · [实测摘要](results/20260923-npu/summary.json)。
本批为开发态代码与证据交付，尚待下游确认；不修改公共镜像锁，不表示组级发布验收完成。

以下为旧FlagCX路线的历史看板，不代表最新Route A的验证范围。

> **状态：🟡 双卡正确性基线已完成，训练腿联合收口中（2026-09-09）** ｜ 本文档 = 任务看板入口，供运行时组全员维护
> 统一基座：`dev/archive/stack.lock.910c.v1.yaml`；训练腿使用 FlagCX 0.13.0；代码主战场为独立 FlagCX 仓库。

## 目标（一句话）

建立 FlagCX 在 Ascend/HCCL 上可复现的构建、正确性与性能基线，并支持多卡集合通信和 KV 传输的定位、优化与回归。

## 当前进展

- 本月统一目标是锁定训练镜像内的 Qwen3-Embedding-0.6B 双卡微调；训练腿使用 `flagos` 设备后端，通信由镜像内 FlagCX 实现。
- 双卡通信统一探针已覆盖 AllReduce、AllGather、P2P、异步 AllReduce：2 Rank × 2 dtype × 20 轮，共 320 次调用，320/320 PASS。
- 异步 AllReduce 的 `Work.is_completed()` 在 80/80 次立即查询中返回 `true`；等待并设备同步后的结果全部正确，跨流可消费时序仍需联合验证。
- 执行记录：[`docs/COMMUNICATION_CORRECTNESS_20260909.md`](docs/COMMUNICATION_CORRECTNESS_20260909.md)。

## 2026.09 最小交付口径

- 依据组内阶段目标，通信方向与设备方向共同交付双卡微调训练腿；通信侧负责三类正确性对照、通信接口约定和历史 FlagCX 缺陷的干净提交。
- 最小 Backend 契约覆盖通信组生命周期、AllReduce/AllGather/ReduceScatter/Broadcast、Send/Recv、异步完成语义和能力声明。
- 接口、验收矩阵、跨方向复用资产及退出标准见 [`docs/MINIMUM_BACKEND_CONTRACT_202609.md`](docs/MINIMUM_BACKEND_CONTRACT_202609.md)。
- `device-context` 已有 TP、Stream/Event 与异步完成语义验证资产，`memory` 已有双卡 FlagCX AllReduce 探针；本方向负责收口为统一通信基线，避免重复造轮子。

## 环境验证记录（2026-08-24）

- `flagos-communication-dev-910c` 已在共享服务器启动，Compose 标签为独立的 `project=flagos-communication`，重启计数为 0。
- 容器可见 16 个 `/dev/davinci*` 设备及 Ascend driver 25.5.0；FlagCX、Torch-FL 与 communication 配置挂载正常。
- `FLAGCX_PATH`、`FLAGCX_DEBUG`、`HCCL_NPU_SOCKET_PORT_RANGE`、`GEMS_VENDOR` 等关键环境变量已核对。
- 服务器测试副本尚未同步 FlagPerf 工作树，`/workspace` 六仓完整性验证待补；不影响本轮 FlagCX communication 启动验证。

## 目录约定（本子方向，位于 `dev/communication/` 下）

```text
dev/communication/
├── README.md           # 本文档（看板）
├── docker-compose.yml  # 子方向配置，与 ../compose.base.yml 合并
├── .env.example        # FlagCX 专属环境变量模板
├── docs/               # 调研、方案与执行记录（按需建）
├── probes/             # 正确性、拓扑与故障定位探针
├── results/            # 结构化原始结果
└── benchmarks/         # 集合通信和 KV 传输基准（按需建）
```

代码改造主战场不在本目录：**FlagCX**（核心通信库与 `plugin/torch/`）；KV 传输联调按需涉及 `vllm-plugin-FL`。

本子方向通过 Compose 顶层 `name: flagos-communication` 使用独立 project；不得删除，否则公共 service 名 `runtime-dev` 会与其他子方向发生重建冲突。

## 任务看板

| # | 任务 | 负责人 | 状态 | 依赖 | 出口标准 |
|---|------|--------|------|------|----------|
| 1 | 容器与代码挂载验证 | lianzhongyou | 🔄 | Docker 权限 | 容器 Up；`/workspace` 可见 6 个子库 |
| 2 | FlagCX Ascend 构建基线 | lianzhongyou | ⬜ | #1 | `make USE_ASCEND=1` 成功，记录 commit、命令与耗时 |
| 3 | 2 卡通信正确性冒烟 | lianzhongyou | ✅ | 锁定训练镜像 | AllReduce、AllGather、P2P、异步 AllReduce 共 320/320 通过 |
| 4 | 16 卡集合通信性能基线 | lianzhongyou | ⬜ | #3 | 覆盖 AllReduce/AllGather/ReduceScatter，归档带宽与时延 |
| 5 | Torch FlagCX process group 回归 | lianzhongyou | ⬜ | #2 | 关键 collective 用例通过 |
| 6 | KV 传输链路与瓶颈画像 | TBD | ⬜ | #3 | 形成链路图、基准数据与优化清单 |
| 7 | 2026.09 最小 Backend 契约与验收矩阵 | lianzhongyou | ✅ | 实施方案 | 接口边界、复用资产、退出标准入库 |
| 8 | 跨方向通信探针收口 | lianzhongyou | ✅ | #3、device-context、memory | 统一入口，双卡正确性与异步语义结果可追溯 |
| 9 | 历史 FlagCX 缺陷整理为干净提交 | lianzhongyou | 🔄 | FlagCX 仓库 | 编译、单测通过且改动可独立审查 |

> 状态图例：⬜ 待认领 ｜ 🔄 进行中 ｜ ✅ 完成 ｜ ❌ 取消

## 统一基座启动方式

结论性验证只使用 `dev/archive/stack.lock.910c.v1.yaml` 中的锁定训练容器 `flagos-proto-train-910c`。启动前确认目标卡空闲，且带卡容器总数不超过 3：

```bash
npu-smi info
docker ps
docker start flagos-proto-train-910c
docker ps --filter name=flagos-proto-train-910c
```

本目录原有 Compose 仅保留为历史开发环境，不用于当前原型的结论性验证，也不得据此另起第三套验收容器。

## 常用命令（环境速查）

```bash
# 双卡正确性探针（脚本需在容器内可见）
docker exec flagos-proto-train-910c bash -lc \
  'TORCH_DEVICE_BACKEND_AUTOLOAD=0 torchrun --nproc_per_node=2 \
   /tmp/communication_correctness.py --iterations 20 \
   --out-dir /tmp/comm-results-lianzhongyou'
```

FlagCX 的性能和 Torch API 测试入口见 `/workspace/FlagCX/docs/getting_started.md`。基准前固定 commit、卡数、消息大小、预热次数和迭代次数；测试后检查并清理残留进程。

## 工作原则

- 先做 2 卡正确性冒烟，再扩大到 16 卡性能测试；多卡前必须复查卡空闲。
- 默认日志保持 `WARN`；定位时在 `.env` 临时启用 `INFO/TRACE`，避免高日志级别污染性能结果。
- 不修改宿主驱动或系统配置；依赖安装和实验均在容器内完成。
- 共享分支只 merge、不 rebase；按 `dev/sync_to_dev.sh` 的组内流程自行合入 `dev-1.0`，不额外创建 PR。
