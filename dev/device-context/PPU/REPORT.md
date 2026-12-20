# 平头哥 PPU 推理腿验收结果

**真卡验收未通过。** 单入口执行全部 11 个真卡段，退出码 1，原汇总为 3 段通过、8 段失败。逐一核对原有功能判据，另外发现错误闭环子项未通过。按全部原判据核对，11 个真卡段中有 2 段满足全部判据、9 段未满足。两个离线段均有此前同镜像、无卡无网环境的通过证据。

## 镜像与运行环境

| 项目 | 实测或引用 |
| --- | --- |
| 芯片与场景 | 平头哥 PPU（真武 810E，PPU-ZW810E），厂商 PPU 栈上的运行时推理腿。样例同时包含双卡训练探针 |
| 镜像 | `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64` |
| Image ID | `sha256:7586f6d74ab087c3aad4643689994b941f0c61fd2e4de7b072be5f1832fc2836` |
| 运行环境及基线 | [首发运行环境 env/v0](../../images/thead-ppu-runtime/v3/env/v0/docker-compose.yml) · [镜像基线](../../images/thead-ppu-runtime/v3/image.baseline.yaml) · [运行环境基线](../../images/thead-ppu-runtime/v3/env/v0/env.baseline.yaml) |
| 单入口 | [13 段验收入口](probes/run_acceptance_ppu.sh)。真卡批次用 `--only s03,s04,s05,s06,s07,s08,s09,s10,s11,s12,s13` 执行一次。两段离线样例各有原始结果 |
| 装配 | 装前和装后各一次镜像核对通过。容器 healthy，image ID 与基线一致。宿主网络与 IPC，512 GiB 共享内存，无限 memlock，含 SYS_PTRACE。模型和样例源码只读挂载，证据目录读写 |
| 真卡探针 | 宿主 0、1 号卡各为 2 MiB / 98,304 MiB、利用率 0，驱动计算进程表为空，四个并存容器的进程表未见设备计算。每张卡分别在 `--rm` 容器内成功打开、枚举和完成矩阵乘。正式验收容器映射两张卡及两个共享节点，PyTorch 枚举两张卡，各自矩阵乘返回 4096.0 |

启动、装配和探针见[启动实测留痕](evidence/stage6b-startup.txt)。离线两段的[容器装配原文](evidence/stage6a-container.json)记录了同一镜像、空设备映射和 `NetworkMode=none`。

## 逐段结果

下表的段号属于协作仓 `FlagRT/runtime-team` [单入口](probes/run_acceptance_ppu.sh)的段名空间。退出码和 verdict 取入口原文，计数及各子判据从同批日志、机器结果核对。委派段退出码 0 仍需核对全部子判据。

| 段落 | 原有判据 | 段退出码 | 入口 verdict | 实测与原判据对照 |
| --- | --- | --- | --- | --- |
| [离线契约自检 s01](evidence/stage6a-s01-offline.txt) | 118 通过，0 失败，1 跳过 | 0 | PASS | 上一阶段无卡无网实测一致。118 通过、0 失败、1 跳过（stub 能力边界） |
| [跨后端对称性 s02](evidence/stage6a-s02-symmetry.txt) | 四家后端，7 通过，0 失败 | 0 | PASS | 上一阶段无卡无网实测一致。昇腾、寒武纪、昆仑芯、平头哥四家，7 通过、0 失败 |
| [运行时冒烟 s03](evidence/s03-smoke.txt) | 46 通过，`SMOKE_PASS` | 1 | `(no-verdict)` | 未达到。导入镜像内 `runtime` 时出现 `AttributeError: module 'typing' has no attribute '_ClassVar'`，未进入计数 |
| [基础一致性 s04](evidence/s04-conf13.txt) | 13/13，`CONFORMANCE_PASS` | 1 | `(no-verdict)` | 未达到。后端初始化因同一属性错误中止，未进入 13 例 |
| [推理一致性 s05](evidence/s05-confinfer6.txt) | 6/6 | 1 | `(no-verdict)` | 未达到。后端初始化因同一属性错误中止，未进入 6 例 |
| [契约不变式 s06](evidence/s06-invariants.txt) | 4/4，`CONTRACT_INVARIANTS_PASS` | 1 | `(no-verdict)` | 未达到。后端初始化因同一属性错误中止，未进入 4 例 |
| [双卡训练 s07](evidence/s07-trainleg.txt) | 两个 rank 各 `TRAIN_LEG_PASS 6/6`，50 步末值 loss 低于首值且无 NaN | 1 | `(no-verdict)` | 未达到。两个 rank 均退出 1，镜像内设备上下文导入失败，训练步数与 loss 判据未出结果 |
| [单卡推理前向 s08](evidence/s08-inferleg.txt) | 13/13，`INFER_LEG_PASS` | 1 | `(no-verdict)` | 未达到。导入镜像内 `runtime` 时出现同一属性错误，未进入计数 |
| [服务化 s09](evidence/s09-serve.txt) | 形态 `SERVE_STANDARD_PASS`，消费方 `SERVE_LEG_PASS` 10/10，残留进程 0 | 0 | `SERVE_STANDARD_FAIL`（原表重复两次） | 未达到。形态臂的 TCPStore 连接超时，就绪 0、冒烟 0，冒烟跳过。消费方服务 80 秒返回 HTTP 200，消费方脚本导入报同一属性错误并退出 1，未完成 10 例。停服残留 0 |
| [错误闭环、多流语义与优先级调度 s10](evidence/s10-t456.txt) | `ERROR_RECOVERY_LOOP_PASS`、多流 `STREAM_SEMANTICS_PASS` 8/8、`STREAM_PRIORITY_SCHED_EFFECT_PASS` | 0 | `STREAM_SEMANTICS_PASS` 与 `STREAM_PRIORITY_SCHED_EFFECT_PASS`，原表重复且截短 | 部分达到。错误闭环子项退出 1，导入报同一属性错误，未给出通过判定。多流 8/8，调度判定通过，仪器有效且未观测到规定的调度效果（`effect_observed=False`）。入口总表把本段计为通过 |
| [图捕获 s11](evidence/s11-graphcapture.txt) | 4/4，`GRAPH_CAPTURE_PASS` | 0 | `GRAPH_CAPTURE_PASS` | 一致。捕获、重放确定性、输入更新和显式流 4/4。另有 1 项契约外观察，不计入判定 |
| [流配额 s12](evidence/s12-quota.txt) | 3/3，`STREAM_QUOTA_PASS` | 0 | `STREAM_QUOTA_PASS` | 一致。3/3 |
| [职责响应审计 s13](evidence/s13-duty.txt) | 78 项，`DUTY_RESPONSE_PASS` | 1 | `FAIL` | 未达到。共 78 项，72 通过、1 失败、5 跳过。公开常量 `HANDLE_EXT_KEYS` 缺失或为空。审计自身判定为 `DUTY_RESPONSE_FAIL` |

