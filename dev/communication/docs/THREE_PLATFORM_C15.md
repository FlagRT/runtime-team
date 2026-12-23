# 三平台双卡训练与通信对照（C15）

三家芯片各有 6 款模型的双卡训练记录。**18/18 按平台和模型去重**，不因多条通信路径或复测而增加。可直接横向比较的是 PLE 同数据、同配方的测试结果。两款 Qwen 的输入范围、训练方式不同，不能用下表步数或损失给芯片排名。

## 本轮新增：昇腾 910C 图文训练与通信监控

此前 Qwen3-VL-Embedding-8B 在 COCO 配方反向传播时显存不足。这次在[昇腾训练 v4](https://github.com/FlagRT/runtime-team/tree/95feed8dc92405d38b52617496298f3145fdebbd/dev/images/ascend-train-comm/v4) 的独立派生镜像上保留每卡批量 8、累积 4 次、BF16、冻结视觉编码器和 Adafactor。使用原始 COCO 训练、验证和测试划分，每轮只取每卡 4 个训练批、1 个验证批，最后每卡取 1 个独立测试批。25 个源分片通过文件校验，不等于遍历了全部图文对。

- [试验入口](../training/vl_comm_trial.py)在两个副本间先分块广播初始权重再核对摘要。早期尝试省去广播时，摘要不一致，训练在第一步前被拒绝。实际运行使用显式数据并行，未使用原生 DDP 梯度桶。
- [梯度同步](../training/replica_sync.py)先确认两卡都有同一组梯度，再按每块最多 32 MiB 原地求和、平均，最后裁剪再更新。每轮 64 对图文，3 轮共 192 样本次。每步对 7,572,599,808 个可训练参数的梯度做 652 次求和。两卡初始摘要一致，更新前后摘要不同，最终摘要一致，进程正常退出。两进程峰值分配均约 44.2 GiB。三轮均通过，尚未验证长时间运行。[训练与通信回执](../results/20261224-c15/ascend-vl.json)
- 按[监控版本锁](https://github.com/FlagRT/runtime-team/blob/95feed8dc92405d38b52617496298f3145fdebbd/dev/performance/package.lock.json)使用 FlagPerf 0.3.1 的 CommunicationProbe，在实际训练进程内采集。按通信组、组内序号核对 rank、逻辑卡号、调用类型、数据类型、输入输出字节、主机调用耗时和错误。**5,968 条双端记录对应 2,984 次调用**：初始化广播 1,011 次、求和 1,966 次、收集 2 次、同步屏障 5 次。求和中 1,956 次用于梯度，另外 10 次用于参与标记和损失统计。两端全部匹配，未见报错。所记为主机 API 耗时和每端输入量，不能换算为链路带宽。此处联调到探针和离线配对，不含监控服务部署。

## 本轮复核

**Qwen3-Embedding-0.6B，昇腾 910C**：复核既有 T2Ranking triplet-15 训练，11 个分片均通过校验，训练未设置样本上限。3 轮、7,191 次更新，AdamW 更新全部 595,776,512 个参数，两端最终权重一致。验证损失 1.4971 → 1.5741 → 1.6273，独立测试损失 1.6556（评估配置上限 256）。验证损失未随训练改善，不能据此认定检索效果提升。[双端回执](../results/20261224-c15/ascend-text.json)

**昆仑芯 P800**：[回放 7 组历史通信日志](../results/20261224-c15/p800-replay.json)。原生 XCCL 1 组和修复后的 FlagCX 3 组正常通过；另 2 组虽有完整数值记录但进程退出码为 1，1 组记录不完整，均被拦截。这里只统计控制测试，不混入模型通信量。[FlagCX 修复](https://github.com/FlagRT/FlagCX/pull/6)

## 六模型累计覆盖

表内数字为每条代表性训练路径的优化器更新次数。短训、全量训练和不同后端分别保留，不相加。

| 模型 | [昇腾 910C](../results/20261203-ascend-six/training-gate.json) | [平头哥 ZW810E](../results/20261210-platforms/ppu/) | [昆仑芯 P800](../results/20261217-p800/) |
|---|---|---|---|
| ESMM | 50 | 50 | 50 |
| DLRM | 50 | 50 | 50 |
| PLE | 50；全量 1,170 | 50；全量 1,170 | 50；全量 1,170 |
| OneRec-8B | 4 | 4 | 4 |
| Qwen3-Embedding-0.6B | STS-B 20；T2Ranking 7,191 | T2Ranking 子集 3 | T2Ranking 子集 3 |
| Qwen3-VL-Embedding-8B | LoRA 8；本轮语言侧 3 | COCO 子集 6 | COCO 子集 6 |

PLE 训练集 199,523 条、测试集 49,881 条，两项测试 AUC 依次为[昇腾](../results/20261210-platforms/ascend/ple-full/) 0.943220 / 0.994066、[平头哥](../results/20261210-platforms/ppu/ple-full/) 0.943183 / 0.994063、[昆仑芯](../results/20261217-p800/ple-full/) 0.943191 / 0.994054。按未舍入值计算，单项极差均小于 0.00004。OneRec 使用 General-SFT 的 8 条训练、4 条留出样本，仅验证双卡全参数更新；RecIF 推荐效果另行评估。[覆盖回归检查](../tests/test_december_evidence.py)

平头哥的两款 Qwen 仅列已归档的子集结果；本轮未取得后续长任务的双端退出记录。

## 复测方式

沿用[输入约定](PPU_SIX_AND_C14.md)的 FlagScale 固定版本、组内模型配置和 COCO 原始分片。准备两张空闲的 910C 卡，在已安装上述 FlagPerf 包的独立环境中设置 `RETRIEVAL_MODEL_DIR`、`RETRIEVAL_COCO_TRAIN`、`RETRIEVAL_COCO_TEST`；FlagScale 在 PYTHONPATH 中。以下从仓库根目录运行：

```bash
export FLAGSCALE_DEVICE=npu FS_PLATFORM=npu FLAGSCALE_DISTRIBUTED_BACKEND=hccl
export PYTORCH_NPU_ALLOC_CONF=expandable_segments:True
export COMM_TRIAL
COMM_TRIAL=$(mktemp -d)
python dev/communication/training/retrieval_profile.py render --configs dev/models/configs \
  --model vl --training-output "$COMM_TRIAL/checkpoint" > "$COMM_TRIAL/config.yaml" || exit 1
rc=0
torchrun --standalone --nproc-per-node=2 dev/communication/training/vl_comm_trial.py \
  --config-file="$COMM_TRIAL/config.yaml" || rc=$?
printf '%s\n' "$rc" > "$COMM_TRIAL/launcher.exit"
python dev/communication/probes/paired_training.py "$COMM_TRIAL" "$COMM_TRIAL/launcher.exit"
```

该入口专用于短程联调，保留每卡摘要、指标和事件，不写出模型权重。配对检查同时要求启动器退出码为 0、每步梯度输入字节数与全部可训练参数相符、最终收集及关闭屏障完整。仅有一端日志或单项数值正确不能通过。原始数据、权重及逐条日志不进仓库。
