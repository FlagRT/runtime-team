# 多卡训练：正式输入与验收口径

[组内配置](../../models/README.md)优先于旧冒烟配置。下列“分片齐备”“CPU 对照通过”都不是实卡验收；模型、芯片、划分、训练预算和双端结束状态应分别记录。

| 模型 | 本轮可核对的来源与范围 |
|---|---|
| Qwen3-Embedding-0.6B | 使用组内指定的完整 T2Ranking triplet-15（11 个 Parquet，共 1,155,740,222 字节）。本机逐文件验 SHA-256，并独立按 query 分桶：总计 340,111 行，训练 / 验证 / 测试三组分别为 306,806 / 16,565 / 16,740 行，同一 query 跨组数为 0。评估上限仍由组内配置决定。 |
| Qwen3-VL-Embedding-8B | [组内数据表](../../models/DATASETS.md)指定的 COCO captions2017 发布版，训练 20 个 tar、独立测试 5 个 tar，共 20,602,757,120 字节。缩短或重新打包的 tar 不通过正式分片检查。 |
| PLE | [原论文 §5.2](https://doi.org/10.1145/3383313.3412236)明确列出 Census Income，收入是否超 50K 和是否从未结婚为双任务。按论文引用的[实验设置 §6.3](https://openreview.net/pdf/f882371dc9facbe888493796f280807f2535a69e.pdf)，[UCI 原版](https://archive.ics.uci.edu/dataset/117/census+income+kdd)的 199,523 条训练记录全部使用，99,762 条独立样本随机等分为验证和测试，各 49,881。组内框架方向的 ByteRec 短训属于另一个实验。 |
| ESMM、DLRM | [框架方向](https://github.com/FlagRT/runtime-team/blob/fb47c501e12c56c9e8d247053bd6c46c8a46dad4/dev/framework-adapter/docs/top6-training-20261202.md)记录了 Ali-CCP 与 Criteo 上的短训，但不提供二者的模型组正式配置。[FlagPerf DLRM](https://github.com/FlagRT/FlagPerf/tree/main/training/benchmarks/dlrm)有基准实现与 Criteo 预处理说明，不能把路径占位符当作已交付数据。 |
| OneRec-8B | [RecIF 发布页](https://huggingface.co/datasets/OpenOneRec/OpenOneRec-RecIF)要求使用者接受访问条件。未取得已授权的训练与评估文件前，不使用 General-SFT 顶替推荐任务，也不填写推荐召回率。 |

### OneRec-8B 双卡训练通信复测

与[昇腾](SIX_MODEL_TRAINING_GATE.md)和[平头哥](PPU_SIX_AND_C14.md)采用相同的 [General-SFT 固定版本](https://huggingface.co/datasets/OpenOneRec/OpenOneRec-General-SFT/tree/4b8e43913aeb8e6c66b9253df4ab64ecc77dfd6c)。从首分片按原始顺序取前 8 条对话训练、随后 4 条独立验证。每条保留末尾至多 256 个 token。两卡各取 1 条，完成 4 次全参数更新，均处于 AdamW 的 500 步预热期。验证损失按有效预测 token 数加权，只检查训练与跨卡同步，不折算成推荐召回率。

昆仑芯 P800 使用组内设备原型。宿主机先确认两张空闲 P800，仅映射该卡对，并将宿主机核对的两个 UUID 以逗号分隔传入容器环境变量 `P800_UUIDS`。使用全新的输出目录；已验证的厂商镜像将 `nccl` 接口分发到 XCCL，切换到修复版 [FlagCX](https://github.com/FlagRT/FlagCX/pull/6) 时显式改为 `--collective flagcx`，两次结果分开保存。

```sh
set -e
gate=dev/communication/training/checkpoint_training_gate.py
torchrun --standalone --nproc-per-node=2 "$gate" train \
  --runtime-root dev/device-context/prototype --platform kunlun --collective nccl \
  --model onerec --weights /weights/OneRec-8B --train /data/sft-train.json \
  --held /data/sft-held.json --steps 4 --batch 2 --eval-rows 4 --out /out/xccl
python "$gate" verify --out /out/xccl
```

**P800 实测。** [双端复核记录](../results/20261217-p800/onerec-sft.json)中的训练、验证文件及初始参数摘要与昇腾、平头哥一致。原生 XCCL 和 FlagCX 各完成 4 步全参数训练（83.91 亿参数）。每步对 399 个张量各抽取一个中点梯度，与两端独立均值对照，两条路径最大抽样误差均为 0。两卡及两条路径的最终权重摘要一致，独立验证的 1,020 个预测 token 平均负对数似然均从 1.09827 降至 1.09623。两次启动器均正常退出，模型覆盖只计一次。

### 复核

数据根目录分别包含 `triplet-15/` 或 `train/`、`test/`：

```sh
python dev/communication/training/verify_formal_retrieval.py text /data/t2ranking
python dev/communication/training/verify_formal_retrieval.py vl /data/coco
```

清单中的全部大小与摘要均核对过项目指定的魔搭发布端和 Hugging Face 同名发布端。校验不修改原始分片，不下载、发布或生成训练数据。

### PLE 对照

使用[两进程入口](../training/ple_census_full.py)；先创建输出目录，再执行：

```sh
torchrun --standalone --nproc-per-node=2 dev/communication/training/ple_census_full.py /data/census-income.zip /out/ple
```

CPU 对照显式加 `--device cpu`。教育、婚姻、收入和样本权重不作输入，类别词表和数值标准化只用训练集拟合。最后一个奇数大小的批次不填充、不重复，按两端的真实样本数做梯度平均。双端校验包含初始、末次、按验证集收入 AUC 选中的模型三组权重摘要。

这是一次固定种子的通信功能测试。论文没有给出唯一的调参胜出学习率和训练步数；本入口用 Adam、学习率 0.001、全局批量 512、3 个周期，无预热、衰减、早停、权重衰减或梯度裁剪。模型沿用本方向两层专家网络；不以此复现论文多次调参所得的相对增益。两进程 CPU 对照完成 1,170 次更新，测试集收入 / 婚姻 AUC 分别为 0.94322 / 0.99407；不计入 PPU 或昇腾通过数。

**平头哥真武 ZW810E 双卡实测。** 采用同一份 UCI 文件、划分、种子和参数，两卡分别处理 299,286 和 299,283 条样本（合计为全训练集的 3 轮），共执行 1,170 次同步更新。两端初始参数相同，训练后的参数均有变化且逐字节一致；进程组关闭后启动器正常退出（0）。按验证集收入 AUC 选中第 3 轮，在独立的 49,881 条测试样本上，收入 / 婚姻 AUC 为 **0.94318 / 0.99406**。两项与同配置 CPU 对照的绝对差分别小于 0.00004 和 0.000003。见[两卡及 CPU 的逐端数值记录](../results/20261210-platforms/ppu/ple-full/)。这是 PLE 在该芯片上的全量数据通信记录；不以 CPU 替代 A100。

**昇腾 910C 双卡实测。** 同一入口加 `--device ascend`，使用 torch_npu 注册的 HCCL 后端。数据、划分和训练参数与平头哥相同。两张卡各完成 1,170 步，训练后的权重与初始权重不同，两端最终权重摘要一致，启动器正常退出。按相同规则选中第 3 轮，独立测试集收入 / 婚姻 AUC 为 **0.94322 / 0.99407**。见[昇腾逐端数值记录](../results/20261210-platforms/ascend/ple-full/)。本次新增的是 PLE 在昇腾上的全量数据验证，不重复计入六模型短训覆盖。
