# 910C 组件对照与算子重放环境

按[团队发布索引](../../../../images/RELEASE_INDEX.yaml)和 [910C 锁定规则](../../../../stack.lock.910c.v4.yaml)引用现行[团队训练/通信基座环境](train.md)（`dev/images/ascend-train-comm/v4/env/v0`，内置 `FlagTree 3.5.1`、`FlagGems`、`flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0` 与 `cann-shmem 1.6.0`）。完整 SHA、镜像 ID、输入指纹、团队脚本和环境文件校验值见[第三批版本锁](../../../delivery/ascend910c-comm-telemetry-replay-r3/versions.json)。

## 准备

- 指定的 910C 验收节点（本批 `npu1-25`），具备 Docker Compose v2、npu-smi、Git、tar、含 PyYAML 的 Python 3.9+ 和可写 `/tmp`（建议预留 10 GiB）。
- 预先载入团队锁定镜像 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`（镜像 ID `sha256:9d3b597d60b6...`）。
- 协调仓根目录含 `FlagPerf@039ed9a6` 与 `FlagCX@62fe6153`（可通过 `COMP_FLAGCX` / `COMM_FLAGCX` / `ORACLE_FLAGCX` 指向本地干净克隆）；模型目录（`FLAGRT_MODELS_DIR`，默认仓根同级 `models`）含完整本地 `Qwen3-Embedding-0.6B`（通过临时 `compose.case.yml` 只读挂载至 `/workspace/models:ro`）。
- 2 枚空闲 910C die（满足 `v4/env/v0` 双 die 映射契约），按 2026-12-19 单 die 门禁核验；组件对照与算子重放均通过 `ASCEND_RT_VISIBLE_DEVICES=0` 绑定逻辑卡 0（对应物理 die A）执行。

## 执行和回收

```bash
bash dev/performance/cases/components-replay-ascend910c/run.sh
```

入口在节点 `/tmp` 准备隔离副本并校验锁定文件 SHA-256，执行 `dev/lib/baseline.py check` 启动前后双核对与 910C 单 die 探针，启动锁定 `v4/env/v0` 容器；容器内离线安装 `flagperf-inference==0.3.0` 后串行完成：
1. **精度组件对照**（BF16、FlagTree 3.5.1、`FlagGems off` vs `FlagGems on [pow_tensor_scalar, add]`，采集全部 31 个层边界与 `<root>.layers.9` 内全部算子张量 blob）及未声明差异负例阻断；
2. **性能组件对照**（同组件轴 `preset: perf`，`warmup=1, forwards=3`、`attach_runner_results=true`）及未声明差异负例阻断；
3. **双算子重放闭环**（基于精度对照产出的 `replay.yaml` 并关联性能 Store，对原生算子 `aten::softmax.int` 与 FlagGems 路由算子 `aten::pow.Tensor_Scalar` 分别执行 `replay prepare` + 双侧独立进程 `replay run` + `report oracle --replay-ref-run --replay-cmp-run`）；
4. **可搬运归档恢复复算与离线 HTML 重绘**。

无论成败均移除本次容器与探针容器并核验双 die 回落至空闲基线。默认仅写入 `/tmp`，显式传入 `--update-evidence` 时回写仓内 `evidence/summary.json`。
