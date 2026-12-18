# 昇腾 910C 训练镜像 v4 的运行环境

- [运行环境 v1](v1/docker-compose.yml)包含启动装配和[运行环境基线](v1/env.baseline.yaml)，待真卡验收。
- [验收装配草案](../demo/docker-compose.yml)待真卡验收。验收档案按实际使用的配置冻结。

两个目录引用同一份[固化镜像基线](../image.baseline.yaml)。`mounted_repos` 只登记 FlagCX，`env_packages` 为空。

| 包或组件 | 生效来源 |
|---|---|
| 设备执行上下文 0.4.0 | 镜像内固化的 `flagos-device-context` wheel |
| 显存池管理器 0.3.0 | 镜像内固化的 `flagmemory` wheel |
| 框架接入 0.4.0 | 镜像内固化的 `flagrt-framework-adapter` wheel |
| cann-shmem 1.6.0 | 镜像内固化的 `cann-shmem` wheel |
| FlagCX | 宿主干净检出挂载到容器内，以 `pip-editable` 启用基线锁定的昇腾通信修复提交。镜像自带的 FlagCX 提交不含该修复。 |

四个固化包直接由镜像提供。环境层的同名安装会覆盖镜像内的包，约束见[环境规范](../../../../ENV-SPEC.md) §3.3。

启动前核对 FlagCX 提交与工作区。选择 HBM 处于驱动基线且零计算进程的两张 die，优先选未被并存容器映射的 die。空壳容器可共存。并存带卡容器内有活跃 NPU 进程时停止样例。

从仓根启动并核对运行环境：

```bash
TRAIN_DIE_A=<空闲 die> TRAIN_DIE_B=<另一张空闲 die> \
  bash dev/lib/up.sh dev/images/ascend-train-comm/v4/env/v1 --strict
```

FlagCX 装配完成后容器进入 `healthy`。用 `docker logs flagrt-train-v4-env-v1-910c` 查看装配日志。
