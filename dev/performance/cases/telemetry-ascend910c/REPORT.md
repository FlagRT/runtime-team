# 昇腾 910C 设备资源遥测（宿主机 DCMI + 容器跨进程关联）验收记录

**达标，9/9 项通过。** 在宿主机运行 `flagprof watch start` 通过 DCMI 驱动接口（`libdcmi.so`，驱动 `26.1.1`）对 910C 物理 die 0 采集完整设备遥测，同时在团队锁定推理镜像（`ascend-infer-vllm/v2/env/v0`）容器内运行真实 `Qwen3-Embedding-0.6B` 推理负载（batch 4、warmup 3、measure 40 次前向），经共享目录与 PID namespace 映射完成跨容器任务-设备关联与能耗归因。宿主机 DCMI 探得 17 项核心指标与 `card:0` 板级功率域（容器内 DSMI 对照探得 5 项，如实标注 `power.draw` 与 `process.device_memory` 不可用）；节点会话累计 `107` 条原始 counter 事件、零采样中断（`gaps = []`）、有效周期 `1000 ms`（最小校准周期 `100 ms`，三轮采样耗时 `2.68 / 1.49 / 1.55 ms`），共产出 `23` 条有效遥测序列，完整捕获 HBM 占用（`3,152 -> 4,476 MiB`）、算力主频升频（`800 -> 1,800 MHz`）、AI Core/AIV/Cube/HBM 活跃度、板级功耗（`152.3 -> 176.3 W`）及跨容器进程设备显存（`116 -> 1,384 MiB`）。任务报告 `resource` 面板 `ok`（1,081 行，覆盖 `measure` 阶段 `311.34 J` 梯形积分能耗估算），含监控闭包的 `delivery publish/verify/restore`（31 文件、552,432 B）与三份离线 HTML 报告全部核验通过。

验证在 `npu1-25` 的 910C 物理 die 0 上执行。容器仅映射单枚 die（`INFER_DIE=0`、`ASCEND_RT_VISIBLE_DEVICES=0`，ACL 反查物理 die 0），容器进程以宿主机同 UID/GID 运行，使宿主机 `agent.sock` 的 `SO_PEERCRED` 校验与 `/proc/<pid>/ns/pid` + `NSpid` 跨命名空间进程反查可真实贯通。

