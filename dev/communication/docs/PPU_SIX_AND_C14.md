# 双卡训练与通信：平头哥模型验收、昇腾组件联调和昆仑芯复测

本轮按芯片和模型去重。表中的“通过”是代表输入上的双卡训练通信功能，不替代业务质量或相对 A100 的效率验收。设备上下文用于绑定和检查设备；本方向验证训练时两端的梯度、权重及通信生命周期。测试使用组内发布镜像的自有派生容器，未改动共享驱动。

## 平头哥 ZW810E：本轮新增

下表保留原有六款模型的短训记录。后续 PLE 已完成论文 Census 全量双卡验证；两款 Qwen 的完整发布分片、各模型数据依据及实测结论另见[全量测试记录](FORMAL_INPUT_GATES.md)。同一款模型不因短训和全量复测重复计数。

| 模型（两张 ZW810E） | 真实输入与训练配置 | 结果 |
|---|---|---|
| ESMM | Ali-CCP；50 步，1,600 条训练、8,192 条独立测试 | 最大梯度误差 7.08e-7；点击 AUC 0.5266。测试中仅 4 笔购买，不据此判定购买预测达标。 |
| DLRM | Criteo DAC；同等步数和样本数 | 最大梯度误差 3.58e-7；点击 AUC 0.5873。 |
| PLE | Census Income；同等步数和样本数 | 最大梯度误差 5.96e-8；收入、婚姻状态两项 AUC 分别为 0.5316、0.6432。 |
| Qwen3-Embedding-0.6B | T2Ranking，有界输入 128 条训练、16 条验证、16 条测试；原版训练器、全参数 AdamW、3 个周期 | 两次训练均完成。带双端核验的运行实际更新 3 次、595,776,512 个参数；两端初始及最终权重摘要一致，初末不同。训练损失 0.8250 → 0.2538，验证损失 1.7081 → 1.7615，测试损失 0.9345。 |
| OneRec-8B | 作者 General-SFT，8 条训练、4 条留出；全参数训练 4 步 | 8,391,013,376 个参数，两端最终摘要一致，抽查的归约梯度与独立均值最大误差 0；留出 1,020 个预测 token 的平均负对数似然 1.09804 → 1.09661。不是 RecIF 推荐召回率。 |
| Qwen3-VL-Embedding-8B | COCO 2017 原始图文对，训练来源 80 对，另取独立测试 16 对；按组内配置冻结视觉编码器，使用 Adafactor | 3 个周期、6 次实际更新；7,572,599,808 个可训练参数的最终摘要两端一致且不同于初值。最终训练、验证、测试损失分别为 0.000697、0.000080、0.001050。 |

[三款表格模型验证数据](../results/20261210-platforms/ppu/tabular/summary.json) · [文本 Qwen 双端复测](../results/20261210-platforms/ppu/qwen-text/summary.json) · [OneRec 数值摘要](../results/20261210-platforms/ppu/onerec/summary.json)。公开数据从两端原始记录核对后仅提取数值、计数与断言结果。
OneRec 的训练器和独立验证器均完成；第一次运行在验证输出后，外层宿主脚本被更新导致 shell 解析报错。因此重验取双端 JSON，没有把该外层脚本写为正常退出。

图文 Qwen 首次在反向传播时因同一参数重复通知 DDP 梯度就绪而中断。修复仅改变激活重算方式（非重入）；仍保留重算和冻结视觉编码器的配置。在相同两卡和相同输入上重跑，训练、独立测试与双端权重核对均完成。[图文 Qwen 双端实测](../results/20261210-platforms/ppu/qwen-vl/summary.json)。至此本轮平头哥六款模型双卡训练通信功能 6/6，通过数不含任何失败重试。

### 组内配置和复现

