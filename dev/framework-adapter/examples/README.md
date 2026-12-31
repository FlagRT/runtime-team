# 框架接入：训练和检索样例

正式镜像使用 [0.4.0](https://github.com/FlagRT/framework-adapter/releases/tag/framework-adapter-v0.4.0)。[三平台结果](../docs/三平台训练与检索对照-20261226.md)按镜像、版本分别列出。下面的昇腾命令只用于 910C。

## 昇腾 910C 单卡验收：Qwen3 训练与检索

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


## 开发原型：ESMM / DLRM

以下开发样例使用独立环境，构建方法见 [0.7.0 开发分支](https://github.com/FlagRT/framework-adapter/blob/98c977bce42a8de5594bd1ce04490d0a34db45f3/v0.4/README.md)。本节和下节可用该版做 CPU 回归。P800 试验入口仍锁定当时的 0.5.0 实验包，不能拿 0.7.0 代替。

从本目录运行。模型与读取函数复用同一 checkout 的 `dev/communication/training/tabular_case.py` 和 `tabular_validation.py`，不修改通信组实现。输入为本地有标签文件，不下载或生成替代数据。

```bash
python tabular_ab.py --model esmm --data esmm-ali-ccp-small.txt --steps 4 --batch 2 --queries 2 --trial --out esmm.json
python tabular_ab.py --model dlrm --data criteo_sample.txt --steps 20 --batch 8 --queries 40 --trial --out dlrm.json
```

默认只比裸原生和无匹配规则时的回退。加 `--trial` 先在独立模型上取一批真实输入与上游梯度，对照前向和输入梯度，筛掉缺反向入口或数值不符的候选。然后检查优先保留原生、明确点名两种策略。CPU 的 `aten_pair_control` 只验证接入逻辑。P800 需启动器核实单卡和镜像，使用 `--device kunlun --host-info ... --image-id ...`；`flag_gems_pair` 仅在本次试验作用域内启用，执行抛错即停止，不改变部署规则。单次计时不作性能准入依据。

ESMM 的原始损失用作基准；接入路径在损失与推理入口暴露两个概率计算，保留双塔和联合概率语义。DLRM 直接挂载三个非原地 ReLU。可用 `--held-data` 指定独立验证集，否则取训练后续样本；已知十条 Ali-CCP 小样按种子 1203 重排。验证特征排除训练集，单类标签不报 AUC。支持原始 40 列 Criteo TSV 和有表头的示例 CSV。详见[实测范围](../docs/三平台训练与检索对照-20261226.md)。

## 离线算子清单

原始采样使用 0.6.0 和本地 PyTorch 2.12.0。在 `dev/framework-adapter` 下运行。下例中 `GEMS_INIT` 指向本地 FlagGems 源码的 `src/flag_gems/__init__.py`，其他变量是本地输入文件或模型目录。无需安装 FlagGems，不调用加速卡。输出必须是新文件。

```bash
python -m examples.operator_inventory --model dlrm --data "$CRITEO" --flag-gems "$GEMS_INIT" --out dlrm.json
python -m examples.operator_inventory --model esmm --data "$ALI_CCP" --flag-gems "$GEMS_INIT" --out esmm.json
python -m examples.operator_inventory --model qwen --weights "$QWEN_DIR" --data "$T2RANKING_SHARD" --flag-gems "$GEMS_INIT" --out qwen.json
```

输入与 [12/26 训练和检索对照](../docs/三平台训练与检索对照-20261226.md)相同。输出包括原生分阶段调用、静态匹配和结果摘要。见[三模型完整清单](../docs/三模型算子清单与FlagGems匹配-20261226.md)。安装 0.6.0 后的跨模型采集只用原生路径。前一节的 0.5.0 四路对照可在 0.6.0 上做 CPU 回归，原 P800 入口仍锁 0.5.0。

换一版库时，直接读已存 JSON 再匹配：

```python
import json
from pathlib import Path
from flagrt_adapter.discovery import Catalog, match

native = json.loads(Path("dlrm.json").read_text())["native"]
print(match(native, Catalog.from_flag_gems("src/flag_gems/__init__.py"))["summary"])
```

## 同一份 Qwen 切换两个 CPU 矩阵乘入口

仅本地推理验证，使用隔离安装的 0.7.0 原型，NumPy 2.2.6 和 SciPy 1.15.3 为此例的可选依赖。在 `dev/framework-adapter` 下执行：

```bash
OPENBLAS_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 python -m examples.qwen_projection --weights "$QWEN_DIR" --data "$T2RANKING_SHARD" --out comparison.json
```

[样例](qwen_projection.py)固定权重和三条真实查询，先取裸原生，再对比首选、首选版本不符、没有点名三种配置，最后退出作用域复跑原生。只在隔离的 CPU 测试配置下允许无偏置的 1024→3072 投影；不增加部署资格。查看[逐路结果](../docs/qwen-projection-cpu-20261226.json)中的 `paths`，不要把库声明当作替换次数。

### 训练 v4：投影候选离线重放

[12/27 单卡结果](../docs/昇腾投影候选对照-20261227.md)：两个 torch_npu 入口实测保留原生，ATB 导入阻塞。

复用 [qwen_projection.py](qwen_projection.py)。只在独立进程临时加载 0.7.0 测试 wheel，不覆盖镜像内的 0.4.0。宿主核验 v4 完整镜像 ID、权重、分片和空闲卡后，容器只映射一张设备。每次指定一个候选，输出文件不得复用：

```bash
python3 -B qwen_projection.py --weights "$QWEN_DIR" --data "$T2RANKING_SHARD" \
  --candidate npu_linear --image-id "$IMAGE_ID" --out linear.json
```

- `npu_linear`、`npu_bmmV2` 是同一 torch_npu 包的两个入口，不能据此断言底层内核不同。前者传原始权重，后者传非连续转置视图。
- `atb` 是另一个候选库。仅在确认当前镜像内 `torch_atb` 的 Python 3.11 包和环境后试用，按 [ATB LinearParam 接口](https://www.hiascend.com/document/detail/en/CANNCommunityEdition/910/acce/ascendtb/ascendtb_01_0335.html)使用原始权重和转置标志。此链接仅作接口参考，不能证明镜像内的 ATB 9.0.0 在本芯片支持 FP32。不能用 FP16/BF16 的结果代替。
- 取第 2 层 gate、up 的真实输入、输出及上游梯度。权重冻结，只检查输入梯度。每个入口先在模型外验数值，预热 5 次，AB/BA 6 组、每组 30 次，仅在计时边界同步。训练无梯度链记 no_grad，不授权训练。
- 两处推理均通过默认容差、各自中位耗时比 <1 且至少赢 4/6 组后才做三路检索，6 个查询、6 种执行顺序，核调用数、分数、排名、退出恢复和每查询耗时。失败不原地重试。真实芯片对照未通过前不改变默认能力表。
