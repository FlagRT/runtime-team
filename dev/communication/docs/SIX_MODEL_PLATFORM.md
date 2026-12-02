# Six training consumers: platform qualification

**Historical first-pass communication check.** For real backbone/adaptor
training, held-out metrics and the separate project acceptance criteria, use
the [follow-up training report](SIX_MODEL_TRAINING_GATE.md). This page's
6/6 count does not sign off a platform's accuracy or efficiency.

Scope: single-node **two-device data-parallel communication**, not end-to-end
quality, inference, full-parameter tuning or TP/PP. Count one cell per chip and
model; a host control, an old fixture, or a weight-only download earns no cell.
The six consumers are ESMM, DLRM, PLE, OpenOneRec/OneRec-8B,
Qwen/Qwen3-Embedding-0.6B and Qwen/Qwen3-VL-Embedding-8B.

## Reproduction

Use the current train baseline from `dev/images/RELEASE_INDEX.yaml`. Inspect
the local image ID before building `../env/consumer.Dockerfile` with that
reference as `BASE_IMAGE`; the consumer adds no packages. Start a private
container with only the selected idle pair, mount data read-only, and provide a
fresh evidence directory. Use an outer launcher timeout. No datasets, weights
or individual training examples are distributed in this repository.

For scheduled runs use `training/run_six_on_platform.py` and
`training/six_model_inputs.json` (relative paths under your private data
root). Pass `--platform`, `--collective`, `--inputs`, `--manifest`,
`--output` and `--runtime-root`. `--check-only` records input presence
without grabbing devices or marking a training pass. Execution is sequential
on the selected pair. A missing input stays missing; a failed worker or
timeout stops later submissions. Use a fresh output directory for each run.

```sh
# From the repository root in that container (single node).
T=dev/communication/training
python -m torch.distributed.run --standalone --nproc-per-node=2 "$T/run_tabular_case.py" run \
  --model ple --platform ascend --data /data/census-income.zip --out /evidence/ple
python "$T/run_tabular_case.py" verify --out /evidence/ple
# Same entry for esmm (joined train CSV) or dlrm (40-column labeled Criteo TSV).
# Checkpoint runs: exactly two real records per step, no synthesized fallback.
python -m torch.distributed.run --standalone --nproc-per-node=2 "$T/run_checkpoint_pair.py" run \
  --model qwen-text --platform ascend --weights /weights/Qwen3-Embedding-0.6B \
  --data /data/stsb-pairs.json --steps 4 --out /evidence/qwen-text
python "$T/run_checkpoint_pair.py" verify --out /evidence/qwen-text
```

The tabular oracle compares every reduced gradient and updated parameter with a
CPU global batch at each step. For checkpoints, save rank-local pre-reduction
gradients for the trainable RMSNorm and independently recompute their mean on
the host. Both verifiers require two completed workers and identical, changed
final parameters. The checkpoint test uses real full-size backbones with **only
the final RMSNorm trainable**. Its in-batch negatives and short sequences test
training functionality, not paper-performance reproduction.

