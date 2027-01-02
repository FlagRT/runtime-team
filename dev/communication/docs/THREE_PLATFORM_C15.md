# 三平台双卡训练与通信对照（C15）

三家芯片各有 6 款模型的双卡训练记录。**18/18 按平台和模型去重**，不因多条通信路径或复测而增加。可直接横向比较的是 PLE 同数据、同配方的测试结果。两款 Qwen 的输入范围、训练方式不同，不能用下表步数或损失给芯片排名。

## 年末复测：昆仑芯双卡采集与平头哥长任务

**昆仑芯 P800，PLE。** 在[训练镜像 v3](https://github.com/FlagRT/runtime-team/blob/650215cf58e0c98d1f3c6f9729cc8173f5ece99b/dev/images/kunlun-operator-runtime/v3/image.baseline.yaml) 的独立派生环境使用原生 XCCL（PyTorch 注册名 nccl）。同一份 UCI Census、种子 42、全局批量 512、Adam 0.001。两组各训练 199,523 条 × 3 轮、1,170 步，验证和独立测试各 49,881 条。第一组用默认 DDP；第二组用 DDP 通信钩子显式平均梯度，并用 FlagPerf 0.3.1 采集。两个进程在两组中的最终权重摘要完全相同，两项独立测试 AUC 都是 0.943191、0.994054。[双卡对照](../results/20261231-c15/p800-ple.json) · [CPU/Gloo 对照](../results/20261231-c15/cpu-ple.json)

- 每步 56,720 个 FP32 梯度元素，每端输入 226,880 字节。两端 2,340 条记录配成 1,170 次求和，逐步核对通信组、卡号、桶序、负载和结束标记，无遗漏。只统计第二组的梯度交换，不统计初始化和评估。显式同步改变了执行路径，不用这组数据推断采集开销或链路带宽。
- 首次容器禁网时，进程集合遇到主机名解析失败；指定本机地址后，XCCL 仍报无可用网卡。改用容器桥接、仅映射所选两卡和控制设备后，两组正常退出。以上为单机训练，未做跨机验证。

**平头哥 ZW810E，Qwen 双卡长任务复核。** 两项均在当时的 v2 训练环境完成。本周核对两个进程的原始回执、退出码、数据清单及独立测试结果，非 v4 重跑。两项各训练 3 轮，训练未设样本上限，评估上限为 256。两卡最终权重逐模型一致，且均不同于初值。[双端核对结果](../results/20261231-c15/ppu-retrieval.json)

| 模型、原始数据 | 更新步数 | 验证损失（逐轮） | 独立测试损失 |
|---|---:|---|---:|
| Qwen3-Embedding-0.6B，T2Ranking 11 个分片 | 7,191 | 1.48959 → 1.56502 → 1.62135 | 1.650348 |
| Qwen3-VL-Embedding-8B，COCO 25 个分片，冻结视觉编码器 | 4,992 | 0.007520 → 0.007519 → 0.007466 | 0.005594 |

文本模型在平头哥和昇腾的验证损失均逐轮上升。训练通信一致，不等同于检索效果改善。

**昇腾 910C。** 已补充每步权重摘要、梯度范数和显存峰值校验。复测时两台机器设备均已映射，独立容器预检未见可用设备，12 步实测未启动。回放前期昇腾图文记录及本次昆仑芯记录，两组原始记录均通过；分别注入 8 种记录异常，16/16 被检出，包括两端字节数同时填错及整步缺失后重排序号。[离线回放](../results/20261231-c15/fault-replay.json)仅验证检查逻辑，不属于硬件故障测试。

## 前期实测：昇腾 910C 图文训练与通信监控

此前 Qwen3-VL-Embedding-8B 在 COCO 配方反向传播时显存不足。这次在[昇腾训练 v4](https://github.com/FlagRT/runtime-team/tree/95feed8dc92405d38b52617496298f3145fdebbd/dev/images/ascend-train-comm/v4) 的独立派生镜像上保留每卡批量 8、累积 4 次、BF16、冻结视觉编码器和 Adafactor。使用原始 COCO 训练、验证和测试划分，每轮只取每卡 4 个训练批、1 个验证批，最后每卡取 1 个独立测试批。25 个源分片通过文件校验，不等于遍历了全部图文对。

- [试验入口](../training/vl_comm_trial.py)在两个副本间先分块广播初始权重再核对摘要。早期尝试省去广播时，摘要不一致，训练在第一步前被拒绝。实际运行使用显式数据并行，未使用原生 DDP 梯度桶。
- [梯度同步](../training/replica_sync.py)先确认两卡都有同一组梯度，再按每块最多 32 MiB 原地求和、平均，最后裁剪再更新。每轮 64 对图文，3 轮共 192 样本次。每步对 7,572,599,808 个可训练参数的梯度做 652 次求和。两卡初始摘要一致，更新前后摘要不同，最终摘要一致，进程正常退出。两进程峰值分配均约 44.2 GiB。三轮均通过，尚未验证长时间运行。[训练与通信回执](../results/20261224-c15/ascend-vl.json)
- 按[监控版本锁](https://github.com/FlagRT/runtime-team/blob/95feed8dc92405d38b52617496298f3145fdebbd/dev/performance/package.lock.json)使用 FlagPerf 0.3.1 的 CommunicationProbe，在实际训练进程内采集。按通信组、组内序号核对 rank、逻辑卡号、调用类型、数据类型、输入输出字节、主机调用耗时和错误。**5,968 条双端记录对应 2,984 次调用**：初始化广播 1,011 次、求和 1,966 次、收集 2 次、同步屏障 5 次。求和中 1,956 次用于梯度，另外 10 次用于参与标记和损失统计。两端全部匹配，未见报错。所记为主机 API 耗时和每端输入量，不能换算为链路带宽。此处联调到探针和离线配对，不含监控服务部署。

## 前期复核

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
| Qwen3-Embedding-0.6B | STS-B 20；T2Ranking 7,191 | T2Ranking 7,191 | T2Ranking 子集 3 |
| Qwen3-VL-Embedding-8B | LoRA 8；语言侧 3 | COCO 语言侧 4,992 | COCO 子集 6 |

PLE 训练集 199,523 条、测试集 49,881 条，两项测试 AUC 依次为[昇腾](../results/20261210-platforms/ascend/ple-full/) 0.943220 / 0.994066、[平头哥](../results/20261210-platforms/ppu/ple-full/) 0.943183 / 0.994063、[昆仑芯](../results/20261217-p800/ple-full/) 0.943191 / 0.994054。按未舍入值计算，单项极差均小于 0.00004。OneRec 使用 General-SFT 的 8 条训练、4 条留出样本，仅验证双卡全参数更新；RecIF 推荐效果另行评估。[覆盖回归检查](../tests/test_december_evidence.py)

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

### 原始数据 PLE 对照

按[监控组件锁](https://github.com/FlagRT/runtime-team/blob/650215cf58e0c98d1f3c6f9729cc8173f5ece99b/dev/performance/package.lock.json)在采集组启动时安装校验过的 wheel，不修改共享镜像。通过 xpu-smi 复核空闲后按设备次编号映射两卡，容器内可见序号 0,1；将宿主选中两卡的 UUID 以逗号分隔传入 P800_UUIDS。设置 CENSUS 为 UCI 原始压缩包路径。单机专用容器中执行：

```bash
out=$(mktemp -d)
for group in baseline observed; do
  mkdir "$out/$group"
  opt=()
  if [ "$group" = observed ]; then opt+=(--trace-gradients); fi
  rc=0
  python -m torch.distributed.run --master-addr=127.0.0.1 --master-port=29871 --nproc-per-node=2 \
    dev/communication/training/ple_census_full.py "$CENSUS" "$out/$group" --device kunlun "${opt[@]}" || rc=$?
  printf '%s\n' "$rc" > "$out/$group.exit"
  if [ "$rc" != 0 ]; then exit "$rc"; fi
done
python dev/communication/probes/ple_compare.py "$out/baseline" "$out/observed" \
  "$out/baseline.exit" "$out/observed.exit"
```

将两组显式采集记录保留在本地，运行 `python dev/communication/probes/replay_faults.py "$VL_TRIAL" "$out/observed"`；VL_TRIAL 指向已完成的昇腾图文试验目录。脚本先验原始日志，再在内存副本上修改记录。

昇腾扩展试验需在上面的图文启动命令前另设 `export COMM_UPDATES_PER_EPOCH=4`，检查时显式追加 `--updates-per-epoch 4`，三轮共需 12 步，两端均须有逐步记录。历史三步结果不能通过该检查。显存为每步 PyTorch 峰值分配量，不是整卡占用；逐步权重摘要会增加耗时，仅用于核验。
