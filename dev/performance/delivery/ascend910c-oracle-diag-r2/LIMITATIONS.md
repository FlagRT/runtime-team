# 本批限制与解除条件

| 适用版本 | 当前证据边界 | 解除条件 |
|---|---|---|
| FlagPerf `2a4d0197`，F02 `mode: compare` | `flagprof run <compare.yaml> --check` 在 `dependencies.py:77` 访问 `side['profile']` 触发 `KeyError: 'profile'`；本批按官方 `usage.md` 改用 `--dry-run --json` 预检，未改动固定提交 | 在后续 `FlagPerf` 版本修复 `dependencies.py` 对 `compare` 模式顶层 `profile` 的读取，并补充回归测试后恢复 `--check` 预检 |
| 官方镜像 `2e56022ae5b3`，推理 `v1/env/v2`，F02 A 组 | 仅验证 910C 同机跨精度（FP32 参考 vs BF16 候选）与单条固定文本；不含 NVIDIA A100 跨厂商参考。跨精度下纯算子重放因 `dtype` 不同标为 `replay_identity` | 在 A100 节点生成同输入参考 Store 并通过 `existing_run` + `declare: [device, software, compiler]` 接入跨厂商对照；算子重放在 F06 同精度有差异场景下另立样例 |
| 团队镜像 `e13a15d0d02b`，训练 `v3/env/v2`，F02 B 组 | 需两枚空闲 die 及外网源（`cann-shmem` / FlagCX 子模块）启动基座；沿用 Route A 不导入 Torch-FL；FlagGems 白名单仅含 `mul`、`rsqrt`，且前期试跑观测到首次 autotune 偶发 `sin` 归零与 NaN 现象 | 算子/编译方向排查并修复 FlagTree 3.5.1 + FlagGems `libentry` 事件计时 autotune 稳定性，经多次独立冷启动重复验证后再扩白名单 |
| 官方镜像 `2e56022ae5b3`，推理 `v1/env/v2`，F03 | 容器内缺少 `npu-smi` 可执行文件，自动降级为 DSMI 驱动接口（`libdrvdsmi_host.so`），可采 HBM、温度、健康码与 AI Core 活跃度，但 `power.draw` 与 `process.device_memory` 不可用；本批矩阵不把 F05 纳入达标 | 若需板级功率域与进程级设备显存，在具备 DCMI/npu-smi 权限的宿主机运行 `flagprof watch start` 并将监控目录挂载入容器，另立 F05 专项样例复验 |
| FlagPerf `2a4d0197`，F03 停滞诊断 | 使用确定性小矩阵投影负载验证停滞检出、目标自恢复后告警解除、退出回执与离线重放；未覆盖 OOM、TP2 通信超时注入、调度器自动重试、节点隔离与长稳运行 | 故障恢复动作与调度/设备上下文方向联调后另立端到端恢复样例；OOM 与 TP2 通信超时在对应单/双卡环境中单列验收 |
| 移交状态 | 本地阶段包（`dev-zkm` 本地提交，未推送远端） | 审阅接口、范围与脱敏补丁，按协调仓 PR 流程合入 `dev-1.0` 后登记正式合入提交号 |
