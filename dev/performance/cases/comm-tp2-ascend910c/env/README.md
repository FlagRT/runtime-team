# 910C 双卡 TP2 通信分析环境

按[团队发布索引](../../../../images/RELEASE_INDEX.yaml)和 [910C 锁定规则](../../../../stack.lock.910c.v4.yaml)引用现行[团队训练/通信基座环境](train.md)（`dev/images/ascend-train-comm/v4/env/v0`，镜像内已固化 `flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0` 与 `cann-shmem 1.6.0`，仅挂载覆盖 `FlagCX@62fe6153`）。完整 SHA、镜像 ID、输入指纹、团队脚本和环境文件校验值见[第三批版本锁](../../../delivery/ascend910c-comm-telemetry-replay-r3/versions.json)。

## 准备

- 在指定的 910C 验收节点操作（本批为 `npu1-25`），进入共享协调仓根目录。需要 Docker Compose v2、可访问 Docker 的账号、Git、tar、npu-smi、含 PyYAML 的 Python 3.9+ 和可写的本机 `/tmp`（建议预留 10 GiB 临时空间）。
- 预先载入团队锁定镜像 `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`（镜像 ID `sha256:9d3b597d60b6...`，离线归档见 `dev/images/ascend-train-comm/v4/ARCHIVE.md`）。
- 协调仓根目录的 `FlagPerf` 与 `FlagCX` 各为独立 Git 仓，需含[版本锁](../../../delivery/ascend910c-comm-telemetry-replay-r3/versions.json)指定提交（`FlagPerf@039ed9a6`、`FlagCX@62fe6153`）。若根 `FlagCX` 停在其他提交，可通过环境变量 `COMM_FLAGCX`（或 `ORACLE_FLAGCX` / `PROFILE_FLAGCX`）指向干净本地克隆。
- 模型父目录默认取协调仓同级 `models`，可用绝对路径 `FLAGRT_MODELS_DIR` 指定，其下须有完整的本地 `Qwen3-Embedding-0.6B` 目录。模型只读挂载至容器 `/workspace/models:ro`（通过临时 `compose.case.yml` 叠加，不改锁定 `env/v0` 任何文件）。
- **基线外纯 Python 运行器依赖**：`transformers==5.5.3` 执行 `tp_plan='auto'` 需要 `accelerate`。本样例在临时容器内以 `--no-deps` 安装固定版本 `accelerate==1.10.1`（SHA-256 `3621cff60b9a27ce798857ece05e2b9f56fcc71631cfb31ccf71f0359c311f11`，可通过 `FLAGPERF_ACCELERATE_WHEEL` 指定本地离线 wheel；未指定时尝试 `/tmp/r3-wheels/accelerate-1.10.1-py3-none-any.whl` 或从 PyPI 下载并校验 SHA-256），与 `flagperf-inference==0.3.0` 一同仅装于临时容器，不覆盖任何镜像固化包。
- **910C 单 die 设备门禁（2026-12-19 修订）**：需 2 枚健康 `OK`、零计算进程、HBM 小于 `4096 MiB` 的空闲 die（优先同板卡 die 对，如 `0,1`），逐枚通过无挂载单 die 探针容器实测 `os.open(/dev/davinci<die>, O_RDWR)` 与 `torch_npu.npu.device_count()==1`，并核查无并存容器在所选 die 上持有活跃 NPU 进程。不操作他人容器。

## 执行和回收

在协调仓根目录执行（若节点使用团队独立宿主 Python，先将其 `bin` 放入 `PATH` 首位）：

```bash
bash dev/performance/cases/comm-tp2-ascend910c/run.sh
```

入口在节点 `/tmp` 准备隔离副本并校验锁定文件 SHA-256，执行 `dev/lib/baseline.py check` 启动前后双核对与 910C 单 die 探针，叠加只读模型挂载启动锁定 `v4/env/v0` 容器；待 `FlagCX` 装配完成进入 `healthy` 后，在容器内离线安装 `accelerate==1.10.1` 与固定 `FlagPerf@039ed9a6` 推理包，执行 `flagprof run --check`、`--dry-run --json`、TP2 `HCCL` 与 `FlagCX` 双后端采集与组报告、双后端性能对比、未声明后端差异负例阻断、两组可搬运归档恢复复算与离线 HTML 重绘核验。

正常结束或执行出错均自动移除本次唯一 Compose 容器及探针容器，核验双 die 零残留进程、计算空闲与 HBM 回落至基线 +128 MiB 以内。默认仅把摘要写入 `/tmp`，显式传入 `--update-evidence`（或 `FLAGPERF_UPDATE_EVIDENCE=1`）时回写仓内 `evidence/summary.json`。
