# 昇腾 910C 单卡验收：Qwen3 训练与检索

在[训练 v4](../../../docs/基座发版说明-20261218-昇腾训练.md)和[推理 v2](../../../docs/基座发版说明-20261219-昇腾推理.md)中直接使用镜像内的适配器和设备组件（均为 0.4.0）。A 直接运行模型；B 通过 `fa.attach` 接入，未匹配替换规则时仍用原生实现。[实测结果和输入指纹](../docs/ascend-acceptance-20261223.md)。

## 复跑

从 `dev/framework-adapter` 目录运行。通过组内启动方式使用已分配的单卡容器，只暴露一张卡。运行前核对实际镜像 ID、可见设备和已安装的组件版本。不要挂载其他版本的组件源码。

- `MODEL_DIR`：本地 Qwen3-Embedding-0.6B 权重和 tokenizer 目录。
- `TRAIN_SHARD`：T2Ranking 的 `train-00000-of-00011.parquet`，包含 anchor、positive、negative_1 至 negative_15。训练与验证按查询分桶，未使用测试桶。
- `IMAGE_ID`：启动器给出的当前镜像完整 ID（含 `sha256:`），仅记录，不代替宿主核验。`OUT`：本次新建的可写空目录。切换镜像后重新设置这些路径和 ID。
- 两镜像需补 PyArrow 读取 Parquet。现场使用 Python 3.11、aarch64 的 PyArrow 18.1.0 离线 wheel。将 `ARROW_WHEEL` 指向已校验的本地文件，在缺少依赖的容器内执行：

```sh
ARROW_DIR=$(mktemp -d)
python3 -m pip install --no-index --no-deps --no-cache-dir --target "$ARROW_DIR" "$ARROW_WHEEL"
export PYTHONPATH="$ARROW_DIR${PYTHONPATH:+:$PYTHONPATH}"
```

下列命令均使用默认 runtime 策略（不设置 `FLAGRT_ADAPTER_*` 覆盖），batch=1、长度 48、4 个 PyTorch 线程。每次在对应镜像内设置 `OMP_NUM_THREADS=2`、`HF_HUB_OFFLINE=1` 和 `TOKENIZERS_PARALLELISM=false`。

### 训练镜像：训练后检索

```sh
python3 -B examples/qwen_t2ranking.py --device ascend --image-id "$IMAGE_ID" \
  --model "$MODEL_DIR" --shard "$TRAIN_SHARD" --rounds 6 \
  --steps 112 --warmup 12 --queries 100 --infer-warmup 12 --out "$OUT/train-long.json"

python3 -B examples/qwen_t2ranking.py --device ascend --image-id "$IMAGE_ID" \
  --model "$MODEL_DIR" --shard "$TRAIN_SHARD" --rounds 6 \
  --steps 24 --warmup 4 --queries 24 --infer-warmup 4 --out "$OUT/train-short.json"
```

训练步数含预热。每路恢复相同初始权重，更新全部 28 层的 Q/V 投影，再在验证桶比较检索排名。以下单独验证指定 RMSNorm 也不能越过禁用规则，不并入上面的性能统计：

```sh
python3 -B examples/qwen_t2ranking.py --device ascend --image-id "$IMAGE_ID" \
  --model "$MODEL_DIR" --shard "$TRAIN_SHARD" --rounds 1 --opt-in rms_norm \
  --steps 24 --warmup 4 --queries 24 --infer-warmup 4 --out "$OUT/blocked.json"
```

### 推理镜像：只做检索

```sh
python3 -B examples/qwen_t2ranking.py --device ascend --image-id "$IMAGE_ID" \
  --model "$MODEL_DIR" --shard "$TRAIN_SHARD" --rounds 6 --inference-only \
  --queries 100 --infer-warmup 12 --out "$OUT/infer-only.json"
```

这里用 PyTorch eager，不启动 vLLM。模型权重冻结，不创建优化器。训练耗时与 loss 差值为 null。同一场景内比较两路，不把原始权重的排名与微调后排名作对照。

## 验收时看什么

[样例](qwen_t2ranking.py)和[策略](adapter_policy.py)放在一起。每路完成即写入 `<输出名>.jsonl`，全部完成才汇总至 JSON，不覆盖已有文件。**进程退出成功只表示跑完**，请核对：

1. `status=complete`，两路分别为 `bare` 和 `fallback`。每组 `paired.same_ranks=true`，有训练时 `max_loss_delta=0`。MRR@10 和 Hit@1 仅针对 1 正 15 负的抽样检索。
2. B 路的 `runs[].train.summary`（有训练时）与 `runs[].inference.summary` 中，`calls=native>0`、`target=errors=0`。默认观察 28 个 SiLU，`routing.candidate_skipped=no_capability`。点名 RMSNorm 的额外对照应显示 `blocked`，113 个模块的调用都保留原生。
3. 六轮交替 AB/BA，分别查看 `train.overhead_pct` 和 `inference.overhead_pct`（B 路中位耗时 / A 路中位耗时 − 1，换算成百分比），按不超过 3% 判定，同时检查逐组波动。单轮和 CPU 控制不作性能验收。

## 本地检查

在已安装 PyTorch、Transformers、PyArrow、flagrt-framework-adapter 0.4.0、flagos-device-context 0.4.0 的环境中执行：

```sh
python3 -B -m unittest discover -s tests -p test_qwen_t2ranking.py -v
```

单测不需要权重或真卡，设备绑定用模拟接口验证。CPU 的第三路使用 ATen 验证接口，不代表 FlagGems 替换。当前样例不内置真机 Qwen 替换许可。
