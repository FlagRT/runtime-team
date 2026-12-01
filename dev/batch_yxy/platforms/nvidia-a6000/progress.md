# NVIDIA 实机验证进度

## 2026-12-01 六个模型

单卡 NVIDIA RTX A6000，PyTorch 2.11.0+cu130，vLLM 0.21.0，KServe 0.21.0。
测试时使用 FlagScheduler 截止时间分支的 `4ba9d54`。两类 Qwen 用官方权重，
ESMM、DLRM、PLE 和 MMoE 用公开 Criteo 数据训练的参考权重。

| 验证内容 | 结果 |
| --- | --- |
| Qwen3-Embedding-0.6B | 原生和自定义调度各跑 8 条，实际选中的批次不同，11 项检查通过。真实 V2 HTTP 返回向量，超长输入整批返回 400。 |
| Qwen3-VL-Embedding-8B | 文本、图片、图文均返回向量。同优先级竞争时，首批从 187 和 22 token 的两个请求换成两条 22 token 的请求。 |
| ESMM、DLRM、PLE、MMoE | 每种模型的 16 条请求从 16 次派发合并成两批。四个模型都通过本机 V1 HTTP 优先级、排队超时和取消测试。 |
| 截止时间 | 四个推荐模型在前一批仍执行时，80 ms 到期的请求在 80.5–81.1 ms 结束。Qwen 文本模型在名额占满时，35 ms 到期的请求在 36.1 ms 结束。 |
| 全量回归 | 361 项通过，6 项根据环境条件跳过。 |

推荐模型的结果用于核对推理链路和调度行为。业务精度和交付镜像性能仍待验收。
Qwen3-VL 本轮验证了 vLLM 调度插件，FlagScheduler 的多模态 HTTP 入口仍待接入。

[逐模型数据](data/deadline-six-models-20261201.json) · [原始事件记录](raw/deadline-six-models-20261201/) · [测试代码版本](https://github.com/FlagRT/FlagScheduler/commit/4ba9d54624adfca9c591205020c4da38640ef144)
