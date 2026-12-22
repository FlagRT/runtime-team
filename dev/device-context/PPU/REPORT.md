# 平头哥 PPU 推理腿验收结果

**真卡验收未通过。** 单入口执行全部 11 个真卡段，退出码 1，原汇总为 9 段通过、2 段失败。逐一核对原有功能判据，11 个真卡段中 9 段满足全部判据、2 段未满足：双卡训练与服务化。两个离线段在同一镜像、无卡无网环境下实测通过。未达标的两段均停在分布式初始化阶段，与固化组件的导入和后端初始化无关。

## 镜像与运行环境

| 项目 | 实测或引用 |
| --- | --- |
| 芯片与场景 | 平头哥 PPU（真武 810E，PPU-ZW810E），厂商 PPU 栈上的运行时推理腿。样例同时包含双卡训练探针 |
| 镜像 | `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64` |
| Image ID | `sha256:12186e4d1773badd35d00f4af7af483f0da196450ea11ff4b43b510b081f3e31` |
| 运行环境及基线 | [首发运行环境 env/v0](../../images/thead-ppu-runtime/v3/env/v0/docker-compose.yml) · [镜像基线](../../images/thead-ppu-runtime/v3/image.baseline.yaml) · [运行环境基线](../../images/thead-ppu-runtime/v3/env/v0/env.baseline.yaml) |
| 单入口 | [13 段验收入口](probes/run_acceptance_ppu.sh)。真卡批次用 `--only s03,s04,s05,s06,s07,s08,s09,s10,s11,s12,s13` 执行一次。两段离线样例各有原始结果 |
| 装配 | 装前和装后各一次镜像核对通过。容器 healthy，image ID 与基线一致。宿主网络与 IPC，512 GiB 共享内存，无限 memlock，含 SYS_PTRACE。模型和样例源码只读挂载，证据目录读写 |
| 真卡探针 | 宿主 0、1 号卡各为 2 MiB / 98,304 MiB、利用率 0，驱动计算进程表为空，四个并存容器的进程表未见设备计算。正式验收容器映射两张卡及两个共享节点，PyTorch 枚举两张卡，各自完成设备上矩阵乘 |

启动、装配和探针见[启动实测留痕](../../images/thead-ppu-runtime/v3/evidence/env-strict-start.txt)。

## 逐段结果

下表的段号属于协作仓 `FlagRT/runtime-team` [单入口](probes/run_acceptance_ppu.sh)的段名空间。退出码和 verdict 取入口原文，计数及各子判据从同批日志、机器结果核对。委派段退出码 0 仍需核对全部子判据。

| 段落 | 原有判据 | 段退出码 | 入口 verdict | 实测与原判据对照 |
| --- | --- | --- | --- | --- |
| [离线契约自检 s01](evidence/stage6a-s01-offline.txt) | 118 通过，0 失败，1 跳过 | 0 | PASS | 一致。118 通过、0 失败、1 跳过（stub 能力边界） |
| [跨后端对称性 s02](evidence/stage6a-s02-symmetry.txt) | 四家后端，7 通过，0 失败 | 0 | PASS | 一致。昇腾、寒武纪、昆仑芯、平头哥四家，7 通过、0 失败。镜像内另有第五家后端，本批不参与断言 |
| [运行时冒烟 s03](evidence/s03-smoke.txt) | 46 通过，`SMOKE_PASS` | 0 | PASS | 一致。46 通过、0 失败 |
| [基础一致性 s04](evidence/s04-conf13.txt) | 13/13，`CONFORMANCE_PASS` | 0 | `CONFORMANCE_PASS` | 一致。13/13 |
| [推理一致性 s05](evidence/s05-confinfer6.txt) | 6/6 | 0 | `CONFORMANCE_PASS` | 一致。6/6 |
| [契约不变式 s06](evidence/s06-invariants.txt) | 4/4，`CONTRACT_INVARIANTS_PASS` | 0 | `CONTRACT_INVARIANTS_PASS` | 一致。4/4 |
| [双卡训练 s07](evidence/s07-trainleg.txt) | 两个 rank 各 `TRAIN_LEG_PASS 6/6`，50 步末值 loss 低于首值且无 NaN | 1 | `(no-verdict)` | 未达到。rank0 在集合通信初始化处抛 `ncclInternalError`，引导阶段报 `Bootstrap : no socket interface found`，rank1 被 SIGTERM 连带退出。训练步数与 loss 判据未出结果 |
| [单卡推理前向 s08](evidence/s08-inferleg.txt) | 13/13，`INFER_LEG_PASS` | 0 | `INFER_LEG_PASS` | 一致。13/13，1024 维，133.01 句/s，p50 22.45 ms，区分度 0.6389 |
| [服务化 s09](evidence/s09-serve.txt) | 形态 `SERVE_STANDARD_PASS`，消费方 `SERVE_LEG_PASS` 10/10，残留进程 0 | 0 | `SERVE_STANDARD_FAIL`（原表重复两次） | 未达到。形态臂与消费方臂的服务均未在 900 秒预算内就绪，两臂都停在基座 vLLM 的 engine core 初始化：`DistNetworkError`，TCPStore 客户端连 `192.168.5.117:52569` 超时 600 秒。形态臂冒烟跳过，消费方 10 例未生成。停服残留进程 0 |
| [错误闭环、多流语义与优先级调度 s10](evidence/s10-t456.txt) | `ERROR_RECOVERY_LOOP_PASS`、多流 `STREAM_SEMANTICS_PASS` 8/8、`STREAM_PRIORITY_SCHED_EFFECT_PASS` | 0 | `ERROR_RECOVERY_LOOP_PASS`、`STREAM_SEMANTICS_PASS`、`STREAM_PRIORITY_SCHED_EFFECT_PASS`（原表重复且截短） | 一致。错误闭环 5 通过、0 跳过、0 失败。多流 8/8。调度判定通过，仪器有效（`instrument_valid=True`），本次仍未观测到规定的调度效果（`effect_observed=False`），该观测项不在判定内 |
| [图捕获 s11](evidence/s11-graphcapture.txt) | 4/4，`GRAPH_CAPTURE_PASS` | 0 | `GRAPH_CAPTURE_PASS` | 一致。捕获、重放确定性、输入更新和显式流 4/4。另有 1 项契约外观察，不计入判定 |
| [流配额 s12](evidence/s12-quota.txt) | 3/3，`STREAM_QUOTA_PASS` | 0 | `STREAM_QUOTA_PASS` | 一致。3/3 |
| [职责响应审计 s13](evidence/s13-duty.txt) | 78 项，`DUTY_RESPONSE_PASS` | 0 | `DUTY_RESPONSE_PASS` | 一致。共 78 项，73 通过、0 失败、5 跳过 |

