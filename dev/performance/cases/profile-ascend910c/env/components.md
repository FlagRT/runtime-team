# B 组 · 团队训练基座内的推理

引用 [ascend-train-comm/v3/env/v2](../../../../images/ascend-train-comm/v3/env/v2/env.baseline.yaml)。按[归档说明](../../../../images/ascend-train-comm/v3/ARCHIVE.md)取得训练镜像，载入前核对归档 SHA-256。另需 FlagCX 62fe6153、可访问的华为昇腾官方 CANN PyPI 源（`cann-shmem`）以及 GitHub 子模块源。团队脚本按版本和 wheel 摘要安装 1.6.0。FlagCX 的 editable 构建会按 gitlink 获取 googletest e90fe248 与 nlohmann/json a0e9fb1e，需预留网络和编译时间。

Compose 要求 TRAIN_DIE_A/B 映射两枚不同的空闲 die。推理进程设置 ASCEND_RT_VISIBLE_DEVICES=0，检查仅见一枚且对应第一枚物理 die。无训练、双卡并行或通信负载。

[独立探针](../scripts/check_components.py)先在新进程禁用后端自动加载，导入 Torch-FL 并在 flagos:0 分配张量。仅在确认 torch_fl_shim 缺失华为昇腾官方 profiler（`torch_npu.profiler`）后以专用返回码 42 启动双组件路径。其他异常中止。若后续基座补齐接口，需要另测三组件路径并更新判据。

[正式采集](../scripts/components.yaml)用全新进程加载原生 torch_npu，显式打开 FlagTree 与 FlagGems 的 mul、rsqrt 白名单。核对实际路由和 JIT 调用。结果用于补充说明工具可观测的组件行为。
