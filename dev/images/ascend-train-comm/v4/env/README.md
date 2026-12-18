# 昇腾 910C 训练镜像 v4 的运行环境

[运行环境 v0](v0/docker-compose.yml)包含启动装配和[运行环境基线](v0/env.baseline.yaml)，
引用[固化镜像基线](../image.baseline.yaml)。`mounted_repos` 只登记 FlagCX，`env_packages` 为空。

| 包或组件 | 生效来源 |
|---|---|
| 设备执行上下文 0.4.0 | 镜像内固化的 `flagos-device-context` wheel |
| 显存池管理器 0.3.0 | 镜像内固化的 `flagmemory` wheel |
| 框架接入 0.4.0 | 镜像内固化的 `flagrt-framework-adapter` wheel |
| cann-shmem 1.6.0 | 镜像内固化的 `cann-shmem` wheel |
| FlagCX | 宿主干净检出挂载到容器内，以 `pip-editable` 启用基线锁定的昇腾通信修复提交。镜像自带的 FlagCX 提交不含该修复。 |

四个固化包直接由镜像提供。环境层的同名安装会覆盖镜像内的包，约束见[环境规范](../../../../ENV-SPEC.md) §3.3。

启动前核对 FlagCX 提交与工作区，并确认宿主执行账号可读取既有工作副本及其 Git 配置。装配后的属主和 Git 元数据限制见[发版说明的已知限制](../../../../../docs/基座发版说明-20261218-昇腾训练.md#已知限制)。
选择 HBM 处于驱动基线且零计算进程的两张 die，逐张从单 die 容器实测打开设备节点。共享所选 die 的并存容器内有活跃 NPU 进程时停止样例。

从仓根启动并核对运行环境：

```bash
TRAIN_DIE_A=<空闲 die> TRAIN_DIE_B=<另一张空闲 die> \
  bash dev/lib/up.sh dev/images/ascend-train-comm/v4/env/v0 --strict
```

FlagCX 装配完成后容器进入 `healthy`。用 `docker logs flagrt-train-v4-env-v0-910c` 查看装配日志。

运行环境显式使用 `runc`，厂商默认运行时的自动挂载不生效，容器中无法运行宿主 `npu-smi`。宿主侧读取设备状态，容器侧开设备探针负责验证设备可打开并能被 PyTorch 枚举。确需在容器内运行诊断命令时，按[环境目录规范](../../../../ENV-SPEC.md#32-运行环境目录)晋升为新的运行环境修订。
