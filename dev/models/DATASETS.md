# 数据集与权重下载地址

本页列出模型配置对应的公开数据集和预训练权重下载入口。ModelScope 条目同时保留模型组提供的仓库 ID，结构化索引见 [locations.yaml](locations.yaml)。

## 数据集

| 数据集 | 对应配置 | 下载入口 |
|---|---|---|
| AmazonElectronics_x1 | [DIN / amazon-electronics](configs/din.yaml) | [下载入口](https://huggingface.co/datasets/reczoo/AmazonElectronics_x1) |
| Criteo_x1 | [DEEPFM / criteo-kaggle](configs/deepfm.yaml)、[DCN-MIX / criteo-kaggle](configs/dcn-mix.yaml) | [发布说明](https://github.com/reczoo/Datasets/tree/main/Criteo/Criteo_x1)；[Criteo_x1 下载](https://huggingface.co/datasets/reczoo/Criteo_x1) |
| MovieLens-1M | [SASRec / movielens-1m](configs/sasrec.yaml)、[DSSM / movielens-1m](configs/dssm.yaml)、[DCN-Mix / movielens-1m](configs/dcn-mix.yaml) | [GroupLens 原始评分下载](https://files.grouplens.org/datasets/movielens/ml-1m.zip)；[模型组提供的 SASRec 数据入口](https://github.com/kang205/SASRec/tree/master/data) |
| MovieLens-20M | [DSSM / movielens-20m](configs/dssm.yaml) | [下载入口](https://grouplens.org/datasets/movielens/20m/) |
| Amazon Beauty | [SASREC / amazon-beauty](configs/sasrec.yaml) | [下载入口](https://github.com/kang205/SASRec/tree/master/data) |
| Amazon Games | [SASREC / amazon-games](configs/sasrec.yaml) | [下载入口](https://github.com/kang205/SASRec/tree/master/data) |
| Steam | [SASREC / steam](configs/sasrec.yaml) | [下载入口](https://github.com/kang205/SASRec/tree/master/data) |
| Amazon Book | [LIGHTGCN / amazon-book](configs/lightgcn.yaml) | [下载入口](https://github.com/kuandeng/LightGCN/tree/master/Data/amazon-book) |
| Gowalla | [LIGHTGCN / gowalla](configs/lightgcn.yaml) | [下载入口](https://github.com/kuandeng/LightGCN/tree/master/Data/gowalla) |
| Yelp2018 | [LIGHTGCN / yelp2018](configs/lightgcn.yaml) | [下载入口](https://github.com/kuandeng/LightGCN/tree/master/Data/yelp2018) |
| t2ranking | [bge_m3](configs/bge-m3.yaml)、[qwen3_embedding](configs/qwen3-embedding-0.6b.yaml)、[qwen3_reranker-batch16](configs/qwen3-reranker-8b.yaml)、[qwen3_reranker-batch32](configs/qwen3-reranker-8b.yaml) | [下载入口](https://modelscope.cn/datasets/sentence-transformers/t2ranking) |
| wds_mscoco_captions2017 | [clip_vit_large](configs/clip-vit-large-patch14.yaml)、[qwen3_vl_embedding](configs/qwen3-vl-embedding-8b.yaml) | [下载入口](https://modelscope.cn/datasets/clip-benchmark/wds_mscoco_captions2017) |

SASRec 的 Beauty、Games、Steam 分别使用数据目录中的 Beauty.txt、Video.txt、Steam.txt。MovieLens-1M 同时提供 [原始评分数据下载](https://files.grouplens.org/datasets/movielens/ml-1m.zip)，供需要原始评分的预处理使用。

下载后按对应模型的数据格式、序列长度和数据划分准备输入。DIN 的 AmazonElectronics_x1 按模型组说明复用 test 作验证。

## 数据准备与输入格式

以下脚本均属于 README 中固定提交的 DataArcTech/flagscale-sar。原始资源下载后按对应模型处理，参数目录指向生成的 NPZ 和 meta.json 所在目录。训练、验证、测试共用该次预处理生成的词表和特征编号。

| 模型与数据 | 预处理脚本 | 要使用的预处理参数 | 输出文件 |
|---|---|---|---|
| DIN / AmazonElectronics_x1 | examples/ads/prepare_amazon_electronics_x1.py | max-len=100 | train.npz、test.npz、meta.json |
| DeepFM、DCN-Mix / Criteo_x1 | examples/ads/prepare_criteo_x1.py | 使用发布的 train.csv、valid.csv、test.csv | train.npz、valid.npz、test.npz、meta.json |
| DCN-Mix / MovieLens-1M | examples/ads/prepare_movielens1m_ctr.py | seed=2020 | train.npz、valid.npz、test.npz、meta.json |
| DSSM / MovieLens-1M | examples/rec/prepare_movielens_dssm.py | seq-max-len=50、neg-ratio=3、seed=2022 | train.npz、test.npz、items.npz、meta.json |
| DSSM / MovieLens-20M | examples/rec/prepare_movielens20m_dssm.py | seq-max-len=50、neg-ratio=3、seed=2022 | train.npz、test.npz、items.npz、meta.json |
| SASRec / MovieLens-1M | examples/rec/prepare_movielens_sasrec.py | max-len=50、min-count=5、eval-negatives=100、seed=42 | train.npz、validation.npz、test.npz、meta.json |
| SASRec / Beauty、Games、Steam | examples/rec/prepare_sasrec_txt.py | dataset=beauty/games/steam；max-len 分别为 50/200/50；eval-negatives=100、train-negatives=all、seed=42 | train.npz、validation.npz、test.npz、meta.json |
| LightGCN / Amazon Book、Gowalla、Yelp2018 | examples/rec/prepare_lightgcn.py | dataset=amazon-book/gowalla/yelp2018，使用对应 train.txt、test.txt | train.npz、test.npz、meta.json |

表中的参数名对应上游脚本选项。raw 或 input 指向下载的原始文件，output 由各模块选择。SASRec MovieLens-1M 的 ratings 指向 ratings.dat；长度按本表显式指定。

| 输入处理 | 需要保持的规则 |
|---|---|
| DIN | 从完整 train 拟合词表；item_history 与 item_id、cate_history 与 cate_id 分别共用词表；历史取前 100 项并右补零；user_id 保留给 gAUC；test 复用作验证 |
| Criteo | 使用 Criteo_x1 已发布的划分与数值特征；词表仅从 train 拟合，验证和测试复用；dense 为 I1–I13，sparse 为 C1–C26 |
| DCN-Mix MovieLens-1M | 评分 1/2 映射 0、4/5 映射 1，移除评分 3；使用固定 seed=2020 的 80/10/10 划分和上游的 7 个类别特征 |
| DSSM | 按用户时间排序，最后一次交互为 test；训练正例配 3 个按物品频次的 0.75 次方采样的负例；历史取最近 50 项并左补零；1M 含用户属性，20M 用户侧仅有 user_id 与历史 |
| SASRec | 最后、倒数第二项分别用于 test、validation；评估固定抽取 100 个未交互物品；Beauty/Games/Steam 保留发布序列，长度和训练负采样范围按上表；1M 从原始 ratings.dat 处理 |
| LightGCN | 使用发布的 train/test 划分；训练图仅由 train 构造，双向边、对称度归一化、self_loops=false；评估屏蔽已训练交互 |

DSSM 和 LightGCN 的当前入口监控 test 并关闭早停。SASRec 用 validation 的 NDCG@10 选择模型和早停。DIN Amazon Electronics 按模型组约定复用 test。各模块报告指标时沿用对应的数据划分含义。

## 检索数据目录

T2Ranking 下载后，RETRIEVAL_T2RANKING 指向 triplet-15 下实际包含 parquet 分片的目录，或单个 parquet 文件。输入列为 anchor、positive、negative_1…negative_15，具体读取的负例数由 num_negatives 指定。该读取器查找目录下的 parquet 文件。

COCO 下载后，RETRIEVAL_COCO_TRAIN 和 RETRIEVAL_COCO_TEST 分别指向发布 train/test 中实际包含 tar 分片的目录。分片内同名 .jpg 与 .txt 组成一对图文，读取器按分片和成员名排序。模型 processor 负责图像与文本转换。

| 数据 | 划分规则 |
|---|---|
| T2Ranking | 对 anchor 的 UTF-8 文本计算 blake2b，digest_size=8，按大端整数取模 20；桶 0–17 为 train，18 为 validation，19 为 test，同一 query 保持在同一划分 |
| COCO train | 按读取顺序的样本索引取模 20；桶 0–17 为 train，18 为 validation，19 不进入这两组 |
| COCO test | 使用单独发布的 test 分片，test_split=all |

检索读取器来自固定提交的 flagscale/train/datasets/retrieval.py。保持分片集合、顺序、shuffle_seed、shuffle_buffer、length_sort_window、num_workers 和评估样本上限一致。max_samples=null 使用所选目录的全部训练输入；eval_max_samples=256 保留当前评估范围。

## 模型权重

| 模型 | 仓库 ID | 下载入口 |
|---|---|---|
| bge-m3 | `BAAI/bge-m3` | [下载入口](https://modelscope.cn/models/BAAI/bge-m3) |
| clip-vit-large-patch14 | `openai/clip-vit-large-patch14` | [Hugging Face](https://huggingface.co/openai/clip-vit-large-patch14)；模型组此前提供 [AI-ModelScope 来源](https://modelscope.cn/models/AI-ModelScope/clip-vit-large-patch14) |
| Qwen3-Embedding-0.6B | `Qwen/Qwen3-Embedding-0.6B` | [下载入口](https://modelscope.cn/models/Qwen/Qwen3-Embedding-0.6B) |
| Qwen3-Reranker-8B | `Qwen/Qwen3-Reranker-8B` | [下载入口](https://modelscope.cn/models/Qwen/Qwen3-Reranker-8B) |
| Qwen3-VL-Embedding-8B | `Qwen/Qwen3-VL-Embedding-8B` | [下载入口](https://modelscope.cn/models/Qwen/Qwen3-VL-Embedding-8B) |

## 配置中的路径字段

各模块将下载并准备好的本地资源目录填入对应路径字段。

| 路径占位符 | 对应资源 |
|---|---|
| MODEL_DATA_DIR | 当前广告或推荐模型的数据目录 |
| RETRIEVAL_MODEL_DIR | 当前检索模型的权重目录 |
| RETRIEVAL_T2RANKING | T2Ranking 数据目录 |
| RETRIEVAL_COCO_TRAIN | COCO captions2017 训练数据目录 |
| RETRIEVAL_COCO_TEST | COCO captions2017 测试数据目录 |

下载页采用发布者维护的资源版本。团队任务中共同记录所用数据与权重的 snapshot/revision，并使用同一份预处理产物。

Copyright 2026 Suscom Lab, The Hong Kong University of Science and Technology (Guangzhou)