| Consumer | Source / qualification data |
|---|---|
| PLE | [paper](https://doi.org/10.1145/3383313.3412236) and [UCI Census Income (KDD)](https://archive.ics.uci.edu/dataset/117/census+income+kdd); first 1,600 training rows. Income and marital labels and sampling weight excluded from features. |
| ESMM | [paper §3.1](https://arxiv.org/abs/1804.07931); [PaddleRec's Ali-CCP training extract](https://github.com/PaddlePaddle/PaddleRec/blob/656326adf3c4117c11ec0eff5e8f61acd8191c2a/datasets/ali-ccp/run.sh), not its test file. First 1,500 no-clicks, 96 clicks without purchase and 4 purchases in file order. Shared 18-D embeddings with bounded vocabulary, two towers, CTR and joint purchase probability. Adam with paper betas and epsilon. |
| DLRM | [paper](https://arxiv.org/abs/1906.00091), SGD and LR 0.1 from the [Kaggle setup](https://github.com/facebookresearch/dlrm/blob/9bc1bc3602aea22afad3206910cec50f2dbe7364/bench/dlrm_s_criteo_kaggle.sh). First 1,600 labeled chronological rows of the publisher's [DAC sample](https://huggingface.co/datasets/Recommenders/criteo/tree/1d462d3f6add11c4b4d5b7567da59a3311ee909e), not the full benchmark split. |
| OneRec-8B | [project SFT recipe](https://github.com/Kuaishou-OneRec/OpenOneRec/blob/main/pretrain/examples/posttrain_sft.sh), [author General-SFT train data](https://huggingface.co/datasets/OpenOneRec/OpenOneRec-General-SFT). JSON array of actual role/content conversations. Not RecIF recommendation-task quality. |
| Qwen3-Embedding-0.6B | [author fine-tuning example](https://github.com/QwenLM/Qwen3-Embedding/blob/main/docs/training/SWIFT.md), [STS-B train](https://huggingface.co/datasets/sentence-transformers/stsb). Positive sentence pairs; JSON objects with query/document strings. |
| Qwen3-VL-Embedding-8B | [report §3 and Appendix A](https://arxiv.org/abs/2601.04720), MS-COCO train2017 image/caption pairs; query = caption, document = relative path to real image. No text-only substitute. |

## Milestones

By Dec 6: all six consumers on Ascend 910C. By Dec 14: repeat all six on
T-Head PPU and finish C14 with memory/scheduling (no premature buffer reuse,
rank/batch agreement, fail-stop). By Dec 21: all six on Kunlun P800;
qualify its first collective independently before loading models. Dec 22–31
is reserved for fixes, reruns and C15 handoff (operation, rank, group,
duration and error fields, phase report). These are targets, not test results.

## 910C results and qualification boundary

Both local ranks ran on the Ascend 910C (`Ascend910_9382`) using two dies on
different physical NPUs (6 and 7). HCCL and the released FlagCX extension
were tested in separate fresh process groups on the same input, using explicit
gradient averaging, not the native DDP wrapper. FlagCX on Ascend itself uses
the HCCL hardware adaptor: these are two software paths, not two independent
interconnects. See [both runs per model](../results/20261203-ascend-six/dual-route-summary.json).

| Model | Steps per path / source data used | Worst gradient difference across both paths |
|---|---|---:|
| ESMM | 50 / 1,600 labeled Ali-CCP examples incl. 4 purchases | 2.39e-7 |
| DLRM | 50 / 1,600 Criteo DAC sample examples incl. 333 clicks | 2.61e-7 |
| PLE | 50 / 1,600 Census-Income training rows, income + marital status | 2.99e-8 |
| OneRec-8B | 4 / 8 conversations, OpenOneRec-General-SFT train | 0 |
| Qwen3-Embedding-0.6B | 4 / 8 positive STS-B train pairs | 0 |
| Qwen3-VL-Embedding-8B | 4 / 8 real COCO train2017 images with captions | 0 |

For the last three rows, the error is the comparison of the reduced **trainable**
gradients against the host average of both rank-local gradients, not a quality
metric or an independent full-checkpoint CPU run. The three checkpoint runs
trained 4,096 / 1,024 / 4,096 final RMSNorm weights respectively. Every launch
ended with bit-identical parameters between its own ranks. Across fresh HCCL
and FlagCX launches, four models were bit-identical; ESMM and DLRM met the
numerical oracle on both paths but were not bit-identical between launches.
We reran those two models on both paths for another 50 steps per launch and
compared every final parameter directly on the host. ESMM: 581,668 parameters,
maximum absolute path difference 8.94e-7; DLRM: 65,513 parameters, 2.38e-7.
These four diagnostic reruns do not increase model coverage.

Consumer base: published Ascend train-comm v3 image ID `e13a15d0d02b`.
The **baked** extension (`4e0e0cb`) aborted both PLE workers with
`free(): invalid pointer` (SIGABRT), not a pass. The **current env/v2**
FlagCX overlay (`62fe6153852658f17e729a06be4da1c766201ef7`, native extension
SHA-256 `b189f3fe2df5791b2c2014bd531ffefd1080520a330ee252f213d4b8ba5f1343`)
passed all six. This exercise loaded that verified extension inside an isolated
consumer container; it did not reinstall the host environment or certify the
other env/v2 packages. With the overlay active, pass `--collective flagcx`
on Ascend to repeat the comparison. To rebuild the summary, put receipts in
model-named folders under each path and run `compare_six_routes.py HCCL_DIR FLAGCX_DIR`.

### Seven settings used in these functional runs

Values below describe exactly the bounded runs, not unreported original
training settings. Source priority: matching paper stage, author recipe, then
explicit device/test choice. No early stopping was used: all runs had a fixed
step budget. Recorded gradient norms are pre-clipping L2 norms. Warmup and
clipping below are distinct from monitoring the observed gradient norm.

| Model | Base/peak LR | Warmup | Optimizer | LR schedule | Early stop | Weight decay | Grad clip |
|---|---:|---:|---|---|---|---:|---|
| ESMM | 1e-3 | 0 | Adam, paper β=(.9,.999), ε=1e-8 | constant | off | 0 | none |
| DLRM | 0.1 | 0 | SGD | constant | off | 0 | none |
| PLE | .01 | 0 | SGD | constant | off | 0 | none |
| OneRec-8B | 2e-4 | 500 steps | AdamW | author warmup → cosine; ran first 4 warmup steps only | off | .1 | 1.0 |
| Qwen3-Embedding-0.6B | 6e-6 | 0 | AdamW | short linear decay | off | 0 | 1.0 |
| Qwen3-VL-Embedding-8B | 5e-5 | 5%, one step here | AdamW | warmup → short linear decay | off | 0 | 1.0 |

ESMM optimizer is specified in the paper; DLRM uses the Kaggle SGD recipe.
PLE's short-run optimizer settings are communication controls, not a claim to
reproduce the reported AUC. OneRec uses the named SFT script above for LR,
warmup, decay, clipping and schedule. For the two Qwens the text example
above and the [VL integration recipe](https://github.com/modelscope/ms-swift/blob/main/examples/train/embedding/qwen3/qwen3_vl_emb.sh)
provide the respective LRs; VL warmup also follows that recipe. Where a
setting is not attributed here, it is a functional-run choice or optimizer
default. The author/framework training examples are not the original proprietary
pretraining mixture. All 8 large weight files matched the published checkpoint
hashes before sign-off: [OneRec](https://huggingface.co/OpenOneRec/OneRec-8B/tree/29f95b3da63a4bbc00a1cd3aeee948efb2ff40ff),
[Qwen text](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3),
[Qwen VL](https://huggingface.co/Qwen/Qwen3-VL-Embedding-8B/tree/2c4565515e0f265c6511776e7193b22c0968ddc7).

For the exact input selection, use the first 8 conversations (source
field `messages` is JSON-encoded) from `filtered_0_000000.parquet` in
[General-SFT](https://huggingface.co/datasets/OpenOneRec/OpenOneRec-General-SFT/tree/4b8e43913aeb8e6c66b9253df4ab64ecc77dfd6c).
For STS-B take the first 8 positive pairs (score ≥0.75, original train order)
from [the pinned train split](https://huggingface.co/datasets/sentence-transformers/stsb/tree/ab7a5ac0e35aa22088bdcf23e7fd99b220e53308).
For COCO use the first caption from the [train caption index](https://huggingface.co/datasets/phiyodr/coco2017/tree/036f3f8291db64d17faad9b09e59dd30bb65c4d7)
and the original train2017 images, in this order: 391895, 522418, 184613,
318219, 554625, 574769, 60623, 309022.
