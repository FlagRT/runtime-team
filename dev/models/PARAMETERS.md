# 对齐参数总表

每个模型对应一份 YAML，表中配置列对应文件内 configurations 下的条目。完整网络、优化器、数据划分和调度设置见该条目。batch_size 为数据加载器单批样本数，gradient_accumulation_steps 为梯度累积次数。

Reranker 的 batch16 和 batch32 对应两组 batch 参数。团队比较同一任务时选择同一条目。广告推荐入口每个 batch 更新一次，表中梯度累积记为 1。

| 模型 / 数据集 | 配置 | batch / 梯度累积 | 优化器 / 学习率 | 主权重 / 计算精度 | epoch |
| --- | --- | --- | --- | --- | --- |
| DCN-Mix / Criteo Kaggle | [criteo-kaggle](configs/dcn-mix.yaml) | 512 / 1 | adam / 0.0005 | fp32 / fp32 | 3 |
| DCN-Mix / MovieLens-1M | [movielens-1m](configs/dcn-mix.yaml) | 128 / 1 | adam / 0.0005 | fp32 / fp32 | 32 |
| DeepFM / Criteo Kaggle | [criteo-kaggle](configs/deepfm.yaml) | 4096 / 1 | adam / 0.001 | fp32 / fp32 | 待模型组确认 |
| DIN / Amazon Electronics | [amazon-electronics](configs/din.yaml) | 32 / 1 | sgd / 1 | fp32 / fp32 | 50 |
| DSSM / MovieLens-1M | [movielens-1m](configs/dssm.yaml) | 4096 / 1 | adam / 0.0001 | fp32 / fp32 | 10 |
| DSSM / MovieLens-20M | [movielens-20m](configs/dssm.yaml) | 4096 / 1 | adam / 0.0001 | fp32 / fp32 | 10 |
| LightGCN / Amazon book | [amazon-book](configs/lightgcn.yaml) | 2048 / 1 | adam / 0.001 | fp32 / fp32 | 1000 |
| LightGCN / Gowalla | [gowalla](configs/lightgcn.yaml) | 1024 / 1 | adam / 0.001 | fp32 / fp32 | 1000 |
| LightGCN / Yelp2018 | [yelp2018](configs/lightgcn.yaml) | 1024 / 1 | adam / 0.001 | fp32 / fp32 | 1000 |
| SASRec / Amazon beauty | [amazon-beauty](configs/sasrec.yaml) | 128 / 1 | adam / 0.001 | fp32 / fp32 | 1000 |
| SASRec / Amazon Games | [amazon-games](configs/sasrec.yaml) | 128 / 1 | adam / 0.001 | fp32 / fp32 | 1000 |
| SASRec / MovieLens-1M | [movielens-1m](configs/sasrec.yaml) | 128 / 1 | adam / 0.001 | fp32 / fp32 | 1000 |
| SASRec / Steam | [steam](configs/sasrec.yaml) | 128 / 1 | adam / 0.001 | fp32 / fp32 | 1000 |
| BGE-M3 / T2Ranking triplet-15 | [t2ranking](configs/bge-m3.yaml) | 10 / 4 | adamw / 2e-05 | fp32 / bf16 | 3 |
| openai/clip-vit-large-patch14 / COCO captions2017 | [coco](configs/clip-vit-large-patch14.yaml) | 128 / 1 | adamw / 1e-07 | fp32 / bf16 | 3 |
| Qwen3-Embedding-0.6B / T2Ranking triplet-15 | [t2ranking](configs/qwen3-embedding-0.6b.yaml) | 8 / 8 | adamw / 2e-05 | bf16 / bf16 | 3 |
| Qwen3-Reranker-8B / T2Ranking triplet-15 | [t2ranking-batch16](configs/qwen3-reranker-8b.yaml) | 16 / 1 | adamw / 1e-05 | fp32 / bf16 | 3 |
| Qwen3-Reranker-8B / T2Ranking triplet-15 | [t2ranking-batch32](configs/qwen3-reranker-8b.yaml) | 32 / 1 | adamw / 1e-05 | fp32 / bf16 | 3 |
| Qwen3-VL-Embedding-8B / COCO captions2017 | [coco](configs/qwen3-vl-embedding-8b.yaml) | 8 / 4 | adafactor / 1e-05 | bf16 / bf16 | 3 |

SASRec 的 1000 epoch 为训练上限，同时使用验证集 NDCG@10、耐心值 20 的早停。LightGCN 按模型组工作簿注释关闭早停。DIN Amazon Electronics 按模型组说明复用 test 作验证并关闭早停。

DeepFM 的网络、优化器、学习率、batch 和精度已对齐，正式 epoch 仍需模型组确认。YAML 用 ADREC_DEEPFM_EPOCHS 表示这一待定预算。

ESMM、DLRM、PLE 的模型组对齐参数待补充。

## 学习率调度与目标函数

| 模型 | 学习率调度 | 训练目标 |
|---|---|---|
| DIN | 每 336000 次优化器更新乘 0.1，下限 0.1，warmup 0 | BCE，加 embedding_regularizer 对应的正则项 |
| DeepFM、DCN-Mix | 固定学习率，warmup 0 | BCE，加 embedding_regularizer 对应的正则项；当前 DCN-Mix MovieLens-1M 也使用 BCE |
| DSSM | 固定学习率 | 用户与物品塔相似度的点式 BCE |
| SASRec | 固定学习率 | 有效序列位置的正、负样本 BCE 之和，按有效位置数取平均 |
| LightGCN | 固定学习率 | BPR，加 bpr_weight_decay 对应的第 0 层 embedding 正则项 |
| BGE-M3 | cosine，下限 0.000002，warmup 200 次更新 | dense embedding 对比学习，temperature 0.05 |
| CLIP | cosine，下限 0.00000001，warmup 200 次更新 | 图像与文本双向交叉熵，使用模型自身的 logit scale |
| Qwen3 Embedding | cosine，下限 0，warmup 0 | embedding 对比学习，temperature 0.05 |
| Qwen3 Reranker | cosine，下限 0.000001，warmup 200 次更新 | 使用模型组的 yes/no 打分及 BCE |
| Qwen3 VL Embedding | cosine，下限 0，warmup 0 | 图像与文本双向对比学习，temperature 0.05 |

检索的调度步数按优化器更新计数。固定版本入口在流式数据总步数未知时先完成 warmup 并保持初始学习率，首个 epoch 结束后用实测更新次数估算总步数，再执行衰减。接入其他训练框架时沿用该逻辑。

VL Embedding 使用 PyTorch 的 torch.optim.Adafactor。其余 Adam/AdamW 的默认 betas 为 0.9/0.999，SASRec 为 0.9/0.98；实现与其他默认项沿用 README 中固定版本的训练入口及其 PyTorch 环境。embedding_regularizer、bpr_weight_decay 与 optimizer.weight_decay 分别按各自定义应用。

LightGCN 的 Amazon Book 使用 normal 初始化（标准差 0.1），Gowalla 和 Yelp2018 使用 Xavier uniform。BGE-M3 当前为 unified_finetuning=false 的 dense 配置。各模型的池化、tokenizer、prompt 和输出头按固定版本模型构建器处理。

Copyright 2026 Suscom Lab, The Hong Kong University of Science and Technology (Guangzhou)
