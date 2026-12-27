# 框架接入与安全回退

## 2026-12-27 · 组件与验收材料

正式版仍是 [0.4.0 安装包](https://github.com/FlagRT/framework-adapter/releases/tag/framework-adapter-v0.4.0)（[制品锁](package.lock.json)）。[单卡样例](examples/README.md)与[三平台训练、检索对照](docs/三平台训练与检索对照-20261226.md)覆盖昇腾 910C、昆仑芯 P800、平头哥 PPU，共 54 组，测的是保留原生时的接入开销。FSDP 分片训练不在本次验收范围。

- 版本和环境：[六套镜像兼容矩阵](https://github.com/FlagRT/framework-adapter/blob/98c977bce42a8de5594bd1ce04490d0a34db45f3/v0.4/src/flagrt_adapter/stacks.json)。列入矩阵不等于已验证，部署决策还要核对阶段及版本。
- 接入方式：[算子注册、库替换、版本补丁的方案和接口约定](https://github.com/FlagRT/framework-adapter/tree/cfbdd8e8f28857fab94e2841651401ea2e86457e/docs)，供评审。
- 优先调用与回退：[此前六款模型逐项实测](https://github.com/FlagRT/runtime-team/blob/eb2e8b470e0c1a1c29524567132443ccf9aa235f/dev/framework-adapter/docs/top6-training-20261209.md)、[P800 推荐模型配对替换](docs/三平台训练与检索对照-20261226.md#050昆仑芯-p800-真卡配对替换)、[三级安全回退规则](docs/三级安全回退方案与判定规则-20261226.md)。不同版本的试验结果不作为新环境的默认放行依据。

## 开发原型与实测范围

[0.7.0 开发分支源码与使用说明](https://github.com/FlagRT/framework-adapter/blob/98c977bce42a8de5594bd1ce04490d0a34db45f3/v0.4/README.md)包含此前的选择、发现和多库接入原型，未替换正式镜像。12/27 离线构建后运行 52 项组件测试，配合设备上下文 0.4.0、0.5.0 各通过 25 项集成测试；正式 0.4.0 包配合这两版各通过 14 项 Qwen 测试。均为本机测试，设备操作模拟。

- [1024→3072 投影实测](docs/昇腾投影候选对照-20261227.md)：昇腾 11 号训练 v4，npu_linear 和 npu_bmmV2 的 gate、up 输出及输入梯度与原生一致，72 组计时无优势，保留原生。ATB 随附包与镜像 glibc 不匹配（[FA-030](docs/问题台账.md#fa-030)），未执行算子。无候选进入整模试用，未改默认规则。

- [910C 训练 v4 采样和多库原型](docs/昇腾矩阵乘热点复核-20261226.md)：12/26 昇腾 11 物理 14 普通容器实测，MatMulV2 占设备任务训练 17.42%、训练后检索 36.54%，其中 1024→3072 占检索 14.18%；12/23 gate 直调慢于原生。27 号物理 13、2 的 v4 普通容器均停在设备枚举（FA-005，0 卡，ACL 507899），无新性能结论、未开放替换。0.7.0 原型插件支持进入作用域按版本加载库、成组绑定以及仅推理的受限无偏置投影。[Qwen CPU 真实样本](docs/qwen-projection-cpu-20261226.json)切换 NumPy dot / SciPy sgemm 各命中 168 次，全回退 588 次，排名和分数不变。不是国产库真卡结果，正式镜像仍为 0.4.0。
- [0.6.0 离线算子发现与匹配](docs/三模型算子清单与FlagGems匹配-20261226.md)：CPU 原生 Qwen、ESMM、DLRM 共 32,546 次调用，84 种签名；FlagGems 静态目录精确命中 48 种，44 种至少一个阶段进入候选。27 步 loss 与既有裸原生记录一致。隔离 wheel 组件单测 45 项通过，含本机双进程；设备上下文 0.4.0 / 0.5.0 各 21 项集成测试通过。已补入 12/30 本地分享稿。没有新增真机准入或第二个库的替换成绩。

- [三级安全回退方案与判定规则](docs/三级安全回退方案与判定规则-20261226.md)已可评审。功能仓以 cfbdd8e 为基线，0.5.0 本地原型增加非原地 ReLU、QuickGELU 原模块保护、多来源选择、分层计数和启动前环境查询。随 wheel 打包的 `flagrt_adapter/stacks.json` 记录 6 套镜像，0.4.0 的 Qwen 原生入口匹配昇腾两套环境及平头哥推理 v3，平头哥训练 v2 和昆仑芯 v2 已完成功能对照，但运行记录缺少算子库版本，暂不用于自动选环境。历史矩阵不能放行新实现。
- CPU：隔离安装 0.5.0，组件 39 项通过（含双进程 Gloo DDP）。[Qwen 接入回归](tests/test_qwen_t2ranking.py)每组 14 项通过：适配器 0.4.0 / 0.5.0 分别配设备上下文 0.4.0 标签源码 / 0.5.0 协作仓源码，使用真实后端注册表，设备操作模拟。无 FlagPerf 自动上报或 FlagScheduler 实机联调。
- 0.5.0 本机 CPU、真实 Qwen3-Embedding-0.6B 与 T2Ranking，原生/挂载回退/ATen 对照各 1 轮，训练 3 步、检索 3 条查询，另测独立检索。逐步 loss 最大差 0，逐条排名相同；含预热时，挂载回退与 ATen 对照分别记录 84 次训练、112 次训练后检索、112 次独立检索 SiLU 调用。不是硬件替换或性能验收。
- [平头哥 0.4.0 训推实测](docs/ppu-acceptance-20261226.md)：v2 训练与 v3 独立检索完成 18 组原生/挂载对照；逐步 loss（有训练时）、逐条排名一致，5 项挂载用时中位增幅最高 +0.29%。65,184 次 SiLU 均保留原生；v3 四项候选在所测输入上均慢于原生，未新增替换资格。模型级覆盖仍为 3/5，镜像锁未改。
- [三平台对照与 0.5.0 推荐模型验证](docs/三平台训练与检索对照-20261226.md)：三平台 54 组均已复核。昆仑芯 P800 的 18 组训练或检索对照结果一致，5 项挂载用时中位增幅最高 +0.43%。0.5.0 显式配对 ReLU / Sigmoid 前反向，在两版设备上下文下各通过 19 项集成测试（14 项 Qwen、5 项推荐模型）。ESMM / DLRM 的 CPU 四路对照结果一致，ATen 对照 115 次命中。
- [0.5.0 真卡功能验证](docs/三平台训练与检索对照-20261226.md)：昆仑芯 78/7，ESMM 的 ReLU、Sigmoid 和 DLRM 的 ReLU 均通过 FlagGems 前反向配对试用。训练 92 次、推理 23 次目标调用，两种回退各 115 次原生调用。逐步 loss、预测、末步梯度和更新与原生一致；不计为性能或默认准入。
- [FA-006 · P800 推荐模型真机记录](docs/evidence-tabular-20261226/p800-start.json)：12-26，152 的 7 号卡在 ESMM 参数转设备时报告 NoC 超时（299），驱动同 PCI、同 PID 记录 Xid 0。尚未进入原生训练或 `fa.attach`，DLRM 未执行，不能据此判定候选算子或适配器失败。此前 0.4.0 Qwen 成功结论不变。

## 正式版与历史实测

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