真卡段退出码为 0 的有 4 段，为 1 的有 7 段，无信号异常退出。其中 6 段无 verdict，6 段在导入或后端初始化时中止。服务形态臂跳过 1 次未就绪后的冒烟，消费方计数未生成。职责审计单独记录 1 个失败和 5 个跳过。段级失败与子用例的失败或跳过按各自计数，初始化中止后没有输出的计数记为未执行。

## 固化包加载与设备后端

主会话的[固化形态取证原件](evidence/entryform-imports.json)来自同装配形态的独立临时容器。解释器为 `/usr/local/bin/python3`（Python 3.12.3）。导入前、检查前和检查后三次的 `safe_path` 均为 `true`，`shadow_paths` 均为空。

| 固化包 | 版本 | 加载入口 |
| --- | --- | --- |
| flagos-device-context | 0.4.0 | `/usr/local/lib/python3.12/site-packages/runtime/__init__.py` |
| flagmemory | 0.3.0 | `/usr/local/lib/python3.12/site-packages/flagmemory/__init__.py` |
| flagrt-framework-adapter | 0.4.0 | `/usr/local/lib/python3.12/site-packages/flagrt_adapter/__init__.py` |
| vllm-plugin-fl | 0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977 | `/usr/local/lib/python3.12/site-packages/vllm_fl/__init__.py` |

入口前的容器登录 shell 实测 `TORCH_DEVICE_BACKEND_AUTOLOAD` 未设置。逐行扫描 11 个真卡段的外层日志及 7 个委派子日志，18 个日志对该变量名均零命中，没有设置为 0 的日志痕迹。入口对该变量的赋零位于本批未选择的离线分支。[扫描记录和日志校验值](evidence/stage6b-device-autoload.txt)

## 覆盖范围与缺口

- 装配面已实测镜像身份、启动健康度、模型和样例挂载模式、卡节点、单卡和双卡可用性。四个固化包的加载位置由独立取证验证。
- 离线功能面已实测设备上下文契约与四家后端的接口对称性。真卡功能面仅覆盖本次入口各段实际达到的步骤，见逐段结果。
- 真卡已通过四项图捕获和三项流配额判据。多流语义 8 项通过，优先级调度探针有效且本次未观测到定义内的优先级效果。职责审计有 72 项通过。消费方服务端到达 HTTP 就绪，消费方端到端验证未通过。运行时冒烟、基础和推理一致性、契约不变式、双卡训练、单卡推理前向与错误闭环未得到通过结果。
- 适用范围为这套 PPU 镜像、运行环境、节点和样例输入。完整模型训练与推理、服务质量、精度、吞吐和跨芯片真卡验证没有本批验收结果。

## 清理与取证

运行入口结束后，样例服务残留进程计数为 0，Compose 清理退出 0。容器总数前后均为 25，运行中均为 4，两个清单与镜像清单逐项一致。验收容器、其清理前宿主 PID、驱动计算进程均无残留。共享盘前后均显示 391 GiB 可用（97% 已用）。他人的容器仅盘点，执行过程未用 sudo。入口、运行环境和两套基线的 SHA-256 前后一致，判定器随原工作树执行。保留了首次完整入口调用的结果。

执行留痕保存在平头哥执行机（PTG_1）的 `/bmcp_lvm_fs/xliu969/ppu-acceptance/stage6b-20261220-222121`。该目录包含实际命令、合并标准输出和标准错误、逐命令退出码、入口分段日志及委派子日志。离线两段原件在同机 `/bmcp_lvm_fs/xliu969/ppu-acceptance/stage6a-20261220-1797768953807`。

仓内保留[真卡批次入口原始汇总](evidence/summary.tsv)、[离线契约原始汇总](evidence/stage6a-s01-summary.tsv)、[离线对称性原始汇总](evidence/stage6a-s02-summary.tsv)、各段和委派子日志截选，以及实际产出的机器结果和加载记录。[原件索引](evidence/originals.tsv)列出逐字节收录文件的来源和 SHA-256。逐段截选、[启动实测](evidence/stage6b-startup.txt)和[清理实测](evidence/stage6b-cleanup.txt)的头注给出截选规则、原件位置及校验值。
