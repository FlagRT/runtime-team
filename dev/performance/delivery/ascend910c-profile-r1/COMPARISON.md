# 同一条输入在两种 910C 环境下的采集结果

**能观察到组件实际执行。** FlagGems 命中 1,527/7,424 次（mul 1,188，rsqrt 339），FlagTree 记录 460 次 Python JIT 入口调用。这次验证支持用 FlagPerf 查组件路由和设备热点。两组使用不同镜像，且包含首次执行和插桩开销，无法从两组时间差估计单个组件的加速效果。

两组在 npu1-25 的 910C 物理 die 0 上串行执行。使用同一份 Qwen3-Embedding-0.6B，输入 `FlagPerf inference quickstart sample.`，batch 1、BF16、eager、预热 0、前向 3 次、重复 1 次。每次输出为有限的 1 × 1024 向量。输入与权重指纹一致。

| 观察项 | A 华为昇腾官方推理基座 | B 训练基座内的推理 |
|---|---|---|
| Torch 后端 | 原生 npu | 原生 npu，Torch-FL 仅在前置探针启用 |
| 编译器身份 | vendor 3.2.0 | flagtree 3.5.1 |
| FlagGems | 关闭，路由统计不适用 | 只允许 mul 和 rsqrt |
| 设备记录及其时长和 | 6,028 条，46.68968 ms | 6,946 条，176.28636 ms |
| 项目调用关联率 | 33.11% | 27.93% |
| Transformer 层有设备证据 | 28/28 | 28/28 |

本表只引用交付副本的同轮复验。前期试跑的 JIT 入口与设备事件数有变化，复跑时按实际身份、正时长、有效路由和证据完整性判定，不固定事件条数。

## 分三步读 B 组

1. **看后端。** 独立探针返回 flagos，成功分配 flagos:0 张量。torch_npu 的模块来源为 torch_fl_shim，访问 profiler 返回 AttributeError。新进程恢复原生 torch_npu，完整运行 perf。三组件联合采集未通过，B 组的达标范围为双组件。
2. **看算子路由。** 判定范围内 7,424 次调用中，有 1,527 次命中（20.57%），3,827 次排除（策略 3,342、设备不支持 485），2,070 次回退（未注册 2,070），错误 0，路由表不一致 0。分母包含白名单外算子。按 route.coverage 的 impl、reason 和 calls 可复算。
3. **看设备执行。** perf.device 的 coverage.groups 中 509 条设备事件带 hit 路由。路由调用、Python JIT 入口、设备事件各有计数口径，一个调用可能发射多个内核，也可能缺少关联。JIT 入口次数不能当作编译次数。

[A 摘要](../../cases/profile-ascend910c/evidence/native/summary.json)与[B 摘要](../../cases/profile-ascend910c/evidence/components/summary.json)记录实际身份、时间和覆盖分母。[验收报告](../../cases/profile-ascend910c/REPORT.md)列出两组热点和 28 层对应数据。
