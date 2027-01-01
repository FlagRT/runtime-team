# performance — 性能评测、观测与诊断

**昆仑芯 P800**　累计纳入 9/9 格，达标 8 格，部分达标 1 格（O1 失败项源于团队 FlagGems 算子栈，非 FlagPerf 缺陷），未达标或受阻 0 格，累计通过 261/262 项检查（产品固定 [`FlagPerf v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2) / `dev-1.0@40c52e9b`，F01/F02/B1/O1 真机锚定直接祖先 `2bd521ff`，F03–F06/B2 沿用 `18fa059e` 证据）。[阶段交付](delivery/kunlunxin-p800-stage-20261230/README.md) · [矩阵](delivery/MATRIX.md) · [离线归档](delivery/ARCHIVE.md) · [一键复验](cases/_kunlunxin/README.md)

最近更新：2026-12-30。总组通过 [STATUS](STATUS.md) 查看验收进度与当前阻塞。生产代码由独立仓库 [FlagRT/FlagPerf](https://github.com/FlagRT/FlagPerf) 维护，本目录提供**团队成员日常上手入口**、发行制品锁、容器启动安装说明、12 月 910C 阶段验收样例及多芯片实测记录。

> 2026 年 9–11 月历史研发演进（`FlagPerf_advance` / V1–V4 / `inference_v2` 快照、历史结果状态口径表与旧镜像清单）已完整归档至 [历史研发演进归档](docs/HISTORY.md)。

---

## 团队成员 3 分钟上手速查

### 前置准备（容器启动时安装 `flagperf-inference`，不固化进基座镜像）

2026-12-29 与基座管理员确认：为避免基座镜像体积膨胀且 FlagPerf 非业务运行必需，**FlagPerf 整体（含 `flagperf-inference` wheel 与 `base/`、`operation/` 基准套件）均不固化进团队基座镜像**，改为在**启动容器时安装**（或进入容器后按需安装）。

`flagperf-inference 0.3.2`（CLI 入口 `flagprof`）是**纯 Python、零强依赖**通用 wheel（`788 KiB`，不改写 `torch`/`vllm`/`transformers` 版本，已在 `ascend-infer-vllm/v2` 与 `ascend-train-comm/v4` 上完成断网离线安装兼容性冒烟）。推荐使用一键安装脚本 [`tools/install_in_container.py`](tools/install_in_container.py)（自动按 [`package.lock.json`](package.lock.json) 核验 SHA-256，断网自动从仓内 `FlagPerf/inference` 离线构建，幂等安装不污染镜像）：

```bash
# 方式 1（推荐）：在宿主机一键幂等装进任意运行中的团队容器（也可加 --host 同时装到宿主机，TP2 加 --with-accelerate）
python3 dev/performance/tools/install_in_container.py install \
  --container flagrt-infer-v2-env-v0-910c

# 方式 2：生成容器启动时自动安装 wheel / 只读挂载 FlagPerf 仓根的 compose override（不修改锁定 docker-compose.yml）
python3 dev/performance/tools/install_in_container.py compose-override \
  --service runtime-infer --mode wheel --out /tmp/compose.flagperf.yml

# 方式 3：已在容器内且手头已有 wheel 时直接离线 pip 安装
python3 -m pip install --no-index --no-deps --no-cache-dir flagperf_inference-0.3.2-py3-none-any.whl
flagprof --version   # flagprof 0.3.2
```

> `base/` 与 `operation/` 为基准/算子评测套件，同样不入基座镜像；按下方场景 4 直接在宿主机或容器内从仓内 `FlagPerf/` 目录运行。

---

### 场景 1：在容器内采集推理或训练 Profiling

**推理脚本（`flagprof record` → `flagprof report`）**：

```bash
# 1. 低开销采集（不启用官方 profiler 时的层耗时与路由/回退清单；需完整设备事件时改为 --preset perf）
flagprof record --vendor ascend --preset perf-lite --store /tmp/fp-store -- \
  python3 your_infer_script.py

# 2. 生成可离线打开的交互式 HTML + Markdown 报告（<RUN_ID> 为上一步输出的 run 目录名）
flagprof report /tmp/fp-store/runs/<RUN_ID> --out /tmp/fp-report --work /tmp/fp-work
```

**训练脚本（`flagprof.training.ObservationSession`，FlagScale / 任意 PyTorch 训练循环）**：

```python
from flagprof.training import ObservationSession  # 导入不触发 torch 加载；未设 FLAGPROF_TRAIN_OBSERVE 时零开销 no-op

with ObservationSession.from_env() as obs:
    obs.register_model(model)
    for step, batch in enumerate(loader):
        with obs.phase("train_step", step=step):
            ...
```

打开观测仅需在启动命令前加环境变量（如 `FLAGPROF_TRAIN_OBSERVE=1`、`FLAGPROF_STORE=/tmp/fp-train-store`），完整参数与 FlagScale 接入见 [FlagScale 使用 FlagPerf 最佳实践](docs/training/FlagScale使用FlagPerf最佳实践.md)。

---

### 场景 2：配置化工作流、两路性能 / Oracle 精度对照与停滞诊断

使用 YAML 配置化工作流可一站式完成环境检查、采集、双路对照、离线恢复与交互式 HTML 报告：

```bash
# 1. 生成最小配置模板，或直接参考 cases/ 下各验收样例的 task.yaml
flagprof init --out task.yaml

# 2. 校验配置与离线 dry-run（不触碰设备）
flagprof run task.yaml --check
flagprof run task.yaml --dry-run --json

# 3. 正式运行并生成离线可浏览报告（输出目录内含 report.html / summary.json）
flagprof run task.yaml --out /tmp/fp-job --progress plain

# 4. 对已有两份 Store 运行性能或 Oracle 逐层精度对照（不重跑设备）
flagprof compare /tmp/store-a/runs/<RUN_A> /tmp/store-b/runs/<RUN_B> --out /tmp/fp-compare
```

单卡运行时监控、执行停滞检出/解除与离线重放示例见 [单卡运行时诊断示例](docs/inference/runtime-diagnosis/README.md)。

---

### 场景 3：宿主机 DCMI 遥测 `watch` + 容器内负载（一键跨容器包装）

非特权容器内仅可见 DSMI 5 项基础指标；要采集宿主机 DCMI 完整 17 项指标 + 板卡功耗 + 跨容器进程显存，使用本仓提供的零依赖包装脚本 [`tools/run_with_host_watch.py`](tools/run_with_host_watch.py)，自动处理宿主机 `telemetry check`、`watch` 启停、容器内 UID/GID `SO_PEERCRED` 同步与 `FLAGPROF_MONITOR_ROOT` 注入：

```bash
# （仅当目标容器尚无共享读写挂载时，例如锁定推理镜像 ascend-infer-vllm/v2/env/v0）
# 生成 compose override，不修改锁定 docker-compose.yml：
mkdir -p /tmp/fp-shared
python3 dev/performance/tools/run_with_host_watch.py compose-override \
  --service runtime-infer \
  --shared-host-dir /tmp/fp-shared \
  --shared-container-dir /workspace/shared \
  --out /tmp/compose.watch.yml

# 在宿主机一键拉起 watch + 容器内执行负载（加 --ensure-flagprof 自动按锁补装容器内 flagprof；可先加 --dry-run 预览）
python3 dev/performance/tools/run_with_host_watch.py run \
  --container flagrt-infer-v2-env-v0-910c \
  --vendor ascend --devices <空闲宿主die> \
  --shared-host-dir /tmp/fp-shared \
  --visible-devices 0 --ensure-flagprof \
  -- python3 -m flagprof run /workspace/shared/task.yaml --out /workspace/shared/job
```

脚本在负载结束或 `Ctrl-C` 时自动向 `watch` 发送 `SIGTERM` 优雅落盘，并在终端打印宿主机节点遥测目录与日志路径。完整端到端参考样例见 [910C 标准 vLLM 服务轻量化观测报告](cases/vllm-serve-ascend910c/REPORT.md)（启动期按锁安装 `0.3.1` + 团队 `serve_standard.sh` + 宿主机 DCMI `watch`，9/9 通过）。

---

### 场景 4：在非特权团队容器 / 宿主机直接运行 Base、Toolkit 与 Operation

无需自写 `host.py` 胶水，也无需启动 `--privileged` 容器：

```bash
# 1. Base Benchmark：从宿主机直接 exec 进入已启动的非特权团队容器（自动校验设备映射、采集宿主机 npu-smi 监控并出报告）
python3 FlagPerf/base/run.py benchmark run \
  --execution container --container flagrt-train-v4-env-v0-910c \
  --case computation-FP16 --device-ids <宿主die>

#    双卡 FlagCX 通信（自动设置 FLAGCX_TORCH_BACKEND=flagos 与容器内连续可见卡号）
python3 FlagPerf/base/run.py benchmark run \
  --execution container --container flagrt-train-v4-env-v0-910c \
  --case interconnect-MPI_intraserver --device-ids <dieA>,<dieB>

#    或直接在容器内部本地执行（--device-ids 为容器内可见逻辑编号）
python3 FlagPerf/base/run.py benchmark run \
  --execution local --case computation-FP16 --device-ids 0

# 2. Ascend 厂商 Toolkit：遵循“宿主诊断留宿”，宿主机非 root 直跑（自动发现 >= 26.1.0 ToolBox）
python3 FlagPerf/base/run.py toolkit run \
  --execution host --case computation-FP16 --device-ids <宿主die> \
  --allow-disruptive-dmi

# 3. Operation 算子精度/性能：在非特权容器内直接 local 执行（未手动 source CANN 时自动加载）
python3 FlagPerf/operation/run.py run \
  --vendor ascend --execution local --device-ids 0 \
  --case abs --dtype FP32 --oplib both --workload smoke

#    失败/partial 后离线诊断或本地同输入复放（local 源任务自动沿用 --execution local）
python3 FlagPerf/operation/run.py diagnose --source-task <task-dir> [--replay]
```

> 以上所有命令均支持先追加 `--dry-run` 在零副作用下查看完整执行计划。详细参数见 [Base 使用指南](../../FlagPerf/base/README.md) 与 [Operation 使用指南](../../FlagPerf/operation/README.md)。

---

## 发行制品锁与容器安装入口

| 文件 | 用途 |
| --- | --- |
| [`package.lock.json`](package.lock.json) | `flagperf-inference 0.3.2` 制品锁（Release [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)，`published: true`，`delivery_mode: container-startup-install`，wheel/sdist SHA-256、零强依赖及伴随包说明） |
| [`BAKE-REQUEST.md`](BAKE-REQUEST.md) | 容器启动时安装说明及原镜像固化申请撤回记录（保留原文件名防断链；含 compose 启动安装示例、伴随依赖说明与历史配方存档） |
| [`tools/install_in_container.py`](tools/install_in_container.py) | 按 `package.lock.json` 校验 SHA-256 的一键容器/宿主机离线安装与 `compose-override` 生成工具（支持断网离线构建、幂等安装与可选 `--with-accelerate`，附单测 [`tools/test_install_in_container.py`](tools/test_install_in_container.py)） |
| [`tools/build_wheel.sh`](tools/build_wheel.sh) | 断网可复现纯 Python wheel / sdist 构建脚本（固定 `SOURCE_DATE_EPOCH`，三方逐字节 SHA-256 一致） |
| [`tools/smoke_wheel.py`](tools/smoke_wheel.py) | 现行锁定推理 `v2` 与训练 `v4` 镜像上的断网离线安装兼容性冒烟验收脚本（最新 `0.3.2` 实测记录见 [`evidence/wheel-smoke-0.3.2.json`](evidence/wheel-smoke-0.3.2.json)） |
| [`tools/run_with_host_watch.py`](tools/run_with_host_watch.py) | 宿主机 DCMI `watch` + 非特权容器一键跨容器包装脚本（附离线单测 [`tools/test_run_with_host_watch.py`](tools/test_run_with_host_watch.py)） |

---

## 12 月 910C 阶段交付矩阵（9/9 格全验收）

累计 **9/9 格全部达标**（F01–F06 推理全功能格 + B1/B2/O1 基础/工具链/算子全矩阵，B1 注明含 `FlagCX@62fe6153` 析构限制；**101/101 项真机检查通过**）。先看 [交付总矩阵](delivery/MATRIX.md)，复验入口见 [样例索引](cases/README.md)，离线大件移交见 [离线归档清单](delivery/ARCHIVE.md)。

| 批次 | 覆盖范围 | 锁定版本 / 环境 | 交付说明与详细实测报告 |
| --- | --- | --- | --- |
| 第一批（r1） | **F01** 单卡推理 Profiling（19/19） | `FlagPerf@2a4d0197`（v1 推理基线） | [第一批说明](delivery/ascend910c-profile-r1/README.md) · [F01 报告](cases/profile-ascend910c/REPORT.md) |
| 第二批（r2） | **F02** Oracle 逐层精度差分（19/19）、**F03** 运行时监控与停滞诊断（9/9） | Tag [`v0.3.0`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.0) / `7ea7b031` | [第二批说明](delivery/ascend910c-oracle-diag-r2/README.md) · [F02 报告](cases/oracle-ascend910c/REPORT.md) · [F03 报告](cases/runtime-diagnosis-ascend910c/REPORT.md) |
| 第三批（r3） | **F04** 双卡 TP2 通信分析（10/10）、**F05** 宿主机 DCMI 设备遥测（9/9）、**F06** 组件对照与算子重放（10/10） | `dev-1.0@039ed9a6` + 现行团队固化镜像 `infer/v2` 与 `train/v4` | [第三批说明](delivery/ascend910c-comm-telemetry-replay-r3/README.md) · [对比解读](delivery/ascend910c-comm-telemetry-replay-r3/COMPARISON.md) · [F04](cases/comm-tp2-ascend910c/REPORT.md) · [F05](cases/telemetry-ascend910c/REPORT.md) · [F06](cases/components-replay-ascend910c/REPORT.md) |
| 第四批（r4） | **B1** Base Benchmark（8/8，含 FlagCX 析构限制）、**B2** 宿主机非 root 厂商 Toolkit（9/9）、**O1** Operation 代表算子 + 52 算子 308 适用全矩阵（8/8） | `dev-1.0@840971be`（[PR #22](https://github.com/FlagRT/FlagPerf/pull/22) 零 shim）+ `train/v4` & 宿主机 ToolBox `26.1.0` | [第四批说明](delivery/ascend910c-base-toolkit-op-r4/README.md) · [跨模块对照](delivery/ascend910c-base-toolkit-op-r4/COMPARISON.md) · [B1](cases/base-benchmark-ascend910c/REPORT.md) · [B2](cases/toolkit-ascend910c/REPORT.md) · [O1](cases/operation-ascend910c/REPORT.md) |
| 服务观测补充（P2） | **vLLM 标准服务观测**（`serve_standard.sh` + 启动装 `0.3.1` + 宿主 DCMI，9/9） | Release [`v0.3.1`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.1)（`a35bc331`）+ `infer/v2` 按需装包零漂移 | [服务观测报告](cases/vllm-serve-ascend910c/REPORT.md) · [机器摘要](cases/vllm-serve-ascend910c/evidence/summary.json) · [环境准备](cases/vllm-serve-ascend910c/env/README.md) |

---

## 跨厂商适配与扩展文档导航

- **多芯片实测总索引**：[实测索引](evidence/README.md)（含昆仑芯 P800、平头哥 PPU、壁仞 BR166、寒武纪 MLU590 各模块实测边界与报告）
- **壁仞 BR166 与寒武纪 MLU590 全模块适配**（均已合入 `FlagRT/FlagPerf dev-1.0`，运行栈保持 candidate / `validated:false`）：[适配说明](docs/BR166与MLU590全模块适配说明.md) · [BR166 实测](evidence/BR166-全模块实测结果-20261216.md) · [MLU590 实测](evidence/MLU590-全模块实测结果-20261216.md)
- **训练观测与 FlagScale 接入**：[FlagPerf 训练适配完成报告](docs/training/FlagPerf训练适配完成报告.md) · [FlagScale 使用 FlagPerf 最佳实践](docs/training/FlagScale使用FlagPerf最佳实践.md)
- **推理运行时诊断示例**：[单卡运行时诊断 README](docs/inference/runtime-diagnosis/README.md)
- **历史研发演进与旧版验证边界**：[2026-09 → 2026-11 历史演进归档](docs/HISTORY.md)
