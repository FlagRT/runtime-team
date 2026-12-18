# 验收样例一 · pool-ascend910c —— FlagMemory 池真卡（昇腾 910C）

> 功能验收样例（形态：四件套 run.sh / env / scripts / REPORT+evidence，规范见
> [`dev/images/CASE-TEMPLATE.md`](../../../images/CASE-TEMPLATE.md)「验收样例四件套」）。
> 与 `dev/issues/` 的跨方向缺陷 case 包不混放：本目录是子方向功能验收样例。

## 用途与现状

- **验收对象**：FlagMemory（显存池管理器）池本体在昇腾 910C 真卡上的功能面——
  分配/复用、生命周期、流序、回收屏障等，载体 = FM 仓
  `tests/pool/test_pool_realcard.py` 全量 **11** 用例（torch.cuda 兼容命名空间套件，
  torch_npu 接管 torch.cuda，按 FM 仓文件头部 npu 先例原样运行；接管经
  `torch_npu.contrib.transfer_to_npu` 预导入——torch 2.10 上裸 `import torch_npu`
  不接管 torch.cuda，夹具取不到卡会全量 skip）。
- **载体口径**：FM 仓昇腾侧另有正式真卡入口 `tests/pool/test_pool_ascend_realcard.py`
  （独立适配器，3 个有界生命周期用例，单芯片受控、累计额度 ≤1 GiB、显式 enable 门控）与
  `tests/pool/test_pool_device_context_ascend_realcard.py`（统一桥接入口，同 3 用例形态）；
  二者与本样例载体**不同构且互不包含**——正式入口服务单芯片受控验证实例（映射 / 4096 字节
  健康 / 三生命周期），本样例在现行训练腿运行环境内全量跑 11 用例（判据一/二、自管路、水位、
  整理回收、全生命周期、粒度、屏障恢复、三类误用拦截）。`dev/memory/STATUS.md` 矩阵昇腾池格
  的「已验收」锚 = `ascend-pool-lifecycle-3de6d5a` 等证据（正式入口产物）；矩阵中链接
  `test_pool_realcard.py` 的是寒武纪 MLU 格。
- **运行环境**：[昇腾 910C 训练固化镜像的运行环境](../../../images/ascend-train-comm/v4/env/v0/)。
  环境只挂载 FlagCX，显存池管理器、设备执行上下文、框架接入和 cann-shmem 由镜像提供。

| 判定项 | 判据 | 结果 |
|---|---|---|
| 环境核对 | 严格核对运行环境基线并确认容器实际镜像 | 启动前后各 2 PASS / 0 FAIL，容器镜像 ID 为 `sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc` |
| 固化包加载 | 收集前和用例前核对包归属、加载位置和版本 | 两阶段均通过，搜索路径遮蔽项为空。cann-shmem 的 Python 入口在 pytest 会话收尾实测导入，路径与 wheel 记录一致 |
| 池真卡套件 | `test_pool_realcard.py` 11/11 pass（0 fail / 0 error / 0 skip） | **11/11 pass**，0 fail、0 error、0 skip |
| 机器可判 | 结果为 PASS，入口退出码为 0 | 结果为 PASS，入口退出码为 0，判定行 `overall: PASS` |

判定表对应本目录归档的真卡原始产物。
2026-12-18 在 910c-11 以 `TRAIN_DIE_A=2`、`TRAIN_DIE_B=7` 执行。
die 2 与 die 7 分别通过单 die 容器开设备探针，`torch_npu.npu.device_count()` 均为 1。
池用例使用容器内设备 0。通信库沿用宿主既有工作副本，容器装配前后基线核对均通过。测试来自 FlagMemory 提交 `58e60a94929e8920166fe634b1709290fef1bf4f`。

## 判据与口径

