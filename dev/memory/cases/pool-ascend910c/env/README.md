# 昇腾 910C 训练固化镜像运行环境

样例直接引用[训练固化镜像的运行环境](../../../../images/ascend-train-comm/v4/env/v0/)。
执行前后用基线工具核对镜像 ID、FlagCX 挂载路径和修复提交。Compose 只映射
`TRAIN_DIE_A` 与 `TRAIN_DIE_B`，测试使用容器内设备 0（对应 `TRAIN_DIE_A`）。
启动时等待 FlagCX 装配完成。宿主侧使用环境基线登记的干净工作副本，执行账号须能读取 Git 配置。本环境的 FlagCX 仍以读写挂载和可编辑安装装配，容器内以 root 构建时可能在宿主源码树留下 root 属主产物。

| 核对项 | 来源 |
|---|---|
| 镜像 ID、FlagCX 提交 | [运行环境基线](../../../../images/ascend-train-comm/v4/env/v0/env.baseline.yaml) |
| 显存池管理器、设备执行上下文、框架接入、cann-shmem 的固化版本 | [镜像基线](../../../../images/ascend-train-comm/v4/image.baseline.yaml) 的 `baked_packages` |
| 测试代码 | FlagMemory [发布标签 v0.3.0](https://github.com/FlagRT/FlagMemory/releases/tag/v0.3.0) 对应提交 `58e60a94929e8920166fe634b1709290fef1bf4f` 的测试文件及 pytest 配置，实际提交记入验收证据 |

运行环境层包为空。样例将 FlagMemory 组件仓只读挂载到 `/workspace/FlagMemory`，
容器设 `PYTHONSAFEPATH=1`，pytest 使用 `--import-mode=importlib`。夹具发现范围从
`tests/pool` 开始，池用例及池夹具的同目录助手通过 `PYTHONPATH` 显式可见。收集前与用例执行前
各核对一次加载位置、版本与搜索路径，并写入机器可判结果。pytest 会话收尾额外记录 cann-shmem 的 Python 入口实际导入路径，原生库状态随证据保留。容器缺 pytest 时按需安装。

作为发版证据的验收，组件仓检出必须等于该组件的发布提交。样例入口将实际 HEAD 与登记的发布提交逐字核对，
不一致时列出实际与预期提交并退出。默认从工作区根下的 `FlagMemory` 读取测试，也可用
`FLAGMEMORY_TEST_REPO` 指定符合上述要求的组件仓工作副本。
执行前选择两张 HBM 处于驱动基线且无计算进程的 die。用相同固化镜像逐张确认：
临时容器只映射该 die 及三个公共设备节点，能打开设备节点，且
`torch_npu.npu.device_count()` 返回 1。驱动未启用容器共享时，已被其他容器持有的 die
可能拒绝新容器打开，即使宿主看不到计算进程。共享所选 die 的并存容器有活跃 NPU 进程时停止样例。

实测选卡与用例计数见[样例报告](../REPORT.md)及[机器可判结果](../evidence/summary.json)。
