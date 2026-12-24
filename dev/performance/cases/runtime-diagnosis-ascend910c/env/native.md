# 华为昇腾官方推理基座

引用 [ascend-infer-vllm/v1/env/v2](../../../../images/ascend-infer-vllm/v1/env/v2/env.baseline.yaml)，镜像为 [v0.20.2rc1-a3](../../../../images/ascend-infer-vllm/v1/image.baseline.yaml)，通过团队登记的 registry digest 获取，启动前核对本机 ID。挂载 flagos-device-context、FlagMemory 及宿主机只读驱动目录 `/usr/local/Ascend/driver`。`INFER_DIE` 仅映射一枚空闲 die。

容器内通过 `flagprof telemetry check --vendor ascend --devices <INFER_DIE> --json` 核对真实设备遥测源（优先 `npu-smi`，容器内不可用时自动切换容器安全的 `dsmi / libdrvdsmi_host.so`）。目标脚本在容器内绑定逻辑 `npu:0`，通过 ACL 核对对应物理 die 与节点监控清单一致。
