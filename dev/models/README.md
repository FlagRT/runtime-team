# 模型对齐参数

本目录供各模块负责人配置模型，收录 11 个模型文件，共 19 组参数，以及数据集和权重下载地址。每个模型对应 configs/ 中的一份 YAML，文件名采用模型名称。

模型清单中的 ESMM、DLRM、PLE 尚缺模型组对齐参数，待补充。DeepFM 正式 epoch 待模型组确认，配置中使用 ADREC_DEEPFM_EPOCHS 占位。

Excel 的 Our 区包含 6 个广告推荐模型、13 组参数。当前收录其中 12 组，并补充 DSSM MovieLens-1M 及 6 组检索配置。DIN MovieLens-20M 的独立验证集方案待确认。LightGCN 的早停依据与 Excel 行号见 [参数总表](PARAMETERS.md#excel-对照与早停设置)。

## 目录结构

```text
models/
├── README.md
├── PARAMETERS.md
├── DATASETS.md
├── locations.yaml
└── configs/
    ├── bge-m3.yaml
    ├── clip-vit-large-patch14.yaml
    ├── qwen3-embedding-0.6b.yaml
    ├── qwen3-reranker-8b.yaml
    ├── qwen3-vl-embedding-8b.yaml
    ├── din.yaml
    ├── deepfm.yaml
    ├── dcn-mix.yaml
    ├── dssm.yaml
    ├── lightgcn.yaml
    └── sasrec.yaml
```

| 文件或目录 | 用途 |
|---|---|
| [configs/](configs/) | 每个模型一份参数文件 |
| [PARAMETERS.md](PARAMETERS.md) | 参数总表，配置列给出文件内的条目名称 |
| [DATASETS.md](DATASETS.md) | 数据集与权重的网络下载地址 |
| [locations.yaml](locations.yaml) | 下载来源与参数的对应关系；profiles 中的 file 相对本目录，configuration 指向文件内 configurations 下的条目 |

## 文件内容

文件名采用小写模型名称，例如 din.yaml、sasrec.yaml、qwen3-reranker-8b.yaml。

每份 YAML 的 model 标明模型名称或仓库 ID，configurations 保存该模型的各组参数，以数据集名称或数据集加 batch 区分。

- [din.yaml](configs/din.yaml) 包含 amazon-electronics。
- [dssm.yaml](configs/dssm.yaml) 包含 movielens-1m、movielens-20m。
- [sasrec.yaml](configs/sasrec.yaml) 包含 amazon-beauty、amazon-games、movielens-1m、steam。
- [qwen3-reranker-8b.yaml](configs/qwen3-reranker-8b.yaml) 包含 t2ranking-batch16、t2ranking-batch32。

例如，SASRec 的 MovieLens-1M 参数位于 configurations.movielens-1m；该条目内保留 profile 和 train。Reranker 的两组参数分别保留 batch_size 16 和 32，使用者按本次任务选定其中一组。

数据集名称 coco 对应 COCO captions2017，t2ranking 对应本次使用的 triplet-15 数据。criteo-kaggle 沿用已有参数条目名称，下载来源为模型组提供的 Criteo_x1。

## 使用方式

1. 在 [参数总表](PARAMETERS.md) 中选择模型与数据集，打开模型文件，找到 configurations 下的对应条目。
2. 从 [下载地址表](DATASETS.md) 获取数据和权重，并按对应模型的数据格式、序列长度和划分准备输入。
3. 将所选条目的网络、优化器、训练和数据字段映射到负责模块的配置，并填入准备好的本地资源目录。原生 FlagScale 入口读取顶层 train，因此先取出选定的 configurations 条目，再由负责模块补齐输出目录等执行设置。

以 SASRec 的 MovieLens-1M 为例，先设置 MODEL_DATA_DIR 为准备后的数据目录，再用 OmegaConf 读取该条目。以下代码展示配置读取方式。

```python
from omegaconf import OmegaConf

catalog = OmegaConf.load("dev/models/configs/sasrec.yaml")
selected = catalog.configurations["movielens-1m"]
config = OmegaConf.create(OmegaConf.to_container(selected, resolve=True))
train_config = config.train
```

顶层 model 是模型标识，模型结构位于所选条目的 train.model。profile.sequence_length 用于数据预处理，并与数据目录中的 meta.json 对照。各模块按所选 configurations 条目、预处理参数、数据划分及下载来源准备任务。

路径中的 ${oc.env:NAME} 由 OmegaConf 从环境变量读取。普通 YAML 解析器会保留该字符串，使用它的模块应自行替换路径并按字段类型转换。DeepFM 的 ADREC_DEEPFM_EPOCHS 读取后按正整数使用，其正式值仍待确认。

train.data.max_samples=null 表示读取所选输入目录的全部数据。检索的 eval_max_samples=256 是当前评估样本上限。各模块在比较结果时使用同样的数据范围。null、false 和 0 按字段语义处理，例如 early_stop_patience=0 关闭早停、warmup_steps=0 关闭 warmup。

检索的主权重精度由 master_dtype 指定，计算精度由 train.model.torch_dtype 指定。当前 deterministic=false。attention_backend=flash 与 skip_nonfinite=false 沿用公共配置，在固定源码的 Megatron 分支读取。模型 seed、数据 shuffle_seed、优化器、调度、损失、冻结范围和梯度累积按选定条目配置。详细目标函数见 [参数总表](PARAMETERS.md)。

## 字段说明

以下字段位于 configurations 下的各参数条目中。

- profile 标注模型、数据集及序列长度。sequence_length 对应数据预处理中的历史截断长度。
- train 包含网络结构、优化器、学习率调度、数据划分和训练预算。
- batch_size 为数据加载器单批样本数，gradient_accumulation_steps 为梯度累积次数。
- master_dtype 与 model.torch_dtype 分别表示主权重和计算精度。DIN、DeepFM、DCN-Mix、DSSM、LightGCN、SASRec 使用 FP32。
- MODEL_DATA_DIR 填入当前广告或推荐模型准备好的数据目录。
- RETRIEVAL_MODEL_DIR 填入当前检索模型下载后的权重目录。
- RETRIEVAL_T2RANKING、RETRIEVAL_COCO_TRAIN、RETRIEVAL_COCO_TEST 分别填入对应检索数据目录。

CLIP 的模型标识为 openai/clip-vit-large-patch14，下载索引同时保留此前模型组提供的 AI-ModelScope/clip-vit-large-patch14 来源。

## 参数来源

广告推荐依据模型组工作簿 Our 区及第 33 行注释，以及 DataArcTech/flagscale-sar 的固定提交 4fa4fafa2e36457568851e8c28ee61d162beb6df。表中明确的值和注释用于对齐，表外网络与训练字段来自对应源码配置和入口默认值。该仓库需要相应访问权限。[模型组源码](https://github.com/DataArcTech/flagscale-sar/tree/4fa4fafa2e36457568851e8c28ee61d162beb6df)

检索来自另行提供的模型与数据集清单，训练参数采用 wxj630/FlagScale 的固定提交 555a7d6a10dcef514e02fdfbeff60df89783f6af 及已有运行配置。BGE-M3、CLIP 和 Reranker 的 fp32 主权重沿用模型组启动配置，另外两个检索模型沿用 bf16 主权重。Reranker 保留 batch16、batch32 两组。检索参数的模型组逐项确认记录仍待补齐。[检索源码](https://github.com/wxj630/FlagScale/tree/555a7d6a10dcef514e02fdfbeff60df89783f6af)

| 模型 | 对应源码中的训练入口 |
|---|---|
| DIN、DeepFM、DCN-Mix | flagscale/train/train_ads.py |
| DSSM、LightGCN、SASRec | flagscale/train/train_rec.py |
| BGE-M3、CLIP、Qwen3 Embedding / Reranker / VL Embedding | flagscale/train/train_retrieval.py |

模型构建、损失和数据加载分别见同一提交的 flagscale/models、flagscale/train/losses、flagscale/train/datasets。各模块复用该实现或逐项映射其行为，依赖以相应源码和训练环境为准。按下载地址表准备数据和权重，并使用对应的预处理方式及数据划分。

Copyright 2026 Suscom Lab, The Hong Kong University of Science and Technology (Guangzhou)