- 单入口：`TRAIN_DIE_A=<die> TRAIN_DIE_B=<die> bash dev/memory/cases/pool-ascend910c/run.sh`
  （执行前核对两张 die 的 HBM 为驱动基线且零计算进程，并逐张通过开设备探针；
  共享所选 die 的容器出现活跃 NPU 进程时停止样例）。
- 运行口径（FM 仓 `tests/README` 与该测试文件头部）：显式指到
  `tests/pool/test_pool_realcard.py`，置 `FLAGMEMORY_ENABLE_LEGACY_CUDA=I_ACCEPT_LEGACY_RISKS`，
  `-o addopts= -m realcard`，`FLAGMEMORY_REALCARD_DEVICE=0`（容器内 0 号 = TRAIN_DIE_A）。
- 自判定：退出码 0 / 判定行 `overall: PASS` = 11/11 通过；非 0 = 有失败或环境不满足。
- 外部依赖（基线外）：pytest（容器内按需 pip 安装，默认 PyPI）；两张空闲 die；
  机器 910c-11。

## 覆盖范围

- 本证据包覆盖昇腾 910C 单 die 的显存池生命周期 11 条，以及四个固化 Python 包的加载位置与版本。
- 未覆盖设备执行上下文与框架接入的功能用例，两者只核对装配面。cann-shmem 原生库功能、
  通信库集合通信和跨卡功能用例均在本样例覆盖范围之外。第二张 die 仅参与选卡探针，池用例在第一张 die 上运行。

## 证据指针

- [机器可判结果](evidence/summary.json)记录用例计数、加载位置断言、镜像 ID 和版本锚。
- 原始产物完整保留，包括 [JUnit](evidence/junit.xml)、[pytest 日志](evidence/pytest.log)及[加载位置证据](evidence/imports.json)。
- 完整入口日志与设备读数在 910c-11 的 `/tmp/pool-ascend910c-20261218-213829-v5qCgd/`，
  含入口日志、pytest 日志、JUnit、两次加载位置断言和宿主设备前后读数。
- 运行环境与镜像版本来源见[环境说明](env/README.md)。

<!-- changelog: 2026-11-15 新建（S4-A 验收样例一，模板首件）。
     2026-11-15 真机窗口尝试：run.sh 未跑成——机器全 16 die 被并存带卡容器映射（npu-eval：2-15；
     flagos-op-ascend-daizijian：0-1），非特权容器 open die 一律 EBUSY、torch_npu device_count=0
     （die 0/1 与 10/11 各试一次；privileged 对照可枚举 16 卡）。诊断与 up.sh --strict 两次全绿
     记录：910c-11 /tmp/s4-env2-20261115/。待空闲窗口后重跑本样例。
     2026-11-15 真机窗口补验完成：占用者已释放，die 10/11（daizijian 空壳容器共存）；
     --strict 全绿、11/11 pass、summary PASS、down 后 die 回落基线、容器删净。同笔修
     容器侧 runner 第三处潜伏缺陷：torch 2.10 裸 import torch_npu 不接管 torch.cuda
     （夹具 is_available()=False → 全量 skip），改为预导入 transfer_to_npu 后起 pytest。
     2026-11-15 载体口径核实（收尾件）：比对 FM dev-1.0@58e60a9 的 tests/README 备注
     （test_pool_realcard.py=旧 CUDA 草稿、禁作昇腾结果）与昇腾正式入口
     （test_pool_ascend_realcard.py / test_pool_device_context_ascend_realcard.py，各 3 个
     有界生命周期用例）——与 11 用例不同构亦非超集（不同物），裁定维持本样例载体不变、不切换。
     事实链更正一处：STATUS.md 矩阵昇腾池格锚的是 ascend-pool-lifecycle 证据（正式入口产物），
     链接 test_pool_realcard.py 的是寒武纪 MLU 格（建议交 FM 线与设备方向复核该链接口径）。
     FM tests/README 过时备注未改（FM 文档由 FM 线自修）。正文新增「载体口径」条（现状-only）。 -->
