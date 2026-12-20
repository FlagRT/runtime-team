# 910C Base Benchmark 验收环境

按[团队发布索引](../../../../images/RELEASE_INDEX.yaml)和 [910C 锁定规则](../../../../stack.lock.910c.v4.yaml)引用现行[团队训练/通信基座环境](train.md)（`dev/images/ascend-train-comm/v4/env/v0`，镜像 ID `sha256:9d3b597d60b6...`，内置 `Torch-FL 0.1.0@162582d6`、`FlagGems@f7ae8e6b`、`FlagTree 3.5.1@15ec1a6c` 及团队固化三组件 + `cann-shmem 1.6.0`，仅挂载覆盖 `FlagCX@62fe6153`）。完整 SHA、镜像 ID、团队脚本和环境文件校验值见[第四批版本锁](../../../delivery/ascend910c-base-toolkit-op-r4/versions.json)。

## 为什么采用 `v4/env/v0` + `TORCH_DEVICE_BACKEND_AUTOLOAD=0`

`FlagPerf@840971be`（`base/` 与 `039ed9a6` 零改动）的 Ascend Base Benchmark 驱动（`base/benchmarks/drivers/ascend.py`）使用 `Torch-FL`（`torch.device("flagos:<local_rank>")`），其中 `computation-INT8` 依赖 `flag_gems.ops.scaled_mm` 与 FlagTree Triton 编译器，`interconnect-MPI_intraserver` / `interconnect-P2P_intraserver` 依赖 `DIST_BACKEND="flagos"`（Torch-FL `ProcessGroupFlagOS` → `FlagCX`）。团队锁定环境 `ascend-train-comm/v4/env/v0` 已完整预装上述组件；按 `dev/stack.lock.910c.v4.yaml` `device_registration` 口径，`v4` 默认走 Route A（`torch_npu` autoload），而在需要启用 `Torch-FL` 的进程中显式传入 `TORCH_DEVICE_BACKEND_AUTOLOAD=0` 即可合法激活 `PrivateUse1="flagos"`，无需使用 FlagPerf 历史私有特权镜像，也不改动团队锁定环境或 FlagPerf 源码。

## 准备

- 指定的 910C 验收节点（本批为 `npu1-25`），进入共享协调仓根目录。需 Docker Compose v2、可访问 Docker 的账号、Git、tar、`npu-smi`、含 PyYAML 的 Python 3.9+（`npu1-25` 请先 `export PATH="$HOME/.local/share/flagrt-host/bin:$PATH"`）及可写本机 `/tmp`。
- 预先载入团队锁定镜像 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`（镜像 ID `sha256:9d3b597d60b6...`）。
- 协调仓根目录的 `FlagPerf` 与 `FlagCX` 各含锁定提交 `840971be` 与 `62fe6153`（若根 `FlagCX` 停在其他提交，可用环境变量 `BASE_FLAGCX` 指定干净副本）。
- **910C 单 die 设备门禁（2026-12-19 修订）**：需 2 枚健康 `OK`、零计算进程、HBM < `4096 MiB` 的空闲 die（优先同板卡 die 对，如 `0,1`），逐枚通过单 die 探针容器实测 `os.open(/dev/davinci<die>, O_RDWR)` 与 `torch_npu.npu.device_count()==1`，并核查无并存容器在所选 die 上持有活跃 NPU 进程。不操作他人容器。

## 执行和回收

```bash
bash dev/performance/cases/base-benchmark-ascend910c/run.sh
```

入口在节点 `/tmp` 准备隔离副本并校验全部团队基线文件 SHA-256，先校验全部 15 个 Ascend Base Case 的官方静态规划（10 项 `applicable` + 5 项不支持项自动 `skipped`），再经 `baseline.py check` 启动前后双核对拉起锁定 `v4/env/v0` 容器；容器内依次经官方 `base/benchmark_worker.py` 执行 4 项算力（FP16/BF16/FP32/INT8）、3 项访存与传输（D2D/H2D/D2H）、1 项单卡隔离 HBM 容量（OOM）与 2 项双卡通信（MPI AllReduce + P2P smoke），宿主机同步运行官方 `UsageMonitor`（`npu-smi info -t usages`）、`preflight.py` 与 `generate_benchmark_report.py` 生成完整报告与利用率曲线。无论成败均归还临时挂载目录属主、彻底移除容器与探针并核验双 die HBM 回落与零残留。默认仅写 `/tmp`，加 `--update-evidence`（或 `FLAGPERF_UPDATE_EVIDENCE=1`）回写仓内 `evidence/summary.json`。
