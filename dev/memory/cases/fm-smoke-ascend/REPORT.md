# 验收样例 · fm-smoke-ascend —— FlagMemory 池冒烟（昇腾 910C）

> 规范：[`dev/images/CASE-TEMPLATE.md`](../../../images/CASE-TEMPLATE.md) §0（四件套）。

## 用途与判据

- **验收对象**：FlagMemory v0.3.0 池核心语义在昇腾 910C 真卡上的最小功能面。
  判据载体 = FM 仓 `tests/pool/test_pool_ascend_realcard.py`（3 用例：真分配与跨流依赖 /
  复用拒绝旧租约 / 借用方保护；有界预算安全契约，累计分配上限 64MiB）。
- **运行环境**：[昇腾 910C 训练固化镜像的运行环境](../../../images/ascend-train-comm/v4/env/v0/)。
  装配和版本来源见[环境说明](env/README.md)。
- **单入口**：`TRAIN_DIE_A=<die> TRAIN_DIE_B=<die> bash dev/memory/cases/fm-smoke-ascend/run.sh`
  （执行前核对两张 die 的 HBM 为驱动基线且零计算进程，并逐张通过开设备探针；
  容器内设备 0 对应 `TRAIN_DIE_A`）。

## 判据表

| 判定项 | 判据 | 固化镜像结果 |
|---|---|---|
| 环境核对 | 严格核对运行环境基线并确认容器实际镜像 | 启动前后各 2 PASS / 0 FAIL，容器实际镜像与镜像基线一致 |
| 版本面 | 容器内 `flagmemory.__version__ == "0.3.0"`，核对镜像内包加载位置 | 收集前与用例前均通过，搜索路径遮蔽项为空。cann-shmem 的 Python 入口在 pytest 会话收尾实测导入，路径与 wheel 记录一致 |
| 功能面 | `test_pool_ascend_realcard.py` 3/3 pass（0 fail / 0 error / 0 skip） | **3/3 pass**，0 fail、0 error、0 skip |
| 机器可判 | 结果为 PASS，入口退出码为 0 | 结果为 PASS，入口退出码为 0，判定行 `overall: PASS` |

判定表对应本目录归档的真卡原始产物。
2026-12-18 在 910c-11 以 `TRAIN_DIE_A=2`、`TRAIN_DIE_B=7` 执行。
die 2 与 die 7 分别通过单 die 容器开设备探针，`torch_npu.npu.device_count()` 均为 1。
池用例使用容器内设备 0。通信库沿用宿主既有工作副本，容器装配前后基线核对均通过。测试来自 FlagMemory 提交 `58e60a94929e8920166fe634b1709290fef1bf4f`。

## 覆盖范围

- 本证据包覆盖昇腾 910C 单 die 的显存池冒烟 3 条，以及四个固化 Python 包的加载位置与版本。
- 未覆盖设备执行上下文与框架接入的功能用例，两者只核对装配面。cann-shmem 原生库功能、
  通信库集合通信和跨卡功能用例均在本样例覆盖范围之外。第二张 die 仅参与选卡探针，池用例在第一张 die 上运行。

## 证据指针

- [机器可判结果](evidence/summary.json)记录用例计数、加载位置断言、镜像 ID 和版本锚。
- 原始产物完整保留，包括 [JUnit](evidence/junit.xml)、[pytest 日志](evidence/pytest.log)及[加载位置证据](evidence/imports.json)。
- 完整入口日志与设备读数在 910c-11 的 `/tmp/fm-smoke-ascend-20261218-213942-wzZOCO/`，
  含入口日志、pytest 日志、JUnit、两次加载位置断言和宿主设备前后读数。

<!-- changelog
2026-11-18 首建
2026-11-19 首次真机执行全绿（910c-11 die0/1）
2026-11-19 按审核意见去除教学性说明，保持标准样例形态
-->
