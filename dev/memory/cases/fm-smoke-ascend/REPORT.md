# 验收样例 · fm-smoke-ascend —— FlagMemory 池冒烟（昇腾 910C）

> 规范：[`dev/images/CASE-TEMPLATE.md`](../../../images/CASE-TEMPLATE.md) §0（四件套）。

## 用途与判据

- **验收对象**：FlagMemory v0.3.0 池核心语义在昇腾 910C 真卡上的最小功能面。
  判据载体 = FM 仓 `tests/pool/test_pool_ascend_realcard.py`（3 用例：真分配与跨流依赖 /
  复用拒绝旧租约 / 借用方保护；有界预算安全契约，累计分配上限 64MiB）。
- **运行环境**：[昇腾 910C 训练固化镜像的运行环境](../../../images/ascend-train-comm/v4/env/v1/)。
  装配和版本来源见[环境说明](env/README.md)。
- **单入口**：`TRAIN_DIE_A=<die> TRAIN_DIE_B=<die> bash dev/memory/cases/fm-smoke-ascend/run.sh`
  （选卡纪律：npu-smi 挑零计算进程 die；容器内 0 号设备 = TRAIN_DIE_A）。

## 判据表

| 判定项 | 判据 | 固化镜像结果 |
|---|---|---|
| 环境核对 | 严格核对运行环境基线并确认容器实际镜像 | 未执行 |
| 版本面 | 容器内 `flagmemory.__version__ == "0.3.0"`，核对镜像内包加载位置 | 未执行 |
| 功能面 | `test_pool_ascend_realcard.py` 3/3 pass（0 fail / 0 error / 0 skip） | 未执行 |
| 机器可判 | 结果为 PASS，入口退出码为 0 | 未生成固化镜像结果 |

固化镜像的池生命周期套件因容器无法枚举设备而全量跳过，验收序列停在
[池生命周期样例](../pool-ascend910c/REPORT.md)，池冒烟尚未启动。

## 证据指针

- [历史机器可判结果](evidence/summary.json)记录旧运行环境在 2026-11-19 的结果，
  镜像 ID 前缀为 `e13a15d0d02b`。
- 样例运行时的完整日志留在执行机 `/tmp/fm-smoke-ascend-*/`。

<!-- changelog
2026-11-18 首建
2026-11-19 首次真机执行全绿（910c-11 die0/1）
2026-11-19 按审核意见去除教学性说明，保持标准样例形态
-->
