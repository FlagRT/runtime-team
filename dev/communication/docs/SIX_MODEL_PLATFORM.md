# Six training consumers: platform qualification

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