两款 Qwen 以组内 [模型参数](../../models/PARAMETERS.md) 和[数据划分](../../models/DATASETS.md)为准，使用 FlagScale 检索入口提交 `555a7d6a10dcef514e02fdfbeff60df89783f6af`。原论文或上周配置不覆盖新口径。三款表格模型的模型组参数尚未发布，沿用[已登记的来源及配置](SIX_MODEL_TRAINING_GATE.md)。OneRec 独立记录其 SFT 与 RecIF 两种用途。

1. 文本数据取 `sentence-transformers/t2ranking` 的 `triplet-15/train-00000-of-00011.parquet`。首分片共 30,920 行；按 query 固定取模，三种划分均无查询交叉；按两端重新读取的 6 份序列全部匹配。[输入审计](../results/20261210-platforms/ppu/qwen-text/input-audit.json)
2. [生成有界输入](../training/prepare_retrieval_slice.py)：从上述分片按原始顺序分别取官方三种划分的前 128/16/16 条，不重写 query 或负例。图文读取 `clip-benchmark/wds_mscoco_captions2017` 的 `train/0.tar` 和 `test/0.tar`，按照该脚本取完整图文对并查重。脚本输出供测试使用，不上传数据或模型。
3. 根据所选模型设置 `RETRIEVAL_MODEL_DIR` 及相应数据变量（见组内数据文档），使用下列命令。图文模型将 `--model text` 改为 `--model vl`。每次使用新的输出目录；两卡各自只绑定一个进程；PPU 平台的 PyTorch 设备字符串是 `cuda`，设备身份须另行确认是 ZW810E。

```bash
# 在 runtime-team 根目录执行；PYTHONPATH 包含上述固定提交的 FlagScale。
python dev/communication/training/retrieval_profile.py render --model text \
  --configs dev/models/configs --training-output /work/run/checkpoint > /work/run/recipe.yaml
FS_PLATFORM=cuda FLAGSCALE_DISTRIBUTED_BACKEND=nccl torchrun --standalone --nproc-per-node=2 \
  dev/communication/training/retrieval_rank_gate.py --config-file=/work/run/recipe.yaml
```

训练入口保留官方模型、损失和优化器。通信侧观察实际优化器更新次数，并在最终保存时对两个副本的全部可训练参数做分块摘要对照。[核验入口](../training/retrieval_rank_gate.py)。有界输入不用于推算完整数据集收敛或 A100 比值。

## 跨组件通信（C14）

昇腾 910C 两卡 HCCL 与 CPU 两进程 Gloo 对照均完成 3 种场景。正常情况按序发出 3 批；一端批次顺序不符或报告未就绪时，只发出第一批。每次通信以 1,024 个 FP32 值验和；等待并同步后才释放缓冲，旧句柄不可再次访问，池关闭后存活缓冲为 0。这里的失败是可控的批次拒绝，不是杀进程或强制卡复位。未将组件联调记作六模型通过数。

采用设备上下文 `984687f1`、FlagMemory `3b7cdb1d`、FlagScheduler `03057857` 的候选排序接口；没有启动完整在线推理服务。FlagMemory 对 `COMM_BUFFER` 只记账、不自动复用，不按普通工作区处理。[实测回执](../results/20261210-platforms/c14/) · [运行入口](../probes/c14_batch_lease.py)。将三个对应 Python 包放入 PYTHONPATH 后，运行 `torchrun --standalone --nproc-per-node=2 c14_batch_lease.py --backend hccl <新目录>`；CPU 对照用 `--backend gloo`，不验证设备事件。

## 昆仑芯 P800

同一镜像内容、4 台各一对空闲卡。三台停在首次 8 元素 FP32 求和，其中一台 rank 0 返回运行时错误 702；另外两台触发 85 秒外层超时。第四台两端均完成求和与收集各 10 次、合计 40/40 项正确，并写出关闭事件，但两个 worker 最终都退出 1，整项未过。两类失败不合并推断为同一个驱动故障。[四机回执](../results/20261210-platforms/kunlun/) · [FlagCX 验收修正](https://github.com/FlagRT/FlagCX/pull/5)。后续先在第四台定位退出，再复查原生与 FlagCX 路径并进入模型训练。
