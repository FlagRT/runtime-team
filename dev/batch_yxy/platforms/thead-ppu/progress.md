# FlagScheduler 平头哥 PPU 功能测试报告

2026 年 12 月 17 日，在 ai-server 的单张 PPU-ZW810E（宿主 PPU1，96 GiB）上，Qwen3-Embedding-0.6B 经两个 vLLM 后端各完成 3 条请求。每条请求均按 ID 返回一个 1024 维向量，所有元素均为有限值。**复现该结果需要挂载修复后的 pooling worker。**

[适配代码 b3aa5b6](https://github.com/FlagRT/FlagScheduler/commit/b3aa5b6b0d44538c1935451d4aec4a0f4d6a363f) · [检查结果与引擎选中记录](data/verification-20261217.json)

## 验证结果

| 检查 | 结果 | 覆盖范围 |
| --- | --- | --- |
| 官方全量单测 | 421 通过，12 跳过，0 失败 | 包含 0.24 版本识别及预填充限流参数透传 |
| 服务切片 | PASS | 核心 394 通过、11 跳过，服务 28/28，派发边界复现通过 |
| 离线真实调度器 | 71/71 | 原生、记录对照、自定义三组，覆盖同步与异步、FCFS 与优先级、分块预填充和 KV 预算 |
| torch-predict 真机 | 12/12，NodeRuntime 48/48 | DeepFM、DIN、MMoE 的 FP32 对 CPU 最大绝对差分别为 6.56e-7、1.19e-7、5.96e-8，FP16 输出均在 [0, 1] 内 |
| vllm-embed | 3/3 | 真实权重，外层组批调用 |
| vllm-engine | 3/3 | 真实权重，同步 FlagScheduler，逐请求提交 |

全量单测和服务切片包含重叠用例，分别计数。真机引擎第一步选中 r0，第二步依次选中 r2（3 token）和 r1（7 token）。这次记录确认了自定义类生效。策略与原生调度的差异由离线三组对照验证。本轮未评估向量精度、吞吐收益或多卡表现。

## 故障与复测条件

使用镜像 `flagrelease_ppu_vllm024_gems_540:1012`（ID `6cd05dcdcf30`），PyTorch `2.11.0+v0.1.0.ppu2.1.0.oe`，vLLM `0.24.0+empty`，vllm-plugin-fl `0.3.0rc2.post3`。测试按阶段执行，交付提交包含这些适配修改。

1. 原版本锁拒绝 vLLM 0.24。检查等待队列接口后加入 0.24.0，并透传 EngineCore 新增的 `throttle_prefills` 参数。自定义 binding 锁定完整版本 `0.24.0+empty`。
2. 原镜像的 WorkerFL 将异步 pooling 输出误判为流水线中间张量，首个请求触发断言。在宿主代码仓运行 `bash scripts/ppu/prepare_pooling_worker.sh`，将输出的文件只读挂载到容器内 `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py`。每次新建容器都要挂载。镜像本身仍含原始插件。
3. 该镜像的离线检查也依赖平台插件初始化。用 `ppu-smi` 确认卡空闲后仅映射单卡，取消显式空值的 `VLLM_PLUGINS`，允许检查程序选择 `fl`。在容器仓库根目录执行 `bash scripts/test_flagscheduler.sh` 和 `python scripts/verify_service_slice.py --offline --with-vllm-scheduler`。

## 证据位置

ai-server 的 `/home/xianyiyuan/fgw/FlagScheduler/.tmp/` 下，`ppu-check.json` 记录 PyTorch 真机核对。其余复测文件在 `ppu024-E4rbqT/`，包括 `regression2.log`、`slice4/summary.json`、`embed.log`、`engine2.log` 和 `engine-trace/qwen-embed.jsonl`。其中 `engine.log` 是修复限流参数前的失败记录。