真卡段退出码为 0 的有 10 段，为 1 的有 1 段，无信号异常退出。未达标的两段为双卡训练与服务化：前者段退出码 1 且无 verdict，后者段退出码 0 但形态臂 verdict 为失败。两段的中止点都在分布式初始化，固化组件在同批其余九段中完成导入、后端初始化与全部用例。

## 固化包加载与设备后端

[固化形态取证原件](../../images/thead-ppu-runtime/v3/evidence/imports.json)来自同装配形态的独立临时容器。解释器为 `/usr/local/bin/python3`（Python 3.12.3），`safe_path` 为真，`shadow_paths` 为空。

| 固化包 | 版本 | 加载入口 |
| --- | --- | --- |
| flagos-device-context | 0.5.0 | `/usr/local/lib/python3.12/site-packages/runtime/__init__.py` |
| flagmemory | 0.3.0 | `/usr/local/lib/python3.12/site-packages/flagmemory/__init__.py` |
| flagrt-framework-adapter | 0.4.0 | `/usr/local/lib/python3.12/site-packages/flagrt_adapter/__init__.py` |
| vllm-plugin-fl | 0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977 | `/usr/local/lib/python3.12/site-packages/vllm_fl/__init__.py` |

## 覆盖范围与缺口

- 装配面已实测镜像身份、启动健康度、模型和样例挂载模式、卡节点、单卡和双卡可用性。四个固化包的加载位置由独立取证验证。
- 离线功能面已实测设备上下文契约与四家后端的接口对称性。真卡功能面覆盖本次入口各段实际达到的步骤，见逐段结果。
- 真卡已通过运行时冒烟、基础与推理一致性、契约不变式、单卡推理前向、错误闭环、多流语义、优先级调度、图捕获、流配额与职责响应审计十段的全部原判据。
- 未通过：双卡训练停在集合通信引导，服务化两臂停在基座 vLLM 的 engine core 初始化。优先级调度的效果观测项在本环境仍未观测到，该项不在判定内。
- 适用范围为这套 PPU 镜像、运行环境、节点和样例输入。完整模型训练与推理、服务质量、精度、吞吐和跨芯片真卡验证没有本批验收结果。

## 清理与取证

运行入口结束后，样例服务残留进程计数为 0，Compose 清理退出 0。容器总数前后均为 25，清单逐行一致，运行中均为 4 且均属他人。共享盘由 341 GiB 可用降至 338 GiB，差额为本批日志与机器结果。他人的容器仅盘点，执行过程未用 sudo。

执行留痕保存在平头哥执行机（PTG_1）的 `/bmcp_lvm_fs/xliu969/ppu-acceptance/stage6-20261222-050`。该目录包含实际命令、合并标准输出和标准错误、逐命令退出码、入口分段日志及委派子日志。离线两段原件在同目录的 `offline/`。

仓内保留[真卡批次入口原始汇总](evidence/summary.tsv)、[离线契约原始汇总](evidence/stage6a-s01-summary.tsv)、[离线对称性原始汇总](evidence/stage6a-s02-summary.tsv)、各段和委派子日志截选，以及实际产出的机器结果和加载记录。[原件索引](evidence/originals.tsv)列出逐字节收录文件的来源和 SHA-256。逐段截选的头注给出截选规则、原件位置及校验值。
