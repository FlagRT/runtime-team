# B 组 · 团队训练基座内的推理（同精度 BF16 组件开关对照）

引用 [ascend-train-comm/v3/env/v2](../../../../images/ascend-train-comm/v3/env/v2/env.baseline.yaml)。按[归档说明](../../../../images/ascend-train-comm/v3/ARCHIVE.md)取得训练镜像，载入前核对归档 SHA-256。另需 FlagCX 62fe6153、可访问的华为昇腾官方 CANN PyPI 源（`cann-shmem`）以及 GitHub 子模块源。团队脚本按版本和 wheel 摘要安装 1.6.0。FlagCX 的 editable 构建会按 gitlink 获取 googletest e90fe248 与 nlohmann/json a0e9fb1e，需预留网络和编译时间。

Compose 要求 TRAIN_DIE_A/B 映射两枚不同的空闲 die。推理进程设置 ASCEND_RT_VISIBLE_DEVICES=0，检查仅见一枚且对应第一枚物理 die。遵循团队 Route A 约定，不在主路径导入 Torch-FL。

[正式配置](../scripts/components.yaml)在同一容器、同一物理 die、同一 BF16 精度和同一 FlagTree 3.5.1 编译器下，比较 `flaggems: off` 与 `flaggems: on (include: [mul, rsqrt])` 的逐层与 `<root>.layers.0` 算子精度差异，使用 `compare.declare: auto` 自动推导差异声明。
