# 910C Operation 算子评测与诊断环境

按[团队发布索引](../../../../images/RELEASE_INDEX.yaml)和 [910C 锁定规则](../../../../stack.lock.910c.v4.yaml)引用现行[团队训练/通信基座环境](train.md)（`dev/images/ascend-train-comm/v4/env/v0`，镜像 ID `sha256:9d3b597d60b6...`）。完整版本与校验值见[第四批版本锁](../../../delivery/ascend910c-base-toolkit-op-r4/versions.json)。

## 为什么采用 `v4/env/v0` + `--execution local`（零外部 shim、零 `PYTHONPATH` 覆盖）

1. `FlagPerf@840971be`（PR #22，合入提交 `018e644b`）的 Ascend Operation 适配器（`operation/vendors/ascend/adapter.py`）使用 `Torch-FL`（`flagos:0`）、`FlagGems`、`FlagTree 3.5.1` 及 CANN `msprof`/`mstx`，团队锁定 `ascend-train-comm/v4/env/v0` 已全部预装；且 `operation/run.py` 原生内置 `--execution local` 与 `TORCH_DEVICE_BACKEND_AUTOLOAD=0`，可在团队锁定容器内直接运行，无需再拉起 FlagPerf 历史私有特权镜像。
2. **原生兼容固化包**：`FlagPerf@840971be` 已为 `operation/runtime/` 补建 `__init__.py` 常规包声明（PR #22），彻底消除团队 `v4` 镜像固化包 `flagos-device-context 0.4.0`（`site-packages/runtime/__init__.py`）的 PEP-420 命名空间遮蔽问题，因此本样例无需挂载任何外部 shim，也不设置 `PYTHONPATH`，完全遵守基座发版说明“保持固化包来源”约束。

## 准备

- 指定的 910C 验收节点（本批为 `npu1-25`），进入共享协调仓根目录。需 Docker Compose v2、可访问 Docker 的账号、Git、tar、`npu-smi`、含 PyYAML 的 Python 3.9+（`npu1-25` 请先 `export PATH="$HOME/.local/share/flagrt-host/bin:$PATH"`）及可写本机 `/tmp`。
- 预先载入团队锁定镜像 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`（镜像 ID `sha256:9d3b597d60b6...`）。
- 协调仓根目录的 `FlagPerf` 与 `FlagCX` 含锁定提交 `840971be` 与 `62fe6153`。
- 2 枚通过 2026-12-19 单 die 门禁的空闲 die（按 `v4/env/v0` 装配要求映射两张 die，本样例仅在容器逻辑设备 0 即 `TRAIN_DIE_A` 上执行）。

## 执行和回收

```bash
# 默认模式：8 类代表算子 × both（16 任务）+ timeline profiling + 封存 report/离线 diagnose/reference-check + blocked 负例（约 10~11 分钟）
bash dev/performance/cases/operation-ascend910c/run.sh

# 可选全量矩阵模式：额外执行全量 52 算子 × 适用 dtype × both × smoke（308 适用组合，约 60 分钟）
bash dev/performance/cases/operation-ascend910c/run.sh --full-matrix
```

无论成败均归还临时目录属主、彻底移除容器与探针并核验双 die HBM 回落与零残留。默认仅写入 `/tmp`，加 `--update-evidence`（或 `FLAGPERF_UPDATE_EVIDENCE=1`）回写仓内 `evidence/`。