[机器摘要](evidence/summary.json) · [版本锁](../../delivery/ascend910c-comm-telemetry-replay-r3/versions.json) · [环境准备](env/README.md) · [已知限制](../../delivery/ascend910c-comm-telemetry-replay-r3/LIMITATIONS.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 节点（宿主机具备只读 `/usr/local/dcmi/libdcmi.so` 权限）、Docker Compose v2、Git、tar、npu-smi、Python 3.9+（含 PyYAML，本批实测宿主机为 3.12.16）、团队锁定推理镜像 `ascend-infer-vllm/v2/env/v0`、基线仓、FlagPerf 仓、本地只读 `Qwen3-Embedding-0.6B` 模型权重和 1 枚空闲 die。按[环境说明](env/README.md)准备后执行。

```bash
bash dev/performance/cases/telemetry-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。默认复验只将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批归档结果。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定源码可导出、团队基线文件校验值、本地模型权重与镜像 ID 匹配 | 通过 |
| T02 | `baseline.py check` 启动前后核对通过、容器达到 `running healthy` 且运行镜像一致 | 通过 |
| T03 | 推理包 `0.3.0` 与预装组件版本核验、可见设备数 1、ACL 物理映射 `chip:0` 正确、未加载 Torch-FL | 通过 |
| T04 | 宿主机 `telemetry check` 确认 `dcmi` 17 项指标与 `card:0` 功率域；容器内 `telemetry check` 确认 `dsmi` 5 项并如实标出 `power.draw`/`process.device_memory` 不可用 | 通过 |
| T05 | 宿主机 `watch start` 启动至 `running` 且生成采样校准记录；容器内 `task.yaml --check` / `--dry-run` / `run` 完成 40 次前向且模型哈希与有限输出一致；`watch` 优雅停止（`stopped`，`gaps=[]`） | 通过 |
| T06 | 节点报告 18 项 `chip:0`、`card:0` `power.draw`、`host.memory.available` 与跨容器 `process.cpu`/`process.rss`/`process.device_memory` 全部非空，HBM 增量 ≥ 512 MiB、主频升频、健康码与错误数均为 0 | 通过 |
| T07 | 任务报告 `resource`、`perf.layer`、`perf.timeline` 面板均为 `ok`，逻辑设备 `npu:0` ↔ 物理 die 0 映射 `available`，资源关联行非空 | 通过 |
| T08 | 含监控闭包的 `delivery publish/verify/restore` 恢复复算与原任务报告 `resource` 行数一致；节点/任务/重绘 HTML 离线自洽 | 通过 |
| T09 | 容器移除，die 0 无残留进程，计算空闲且 HBM 回落至启动前基线 | 通过 |

环境为 `ascend-infer-vllm/v2/env/v0`（镜像 ID `69db39d9e82f`，预装 `flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`），Python 3.11.15、torch 2.10.0+cpu、torch_npu 2.10.0、transformers 5.5.3；产品代码锁定为 `FlagPerf dev-1.0@039ed9a6`（推理包 `0.3.0`）。

## 实测遥测指标与对照

### 1. 宿主机 DCMI 与容器内 DSMI 能力对照

| 维度 | 宿主机 DCMI（`libdcmi.so`，主路径） | 容器内 DSMI（`libdrvdsmi_host.so`，降级对照） |
|---|---|---|
| `telemetry check` 采集源 | `dcmi`（驱动 `26.1.1`） | `dsmi` |
| 探得设备指标数 | 17 项（含板级 `card:0` 功率域） | 5 项（仅单 die 级） |
| 覆盖实体 | `chip:0`（PCI `0000:9d:00.0`）、`card:0` | `chip:0` |
| 支持指标范围 | HBM、AI Core/AIV/AIC/Cube/HBM/AICPU/NPU 活跃度、算力与显存频率及上限、芯片/显存温度、健康码、时钟原因掩码、板级 `power.draw`（另在 watch 中采 `ascend.error.count`、`process.count`、`host.memory.available` 及跨容器 `process.device_memory`） | `memory.used`、`memory.total`、`temperature.chip`、`ascend.health`、`ascend.aicore.activity` |
| 明确标为不可用的能力 | `power.limit`、`ascend.acg`、`restriction.cumulative`、`restriction.instant.named`（原始掩码保留） | `power.draw`（未建立整卡功率域）、`process.device_memory`（DSMI 未枚举进程） |

### 2. 宿主机 DCMI 全量遥测实测序列（会话 `164e25cbc0894f8e9af331d403a2d1cb`）

采样启动时间 `2026-12-20T12:11:16+08:00`，有效周期 `1000 ms`，硬件采样校准最小间隔 `100 ms`（三轮实测 `2.68 / 1.49 / 1.55 ms`），累计 `107` 条原始 counter 事件，零中断（`gaps = []`）。

| 实体 | 指标 | 有效点数 | 缺失点数 | 实测范围 | 单位 | 说明 |
|---|---|---:|---:|---|---|---|
| `chip:0` | `memory.total` | 32 | 0 | 68,719,476,736（64 GiB） | B | die 0 总 HBM |
| `chip:0` | `memory.used` | 32 | 0 | 3,305,111,552 – 4,693,426,176（3,152 – 4,476 MiB） | B | 真实模型加载增量 +1,324 MiB |
| `chip:0` | `clock.compute` / `.max` | 32 | 0 | 800 – 1,800 MHz（上限 1,800 MHz） | Hz | 负载触发完整升频 |
| `chip:0` | `clock.memory` | 32 | 0 | 1,600 MHz | Hz | HBM 频率恒定 |
| `chip:0` | `ascend.aicore.activity` / `ascend.npu.activity` | 32 | 0 | 0 – 21 | % | 推理阶段活跃跃升 |
| `chip:0` | `ascend.aiv.activity` | 32 | 0 | 0 – 16 | % | Vector 核活跃度 |
| `chip:0` | `ascend.cube.activity` / `ascend.aic.activity` | 32 | 0 | 0 – 3 | % | Cube / AIC 核活跃度 |
| `chip:0` | `ascend.hbm.activity` / `ascend.aicpu.activity` | 32 | 0 | 0 – 1 / 0 – 0 | % | HBM 带宽与 AICPU 活跃度 |
| `chip:0` | `temperature.chip` / `temperature.memory` | 17 / 32 | 0 | 31 – 32 / 29 – 29 | C | 芯片与 HBM 温度正常 |
| `chip:0` | `ascend.health` / `ascend.error.count` | 17 / 17 | 0 | 0 / 0 | code / count | 设备健康、零错误 |
| `chip:0` | `process.count` / `ascend.clock.reasons` | 17 / 32 | 0 | 0 – 1 / 0 – 1 | count / bitmask | 进程注册与时钟掩码 |
| `card:0` | `power.draw` | 32 | 0 | 152.3 – 176.3 | W | 双 die 整卡功率域（+24.0 W） |
| `host:*` | `host.memory.available` | 17 | 0 | 2,077,173,747,712 – 2,078,887,268,352 | B | 宿主可用内存（~1,935 GiB） |
| `proc:4026567250:245:509707782` | `process.cpu` / `process.rss` | 5 / 6 | 1 / 0 | 89.05 – 224.13% / 524 – 2,008 MiB | % / B | 跨容器宿主侧进程 CPU 与 RSS |
| `proc:.../chip:0` | `process.device_memory` | 3 | 0 | 121,835,520 – 1,451,495,424（116 – 1,384 MiB） | B | 跨容器进程在 die 0 上的 HBM 占用 |

### 3. 跨容器任务关联、能耗估算与归档恢复

- **任务 Store 关联**：容器内任务 Store `20261220T041158Z-npu1-25-f576f7fc` 自动携带 `monitor-ref.json` 指向宿主机 `watch` 会话，逻辑设备 `npu:0` ↔ 物理 `chip:0` 映射 `available`。报告面板 `resource`（1,081 行）、`perf.layer` 与 `perf.timeline` 均为 `ok`。
- **板级功率域与能耗语义**：基于 `card:0` `power.draw` 梯形积分（`coverage = 1.0`、`preexisting_usage = false`），统计 `run` 阶段 `2,538.67 J`、`load` 阶段 `734.12 J`、`warmup`（3 次前向）`73.46 J`、`measure`（40 次前向）`311.34 J`（单次前向约 `7.3 – 8.0 J`）。因 910C 整卡 `card:0` 覆盖双 die（`includes_other_chips = true`），`joules_per_token` 按设计保持 `null` 并注明 `power_domain_includes_other_chips`，不作虚假分摊。
- **监控闭包归档与清理**：`delivery publish` 打包 31 个文件（552,432 B），`delivery verify` 通过；恢复至新目录后重生成任务报告，`resource` 面板与原始 1,081 行完全一致；`report render` 重绘 HTML 各区块记录数逐项一致（`resource.series: 297`、`resource: 1081`、`resource.stages: 115`、`resource.energy: 47`、`resource.memory: 92`、`resource.frequency: 3`）。容器彻底移除，die 0 进程数归零、AI Core 0%、HBM 由 `3154 MiB` 回落至 `3151 MiB`。

## 如何核验

1. 获取并校验第三批离线交付包 `ascend910c-comm-telemetry-replay-r3.tar.gz`（大小、SHA-256 与获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后打开 `reports/telemetry-node/index.html` 与 `reports/telemetry-task/report.html`，核对 23 条遥测序列、板级功耗曲线、跨容器进程显存与任务阶段能耗统计。
2. 对照 `artifacts/telemetry/host-telemetry-check.json`、`artifacts/telemetry/container-telemetry-check.json` 与 `artifacts/telemetry/metrics.json`，核验宿主机 DCMI（17 项）与容器内 DSMI（5 项）的能力边界。
3. 使用 `artifacts/telemetry/archive-telemetry`（31 文件，552,432 B）在无 NPU 机器执行 `flagprof delivery verify`、`delivery restore` 与 `flagprof report <restored_run>` 独立复现任务资源遥测报告。节点完整原始日志位于 `npu1-25:/tmp/telemetry-ascend910c-20261220-121116-cswhw8v3`，仓内仅存轻量摘要。
