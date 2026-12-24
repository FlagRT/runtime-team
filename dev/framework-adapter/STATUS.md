# 框架接入与安全回退

2026-12-23 · 顾宬（cgu135）。**[0.4.0 正式组件](https://github.com/FlagRT/framework-adapter/releases/tag/framework-adapter-v0.4.0) 已在昇腾 910C 训练 v4、推理 v2 镜像完成单卡接入与回退验证。** [制品锁](package.lock.json)记录 wheel、源码包、SHA-256、精确提交与复建环境。

[Qwen3-Embedding 验收样例](examples/README.md) · [实测报告及逐组数据](docs/ascend-acceptance-20261223.md)。18 组对照中训练逐步 loss 与检索排名均与原生一致，5 项挂载耗时增幅按中位数计算最高为 2.78%，个别轮次超过 3%。验证范围为 PyTorch eager 保留原生路径，不含新算子替换、vLLM 服务或多卡。昆仑芯、平头哥不沿用本次结论。

## 本轮镜像

- 昇腾 910C、平头哥 PPU、昆仑芯 P800 使用同一个 `flagrt_framework_adapter-0.4.0-py3-none-any.whl`。Python ≥3.10，宿主需预装 PyTorch 及对应设备环境。离线安装前按锁校验，安装后同时核实分发版本和 `flagrt_adapter.attach`。使用[发布提交的源码](https://github.com/FlagRT/framework-adapter/tree/99902b5112f87bec6a44ae4157bd8001bf4ddcfe/v0.4)时只从 `v0.4/` 构建，该标签根目录仍为 0.3。
- 组件支持 PyTorch eager 的训练和推理；按实例绑定，退出恢复。未配置或未满足能力规则时保留原生，执行中异常报错停止。0.4.0 通过 20 项本机 CPU 测试（含双进程 Gloo DDP），从源码包重建的 wheel 与附件一致。CPU 测试不替代真机验收。
- **910C 文本 Qwen 保留原生 RMSNorm。** 预览版点名 FlagGems 时，默认异步训练曾报索引越界。绕过框架直调未复现该报错，根因未定，不放行。见[预览版对照与限制](https://github.com/FlagRT/runtime-team/blob/eb2e8b470e0c1a1c29524567132443ccf9aa235f/dev/framework-adapter/docs/framework-20261216.md)。
- **PPU 不叠加本方向的 [9 月旧补丁](patches/vllm-plugin-FL-safe-fallback.patch)。** 0.4.0 不依赖 vLLM 插件。公共插件的[池化修复](https://github.com/FlagRT/vllm-plugin-FL/commit/0c833a4c9898048ff95f35b364f76e5b99b98646)只改 `vllm_fl/worker/worker.py`，旧补丁仅涉及 dispatch 及测试。在含该修复的 [dev-1.0 快照](https://github.com/FlagRT/vllm-plugin-FL/tree/039fb46b7d064ef8600fde190f90de7d82670d6a)上 `git apply --check` 通过，无文本冲突。未应用补丁或做两者运行时联测。

## 累计成果总览：模型 × 三平台

[此前六款模型实测](https://github.com/FlagRT/runtime-team/blob/eb2e8b470e0c1a1c29524567132443ccf9aa235f/dev/framework-adapter/docs/top6-training-20261209.md)：18/18 有原生训练记录，其中 15/18 有真实样本短训与原生回退对照，其中 9/18 至少一项算子完成替换验证。只对当时的输入、版本和调用点成立，不继承为 0.4.0 的硬件放行规则。

| 模型 | 昇腾 910C | 昆仑芯 P800 | 平头哥 PPU |
|---|---|---|---|
| ESMM | sigmoid 通过 | sigmoid 通过 | sigmoid 通过 |
| DLRM | ReLU 通过 | ReLU 通过 | ReLU 通过 |
| PLE | sigmoid 通过 | sigmoid 通过 | 原生对照通过，替换首步梯度有差异 |
| Qwen3-Embedding-0.6B | 原生对照通过，RMSNorm 未放行 | 原生对照通过，替换首步梯度有差异 | 短训对照通过，公共配置原生有波动 |
| Qwen3-VL-Embedding-8B | 指定语言层 SiLU 通过 | 原生对照通过，重算未命中 | 短训对照通过，五步复核见下 |
| OneRec-8B | 随机输入双卡 | 随机输入双卡 | 随机输入双卡 |
| 至少一项替换通过 | 4/6 | 3/6 | 2/6 |

原生对照指关闭或不具备资格时走原生，与直接跑原生比较。OneRec-8B 用真权重和随机 token 验证双卡训练流程，不代表真实推荐质量，也不计为 1.7B 的结果。

## 平头哥两项复核（12-16 已提交）

[复核报告](https://github.com/FlagRT/runtime-team/blob/eb2e8b470e0c1a1c29524567132443ccf9aa235f/dev/framework-adapter/docs/framework-20261216.md) · [实测摘录](https://github.com/FlagRT/runtime-team/blob/eb2e8b470e0c1a1c29524567132443ccf9aa235f/dev/framework-adapter/docs/evidence-20261216/ppu-review.json)

- **图文 Qwen**：同批 COCO 样本跑 5 步，缺审核时 1,440 次 SiLU 均走原生。20 个微批的 loss 与直接原生一致，但第 5 步投影权重及两处梯度最大值仍有差异，不能归因于算子替换。
- **OneRec-8B**：同一 BF16 输入 5.9375，原生 SiLU 输出 5.90625，直调 FlagGems 和经框架调用均为 5.9375。绕开框架也可复现，不据此推断模型质量。两项均保留原生，复核完成不代表算子已修复。

[11-04 状态及当时的 dev3 证据](https://github.com/FlagRT/runtime-team/blob/fa9b034baf51d7f16cc692a767b1f87c104ff841/dev/framework-adapter/STATUS.md)仅供历史复现。
