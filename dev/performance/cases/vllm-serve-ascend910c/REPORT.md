# 昇腾 910C 标准 vLLM 服务轻量化观测（按需装包 + 宿主机 DCMI）验收记录

**达标，9/9 项通过。** 在不改动团队锁定推理镜像（[`ascend-infer-vllm/v2/env/v0`](../../../images/ascend-infer-vllm/v2/env/v0/docker-compose.yml)，镜像 ID `69db39d9e82f`）的前提下，于容器启动后经 [`install_in_container.py`](../../tools/install_in_container.py) 按 [`package.lock.json`](../../package.lock.json) 校验 SHA-256 离线安装 `flagperf-inference 0.3.1`（`pip` 差集严格仅新增 `flagperf-inference==0.3.1`，既有 219 个父镜像包零漂移），并在容器内直接复用团队标准服务脚本 [`serve_standard.sh`](../../../device-context/prototype/scripts/serve_standard.sh) 启动 `Qwen3-Embedding-0.6B`（`DC_BACKEND=ascend`、`SERVE_FORM=embed`、`GPU_MEM_UTIL=0.4`、`EAGER=1`）。宿主机侧通过 `flagprof watch start`（DCMI 驱动 `26.1.1`，17 项核心指标 + `card:3` 板级功耗）全程采样，容器内客户端在 `flagprof record --preset monitor --monitor-topology agent` 下执行固定文本 HTTP embedding 负载（`batch_size=4`，`warmup 4` + `c=1` 40 次 + `c=4` 120 次）。并发从 1 提升至 4 时，服务吞吐由 `13.17 req/s`（`52.68 text/s`）提升至 `43.74 req/s`（`174.95 text/s`，**3.32×**），P50 时延由 `75.00 ms` 升至 `90.78 ms`，跨阶段输出向量维度 `1024`、L2 范数 `1.0` 且最小余弦相似度 `0.999909`。宿主机 DCMI 完整捕获 `289` 条原始 counter 事件（零中断）、HBM 由 `2,888.0 MiB` 升至 `28,210.0 MiB`（匹配 64 GiB × 0.4）、算力主频 `800 -> 1,800 MHz`、板级功耗 `158.3 -> 201.9 W`；任务报告 `resource`/`perf.layer`/`perf.timeline` 三面板全 `ok`，`delivery publish/verify` 归档（32 文件、360,915 B）与节点/任务离线 HTML 均核验通过，结束拆机后 die 7 HBM 回落至 `2,889 MiB`。

验证于 `2026-12-29T10:40:58+08:00` 在 `npu1-11` 物理 die 7（NPU 3，PCI `0000:93:00.0`）单 die 门禁下完成。

