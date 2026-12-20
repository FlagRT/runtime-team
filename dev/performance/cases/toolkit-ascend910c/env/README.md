# 910C 厂商 Toolkit 验收环境

按[昇腾训练基座发版说明（2026-12-18）](../../../../../docs/基座发版说明-20261218-昇腾训练.md)“诊断命令及其宿主配套文件留在宿主侧”原则（与第三批 F05 宿主 DCMI 拓扑同源）以及 [910C 单 die 门禁规则](../../../../stack.lock.910c.v4.yaml)，在[宿主机诊断环境](host.md)直接执行 `FlagPerf@840971be`（`base/` 与 `039ed9a6` 零改动）的官方 Ascend Toolkit 采集与报告链路。完整版本与校验值见[第四批版本锁](../../../delivery/ascend910c-base-toolkit-op-r4/versions.json)。

## 为什么采用宿主机非特权直跑

1. 昇腾厂商 Toolkit（`base/toolkits/_common/ascend/A3/evidence_runner.py`）仅调用厂商原生工具 `ascend-dmi`（MindCluster ToolBox）、`npu-smi` 与 CANN `hccl_test/bin/all_reduce_test`，**不依赖 PyTorch / Torch-FL / FlagGems / vLLM**。
2. 团队现行锁定容器（`ascend-train-comm/v4/env/v0` 与 `ascend-infer-vllm/v2/env/v0`）显式使用 `runtime: runc`，不包含 `npu-smi` 与 `ascend-dmi`，且 `v4` 镜像内不含 `hccl_test` 二进制；而宿主机 `npu1-25` 已具备 MindCluster ToolBox `26.1.0`、CANN `hccl_test`、`mpich-3.2.1` 与 `npu-smi 26.1.1`。
3. 宿主机非 root 账号使用同属主 ToolBox `26.1.0` 运行时，既无需 `--privileged` 容器、也无需跨 PID 命名空间即可直接打通 H2D/D2H 与 P2P 时延测试（`ascend-dmi -l`），同时严格通过 2026-12-19 单 die 门禁仅使用选定的 2 枚空闲 die（`--device-ids <d0>,<d1>`）。

## 准备

- 指定的 910C 验收节点（本批为 `npu1-25`），进入共享协调仓根目录，需含 PyYAML 的 Python 3.9+（`npu1-25` 请先 `export PATH="$HOME/.local/share/flagrt-host/bin:$PATH"`）、Git、tar、Docker、`npu-smi`、`fuser`。
- MindCluster ToolBox `>= 26.1.0`（可通过 `FLAGPERF_TOOLBOX_DIR` 指定，默认按 `$HOME/Ascend/toolbox`、`/usr/local/Ascend/toolbox` 顺序查找满足 `>= 26.1.0` 的安装目录）。
- 宿主机 CANN（`/usr/local/Ascend/ascend-toolkit/set_env.sh` 与 `tools/hccl_test/bin/all_reduce_test`）及 `mpich-3.2.1`（`/usr/local/mpich-3.2.1`）。
- 2 枚通过 2026-12-19 单 die 门禁的同板卡空闲 die（健康 `OK`、零计算进程、HBM < `4096 MiB`、无并存容器活跃进程、单 die 探针容器实测通过）。

## 执行和回收

```bash
bash dev/performance/cases/toolkit-ascend910c/run.sh
```

入口在节点 `/tmp` 导出固定 `FlagPerf@840971be`（`base/`），校验 ToolBox 版本 `>= 26.1.0` 与官方 `base/run.py toolkit run --dry-run` 静态规划，经单 die 门禁与官方 `preflight.py` 锁定 2 枚空闲 die，执行覆盖全部 13 项 Ascend Toolkit Case（BF16/FP16/FP32/INT8 算力、D2D 带宽、HBM 容量、H2D/D2H 带宽与时延、P2P 带宽与时延、2-rank HCCL AllReduce `8K–64M`）的 `evidence_runner.py` 与官方 `generate_toolkit_report.py`，并核验退场后探针零残留、双 die 空闲且 HBM 回落。默认仅写入 `/tmp`，加 `--update-evidence`（或 `FLAGPERF_UPDATE_EVIDENCE=1`）回写仓内 `evidence/summary.json`。
