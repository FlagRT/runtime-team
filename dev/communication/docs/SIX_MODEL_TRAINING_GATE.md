# 910C 双卡训练：功能、任务验证和项目验收分开记账

这是对[首轮通信冒烟](SIX_MODEL_PLATFORM.md)的补测。首轮三个大模型只更新末层 RMSNorm，不能据此签署平台验收。以下训练从原始检查点重新开始，不接着冒烟用例的权重训练。

| 验什么 | 判据 | 取证方式 |
|---|---|---|
| 双卡训练通信 | 实际模型的训练参数参与反传；两端优化后权重相同且确实改变 | 表格模型逐步对照独立 CPU 全局批次；检查点模型对全部训练张量做梯度规约、逐张量抽查规约结果，对全部训练参数做两端独立 SHA-256 |
| 模型任务表现 | 训练与评测样本分离；报告指标、样本数和训练方式 | 表格任务分项 AUC；文本相似度 Spearman；图文检索 Recall@1 / MRR；OneRec 通用 SFT 留出集按有效 token 加权的 NLL |
| 头部模型项目验收 | 预训练、微调全环节效率 ≥ 同等算力英伟达环境的 80%，效果差距 ≤5%；头部模型矩阵以 A100 为对照 | 需要相同模型、任务、数据切分和训练配置的参考结果。当前无 A100 参考。OneRec 推荐任务还需授权 RecIF 数据和 Recall@32；通用 SFT 损失不能代替推荐召回率。 |

## 复跑

复用通信方向[已核验的检查点、数据和 v3 基座 / env-v2 FlagCX](SIX_MODEL_PLATFORM.md)。仅暴露两颗属于不同物理 NPU 的计算芯片。显式梯度平均、FP32 AdamW 主权重和一、二阶矩由两进程按张量分担在主机内存中，更新后由负责进程广播工作权重。此模式牺牲吞吐以容纳 8B 完整优化器状态；其计时不是项目效率验收数。正式性能对照还需相同卡数、算力口径、精度、长度、批次、计时边界及优化器放置。

```bash
T=dev/communication/training
# 预先下载 STS-B 固定版本的 train 和 validation Parquet 到私有数据目录。
python "$T/prepare_stsb_epoch.py" --train /data/train.parquet \
  --validation /data/validation.parquet --out /data
torchrun --standalone --nproc-per-node=2 "$T/checkpoint_training_gate.py" train \
  --model qwen-text --weights /weights/Qwen3-Embedding-0.6B --collective hccl \
  --train /data/stsb-epoch-train.json --held /data/stsb-epoch-validation.json \
  --epochs 5 --batch 32 --accum 4 --eval-rows 1500 --out /evidence/text-five-epochs
python "$T/checkpoint_training_gate.py" verify --out /evidence/text-five-epochs
```