[机器摘要](evidence/summary.json) · [制品锁](../../package.lock.json) · [环境准备](env/README.md) · [容器启动安装说明](../../BAKE-REQUEST.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括 910C 节点（普通用户具备 `/usr/local/dcmi/libdcmi.so` 只读权限、`/dev/davinci*`、`npu-smi`、Docker Engine、Git、tar、Python 3.9+）、团队锁定推理镜像 `ascend-infer-vllm/v2/env/v0`、本仓与 `FlagPerf` 仓、本地只读 `Qwen3-Embedding-0.6B` 模型权重和 1 枚空闲 die。按[环境准备](env/README.md)检查后执行：

```bash
# 离线预览锁定配置与执行计划（不访问 Docker/NPU）
bash dev/performance/cases/vllm-serve-ascend910c/run.sh --dry-run

# 完整实机复验（默认仅写 /tmp；加 --update-evidence 回写仓内 evidence/summary.json）
bash dev/performance/cases/vllm-serve-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境受阻输出 `overall: ERROR`（退出码 2）。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定 `FlagPerf@a35bc331` 源码可导出、按锁离线校验/构建 `flagperf_inference-0.3.1-py3-none-any.whl`（SHA-256 `97612597…`）、冻结 `ascend-infer-vllm/v2` 文件与镜像 ID、本地权重均匹配 | 通过 |
| T02 | `baseline.py check` 启动前后核对通过，容器达到 `running healthy` 且运行镜像一致 | 通过 |
| T03 | 核验父镜像未预装 `flagperf-inference`；经 `install_in_container.py` 离线安装 `0.3.1` 后 `pip` 差集仅新增 `flagperf-inference==0.3.1`（219 个父包零漂移），导入 `flagprof`/`ObservationSession` 不触发 `torch` 加载 | 通过 |
| T04 | 宿主机 `flagprof telemetry check` 探得 `dcmi` 17 项指标与 `card:3` 功率域；宿主机 `watch start` 达到 `running` | 通过 |
| T05 | 容器内执行团队标准 `serve_standard.sh`（`DC_BACKEND=ascend`、`SERVE_FORM=embed`、`GPU_MEM_UTIL=0.4`、`EAGER=1`），通过 `/v1/models` 就绪检查与内置 `/v1/embeddings` 维度 `1024` 冒烟 | 通过 |
| T06 | 在 `flagprof record --preset monitor --monitor-topology agent` 下执行 `bench_vllm_embed.py`（`warmup 4`、`c=1` 40 次、`c=4` 120 次），输出维度/范数/确定性全过；停止 vLLM 后宿主机 `watch` 优雅收尾（`stopped`、`gaps=[]`） | 通过 |
| T07 | 节点报告 8 项核心 `chip:7` 指标与 `card:3` `power.draw` 全部有效、HBM 增量 ≥ 2 GiB、健康码/错误数为 0；任务报告 `resource`/`perf.layer`/`perf.timeline` 全 `ok`，`warmup`/`measure`/`measure_c4` 三阶段对齐且 `npu:0 ↔ chip:7` 映射 `available` | 通过 |
| T08 | `flagprof delivery publish` + `delivery verify` 归档核验通过，节点与任务离线 HTML 自洽且关键区块非空 | 通过 |
| T09 | 容器移除，die 7 无残留进程，AI Core 归零且 HBM 回落至启动前基线（`2,888 -> 2,889 MiB`） | 通过 |

## 实测数据汇总

### 1. 零漂移按需安装核验（`ascend-infer-vllm/v2/env/v0`）

| 核验项 | 实测结果 |
|---|---|
| 锁定基座镜像 | `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`（`69db39d9e82f`） |
| 交付模式与制品锁 | `container-startup-install` · `flagperf-inference==0.3.1`（`FlagPerf@a35bc331`，wheel SHA-256 `97612597…`） |
| 安装前后 `pip` 差集 | 父镜像 `219` 包 → `added: {"flagperf-inference": "0.3.1"}`，`removed: {}`，`changed: {}` |
| 既有组件与冷导入检查 | `flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0` 完整保留；`torch_imported = false` |

### 2. vLLM 标准服务 HTTP Embedding 性能与正确性（`Qwen3-Embedding-0.6B`，`batch_size=4`）

服务命令复用仓内 [`serve_standard.sh`](../../../device-context/prototype/scripts/serve_standard.sh)（SHA-256 `1fc383c9…`），配置 `SERVE_FORM=embed`、`TP=1`、`EAGER=1`、`GPU_MEM_UTIL=0.4`。

| 阶段 | 并发 | 请求数（总文本数） | 墙钟时长 (s) | 吞吐 (req/s) | 吞吐 (text/s) | P50 / P95 / P99 (ms) | 维度 / L2 范数 | 阶段内最小余弦 |
|---|---:|---:|---:|---:|---:|---|---|---:|
| `warmup` | 1 | 4（16） | 0.306 | 13.077 | 52.309 | 72.83 / 81.33 / 82.50 | 1024 / 1.0 | 1.000000 |
| `measure` | 1 | 40（160） | 3.037 | 13.171 | 52.684 | 75.00 / 78.37 / 80.52 | 1024 / 1.0 | 1.000000 |
| `measure_c4` | 4 | 120（480） | 2.744 | 43.737 | 174.947 | 90.78 / 96.47 / 98.04 | 1024 / 1.0 | 0.999914 |

- 跨阶段（`c=1` 与 `c=4`）同文本输出最小余弦相似度为 `0.999909`（≥ `0.9999` 阈值），确认并发合批下输出数值稳定。
- 并发从 1 增至 4 时，单请求 P50 时延仅增加 `21.0%`（`75.00 -> 90.78 ms`），服务总吞吐放大至 **3.32×**（`52.68 -> 174.95 text/s`）。

### 3. 宿主机 DCMI 设备遥测与跨容器阶段关联（Run `20261229T024240Z-npu1-11-b4bd9de5`）

| 维度 | 实测值 | 说明 |
|---|---|---|
| 宿主机 DCMI 覆盖 | 17 项指标，`289` 条原始 counter 事件，`gaps = []` | `chip:7`（PCI `0000:93:00.0`）+ `card:3` 板级功率域 |
| 设备显存（`memory.used`） | `2,888.0 -> 28,210.0 MiB`（停服拆机后回落至 `2,889 MiB`） | 与 `GPU_MEM_UTIL=0.4`（64 GiB × 0.4 ≈ 25.6 GiB 增量）吻合 |
| 频率、活跃度与温度 | `clock.compute` `800 -> 1,800 MHz`；`aicore` 峰值 `10%`；芯片 `32 °C` | `ascend.health = 0`、`ascend.error.count = 0` |
| 板级功耗（`card:3`） | `158.3 -> 201.9 W`（+43.6 W） | 双 die 整卡功率域，报告中标记 `includes_other_chips = true` |
| 阶段梯形能耗估算（`coverage = 1.0`） | `warmup` `50.24 J` · `measure` `538.78 J` · `measure_c4` `493.66 J` · `run` `2,056.48 J` | 并发 `c=4` 处理 480 条文本的板级能耗（`1.03 J/text`）低于 `c=1` 处理 160 条（`3.37 J/text`） |
| 报告与归档校验 | `resource`（92 行）/`perf.layer`（3 阶段）/`perf.timeline` 全 `ok`；`delivery verify` `32` 文件、`360,915 B` | 节点 HTML（`monitor.series: 23`）与任务 HTML（`resource.series: 233` 等 8 区块）离线自洽 |

## 原始日志定位

- 本次实机运行完整目录（含节点/任务离线 HTML 与可移植归档包）保留于运行节点：`npu1-11:/tmp/vllm-serve-ascend910c-20261229-104058-ftvu7gqq`。仓内仅提交轻量机器摘要 [`evidence/summary.json`](evidence/summary.json)。
