# A 组 · 华为昇腾官方推理基座（跨精度 FP32 vs BF16）

引用 [ascend-infer-vllm/v1/env/v2](../../../../images/ascend-infer-vllm/v1/env/v2/env.baseline.yaml)，镜像为 [v0.20.2rc1-a3](../../../../images/ascend-infer-vllm/v1/image.baseline.yaml)，通过团队登记的 registry digest 获取，启动前核对本机 ID。挂载 flagos-device-context 和 FlagMemory。INFER_DIE 仅映射一枚空闲 die。

[配置](../scripts/native.yaml)沿用厂商编译器、关闭 FlagGems，在同一 910C 物理 die 上用固定输入对比 `float32` 参考侧与 `bfloat16` 候选侧，显式声明 `compare.declare: [dtype]`，采集全部层边界及 `<root>.layers.0` 内全部算子输入输出。
