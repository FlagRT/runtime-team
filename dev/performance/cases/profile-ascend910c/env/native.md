# A 组 · 华为昇腾官方推理基座

引用 [ascend-infer-vllm/v1/env/v2](../../../../images/ascend-infer-vllm/v1/env/v2/env.baseline.yaml)，镜像为 [v0.20.2rc1-a3](../../../../images/ascend-infer-vllm/v1/image.baseline.yaml)，通过团队登记的 registry digest 获取，启动前核对本机 ID。挂载 flagos-device-context 和 FlagMemory。INFER_DIE 仅映射一枚空闲 die。

[配置](../scripts/native.yaml)沿用厂商编译器，关闭 FlagGems，使用原生 torch_npu.profiler。此组提供正式推理环境的验收结论。
