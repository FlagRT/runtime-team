# 昇腾 910C 训练固化镜像运行环境

样例直接引用[训练固化镜像的运行环境](../../../../images/ascend-train-comm/v4/env/v1/)。
执行前后用基线工具核对镜像 ID、FlagCX 挂载路径和修复提交。Compose 只映射
`TRAIN_DIE_A` 与 `TRAIN_DIE_B`，测试使用容器内设备 0（对应 `TRAIN_DIE_A`）。
启动时等待 FlagCX 装配完成。

| 核对项 | 来源 |
|---|---|
| 镜像 ID、FlagCX 提交 | [运行环境基线](../../../../images/ascend-train-comm/v4/env/v1/env.baseline.yaml) |
| 显存池管理器、设备执行上下文、框架接入、cann-shmem 的固化版本 | [镜像基线](../../../../images/ascend-train-comm/v4/image.baseline.yaml) 的 `baked_packages` |
| 测试代码 | FlagMemory 发布提交 `58e60a94929e8920166fe634b1709290fef1bf4f` 的测试文件及 pytest 配置 |

运行环境层包为空。样例从发布提交归档测试文件与 pytest 配置，只读挂载到
`/opt/flagmemory-tests`。pytest 会把测试目录加入 Python 搜索路径，因此挂载含
`flagmemory/` 的源码仓根会遮蔽镜像内的 wheel。加载位置在 pytest 收集前与用例执行前
各核对一次，并写入机器可判结果。容器缺 pytest 时按需安装。

离线复跑可将 `FLAGMEMORY_TEST_REPO` 指向含该发布提交的独立 Git 仓。
执行前选择两张 HBM 处于驱动基线且无计算进程的 die。用相同固化镜像逐张确认：
临时容器只映射该 die 及三个公共设备节点，能打开设备节点，且
`torch_npu.npu.device_count()` 返回 1。驱动未启用容器共享时，已被其他容器持有的 die
可能拒绝新容器打开，即使宿主看不到计算进程。共享所选 die 的并存容器有活跃 NPU 进程时停止样例。

实测选卡与用例计数见[样例报告](../REPORT.md)及[机器可判结果](../evidence/summary.json)。