- **文本 Qwen**：按[作者微调示例](https://github.com/QwenLM/Qwen3-Embedding/blob/main/docs/training/SWIFT.md)全参微调，InfoNCE 温度 0.01，两卡每卡每微批 4 个查询、累积 4 次，学习率 6e-6。完整周期实验从官方 train 取分数 ≥0.75 的正样本，删除与验证集重合（含顺序反转）的训练句对，保留完整官方 validation。固定种子逐周期打散，丢弃不足一个全局批次的尾批；两卡不改变验证集。
- **图文 Qwen**：按[SWIFT 集成示例](https://github.com/modelscope/ms-swift/blob/main/examples/train/embedding/qwen3/qwen3_vl_emb.sh)对语言主干全部线性层使用 rank 8、alpha 32 的 LoRA，温度 0.1、LR 5e-5、5% warmup；视觉编码器前向实际读图、不训练。用论文涉及的 COCO 图文任务，取 train2017 前 32 张、val2017 前 16 张的首条描述；16 张图作为完整候选池，对每条验证描述计算排名，不冒充 COCO 5K 榜单。图像等比例缩至最长边不超过 384。
- **OneRec**：使用[作者 SFT 配置](https://github.com/Kuaishou-OneRec/OpenOneRec/blob/main/pretrain/examples/posttrain_sft.sh)的 LR 2e-4、500 步预热、余弦调度、weight decay 0.1、梯度裁剪 1。实际验证取 General-SFT 首分片前 8 条训练、随后 4 条独立留出，使用结尾含助手回答的至多 256 token，四步均处于预热期。读入字符串或分段文本；不把通用问答当作推荐记录。
- **表格三模型**：使用原通信样例的有界模型宽度。复用 [CPU 全局批次对照](../training/run_tabular_case.py)，新增 `--held-data` 和 `--held-rows`；ESMM 取 PaddleRec 发布的独立 Ali-CCP test CSV，PLE 取 Census Income (KDD) 压缩包内的 test 文件，DLRM 从 Criteo DAC 有标签样本中取未参加训练的后续行。排除与训练特征完全一致的记录；两类标签至少各出现一次，否则 AUC 不出数。ESMM 修正了第一列有效稀疏特征曾被当成元数据跳过的问题。

三个检查点训练均用 FP32 AdamW 主权重，裁剪全局梯度范数到 1，记录裁剪前范数，不启用早停。两款 Qwen 采用线性衰减和零 weight decay；OneRec 使用上述作者配置。各路线运行在独立进程组内。独立求值的 FP32 token 损失允许最多 8 个 FP32 ULP 的差异；模型权重摘要、训练步数和样本数始终要求严格一致。

## 本轮数据

单机两卡，芯片型号 `Ascend910_9382`；两条通信软件路径分别是 HCCL 及其上层锁定的 FlagCX。相同模型不因换路径、换卡对、增加训练步数而重复计数。每次训练均在两端独立对全部训练参数取摘要；一个进程成功不算整组成功。[逐模型证据](../results/20261203-ascend-six/training-gate.json)；[FlagCX 分桶与参数广播独立回归](https://github.com/FlagRT/FlagCX/pull/4)。

| 模型 | 训练与独立样本验证 | 观测 |
|---|---|---|
| ESMM | 原始顺序 16,384 条训练，256 步；独立测试 65,536 条 | 点击 AUC 0.4982，点击且购买 AUC 0.5021；测试集有 3,314 次点击、29 笔购买。与 CPU 预测概率最大差 8.80e-7，但两项 AUC 接近随机，不能据此认可业务效果。 |
| DLRM | 同等步数与训练条数；8,192 条独立样本 | 点击 AUC 0.6563，验证集中有 1,912 次点击。 |
| PLE | 同等步数与训练条数；8,192 条 Census 测试样本 | 收入、婚姻状态两项 AUC 分别为 0.5211、0.6454。 |
| OneRec-8B | 全部 8,391,013,376 个参数；每条路径 4 步，独立 4 条对话共 1,020 个预测 token | 通用 SFT 留出损失约 1.09838 → 1.09742。[推荐任务基准](https://huggingface.co/datasets/OpenOneRec/OpenOneRec-RecIF)的 product test 文件匿名读取返回 401，未用通用对话损失填写推荐 Recall@32。 |
| Qwen3-Embedding-0.6B | 全部 595,776,512 个参数；双路径短测均为 20 步 | 128 条 STS-B 留出句对 Spearman 0.9535 → 0.9479。完整验证集的训练见下文；两个集合不横比。 |
| Qwen3-VL-Embedding-8B | 36 层、252 个线性模块、21,823,488 个 LoRA 参数；每条路径 8 步 | 16 对独立图文中，训练前后均有 15 条描述将正确图片排第一，Recall@1 93.75%，MRR 0.9583。 |

三款表格模型另在 HCCL / FlagCX 使用相同 1,600 条训练样本、50 步及每款 8,192 条验证样本做成对复测。扩大批次的 256 步是在 FlagCX 上单独运行，不把某一条路径加跑的步数写到另一条路径。OneRec 初次核对暴露了分段文本输入和浮点损失逐位比较两项问题：修正了读取逻辑，两端完整权重摘要一致；两卡独立 FP32 留出损失最多差约 9e-8，并在另一对物理卡上用 HCCL 重新验证。

**文本 Qwen 全周期复测（HCCL）**：1,757 个去除验证集交叉项的正样本，5 个周期、270 次优化器更新，共处理 8,640 个训练样本次。完整 STS-B validation 1,500 对上 Spearman **0.87308 → 0.86512**，下降约 0.0080；第五个周期权重没有优于原始权重。两端最终权重摘要相同，逐训练张量抽查的规约梯度与独立均值最大差 0。去掉首步后本实现为 15.26 对/秒（包括 CPU 优化器和通信核查，不含独立验证）。在缺少可比 A100 运行时，不从该速度推算相对训练效率，也不把微调前后分差填作跨平台差距。
