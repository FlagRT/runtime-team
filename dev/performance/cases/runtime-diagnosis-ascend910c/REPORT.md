# 昇腾 910C 单卡运行时监控与停滞诊断验收记录

**达标，9/9 项通过。** 在华为昇腾官方推理环境（`ascend-infer-vllm/v1/env/v2`）内通过容器安全的 DSMI 驱动接口（`libdrvdsmi_host.so`）采集 910C 物理 die 0 的真实设备遥测（166 条原始 counter 事件、零中断），同一节点监控会话串行观测正常推理与主动暂停 9 秒两项任务：正常组完成 95 次请求、19 次有效执行心跳、退出回执 0、业务告警 0 条；暂停组完成 50 次请求、19 次有效执行心跳、退出回执 0，在 3 秒无进展阈值下于暂停开始后 `4.398 s` 检出唯一一条 `hang.no_progress` 告警（`open`），并在目标恢复执行后 `2.632 s` 登记解除（`resolved`）。全部 4 条原始证据引用可读，离线 `watch replay` 与线上 2 条修订逐对象完全一致，含监控闭包的 `delivery publish/verify/restore` 与三份离线 HTML 报告均验证通过。

验证在 npu1-25 的 910C 物理 die 0 上执行。容器内仅映射单枚 die，目标进程固定逻辑设备 `ASCEND_RT_VISIBLE_DEVICES=0`（ACL 反查物理 die 0），节点监控与校验按物理 die 0 关联。负载为无模型权重依赖的确定性 NPU 矩阵投影脚本（[workload.py](scripts/workload.py)），总运行墙钟 `70.235 s`。

[机器摘要](evidence/summary.json) · [版本锁](../../delivery/ascend910c-oracle-diag-r2/versions.json) · [环境准备](env/README.md) · [已知限制](../../delivery/ascend910c-oracle-diag-r2/LIMITATIONS.md)

<a id="criteria"></a>

## 复验条件和判据

外部依赖包括指定 910C 节点、Docker Compose v2、Git、tar、npu-smi、Python 3.9+ 与 PyYAML、华为昇腾官方推理镜像、基线仓、FlagPerf 仓和 1 枚空闲 die（无需模型权重，宿主脚本创建临时空目录供只读挂载）。按[环境说明](env/README.md)准备后执行。

```bash
bash dev/performance/cases/runtime-diagnosis-ascend910c/run.sh
```

脚本输出 `overall: PASS` 并返回 0 才通过；用例失败输出 `overall: FAIL`（退出码 1），环境或入口受阻输出 `overall: ERROR`（退出码 2）。默认复验只将摘要写入节点 `/tmp`（加 `--update-evidence` 才回写仓内 `evidence/`）。下表为本批归档结果。

| 项 | 判据 | 结果 |
|---|---|---|
| T01 | 固定源码可导出、团队脚本及基线校验值与镜像 ID 匹配 | 通过 |
| T02 | `up.sh --strict` 前后核对、挂载激活和容器镜像一致 | 通过 |
| T03 | 包 0.3.0、可见设备数 1、ACL 物理映射正确、未加载 Torch-FL | 通过 |
| T04 | `telemetry check` 确认真实设备遥测源（非 `host-procfs`）；`watch start` 启动至 `running` 且 `watch status` 通过 | 通过 |
| T05 | `task.yaml --check`、正常组与暂停组工作流执行、双份 `subprocess.wait` 退出回执（0）到达及 `watch` 优雅停止（`stopped`） | 通过 |
| T06 | 正常组零业务告警、暂停组唯一 `hang.no_progress` 经历 `open -> resolved`、时间戳单调且请求数一致、4 条证据全可读、设备遥测有效点非空 | 通过 |
| T07 | `flagprof watch replay` 产出的全部 `(id, revision)` 与线上节点报告逐对象完全一致 | 通过 |
| T08 | 暂停组 Store 含 `monitor-ref.json` 的完整监控闭包 `delivery publish/verify/restore` 恢复重跑报告一致；节点/双任务及重绘 HTML 离线自洽 | 通过 |
| T09 | 容器移除，die 0 无残留进程，计算空闲且 HBM 回落 | 通过 |

环境为 `ascend-infer-vllm/v1/env/v2`（镜像 ID `2e56022ae5b3`），Python 3.11.15、torch 2.10.0+cpu、torch_npu 2.10.0。本批交付代码已更新锁定为 `FlagPerf dev-1.0@7ea7b031`（Tag `v0.3.0`，相对 `2a4d0197` 仅合入 PR #20 修复 `compare --check` 顶层 `profile` 读取，本样例监控与诊断路径零变更），下表沿用 2026-12-15 在父提交 `2a4d0197` 上的 910C 全量实测证据。

## 实测指标与诊断时间线

### 1. 任务执行与停滞诊断

| 实测项 | 正常组（normal） | 暂停组（pause） |
|---|---|---|
| 任务 Store ID | `20261215T140612Z-npu1-25-1faf8c9c` | `20261215T140643Z-npu1-25-81e8935d` |
| 设备映射核验 | `npu:0` ↔ 物理 die 0（available） | `npu:0` ↔ 物理 die 0（available） |
| 完成请求数 | 95 | 50（暂停前后保持不变，恢复后继续增长） |
| 有效执行心跳观测 | 19 | 19 |
| 退出回执（`subprocess.wait`） | 0 | 0 |
| 业务告警数 / 规则 | 0 | 1 条告警、2 次修订（`hang.no_progress`：`open` → `resolved`） |
| 告警 ID | — | `142ee64edf97f3dc00b131cef28c23f3` |
| 实测暂停时长 | — | `9.000 s` |
| 暂停开始 → 首次检出（`open`） | — | `4.398 s`（无进展阈值 `3 s`，含采样与消费间隔） |
| 恢复执行 → 登记解除（`resolved`） | — | `2.632 s`（含 `clear_observations = 2` 连续正常观测） |
| 可解析原始证据数 / 缺失数 | 0 / 0 | 4 / 0 |
| 离线重放一致修订数 | — | 2/2（逐对象完全一致） |

### 2. 节点监控与 910C 设备遥测

节点会话 ID `2691ec89ea9044a680ef1884815f0aa2`，启动时间 `2026-12-15T22:05:39+08:00`，有效采样间隔 `1000 ms`，累计 `166` 条原始 counter 事件，采样中断 `0` 次（`gaps = []`）。华为昇腾官方推理镜像内未预装 `npu-smi` 命令（`initial_source_failure: [Errno 2] No such file or directory: 'npu-smi'`），采集器按容器内策略自动切换为 **`dsmi`**（通过只读挂载的宿主驱动库 `libdrvdsmi_host.so` 直接枚举容器可见设备）。

| 实体 `chip:0` 指标 | 有效点数 | 缺失点数 | 实测范围 | 单位 |
|---|---:|---:|---|---|
| `memory.total` | 69 | 0 | 68,719,476,736（64 GiB） | B |
| `memory.used` | 69 | 0 | 3,302,264,832 – 3,371,446,272（3,149 – 3,215 MiB） | B |
| `ascend.aicore.activity` | 69 | 0 | 0 – 0（轻量小矩阵投影低于秒级窗口分辨率） | % |
| `temperature.chip` | 35 | 0 | 32 – 33 | C |
| `ascend.health` | 35 | 0 | 0（OK） | code |

DSMI 设备级接口不建立整卡功率域与跨进程显存枚举，因此 `capability_missing` 如实记录 `power.draw` 与 `process.device_memory` 不可用，不以零值或估算值替代。本批矩阵按约定仅更新 F03，设备遥测作为本样例支撑证据留存，矩阵 F05 留待后续专项评估。

### 3. 归档恢复与资源回收

- **可搬运监控闭包归档**：对暂停组 Store 执行 `flagprof delivery publish`，打包 33 个文件（247,432 B），含目标 Store、`monitor-ref.json`、监控会话元数据、对应时间段 journal、checkpoint 与 Finding。独立恢复至新目录后重生成任务报告，2 条 Finding 修订与 4 条原始证据均完整复现（0 缺失）。
- **清理核验**：容器移除，物理 die 0 退出后进程数 0、AI Core 0%、HBM 由启动前 `3150 MiB` 回落至 `3150 MiB`。

## 如何核验

1. 获取并校验第二批离线交付包 `ascend910c-oracle-diag-r2.tar.gz`（117,167,168 B / 111.74 MiB，SHA-256 `461a6853958558826fad287692f5b610980d9ec0ebdb2d73d0acdffefeeef4fe`，获取方式见[离线归档清单](../../delivery/ARCHIVE.md)），解压后打开 `reports/diag-node/index.html`、`reports/diag-normal/report.html`、`reports/diag-pause/report.html`，核对节点资源曲线、任务执行覆盖率、`hang.no_progress` 的打开/解除时间线与展开后的原始证据记录。
2. 对照 `artifacts/diag/verified.json` 与 `artifacts/diag/replay/findings.jsonl`，核对线上与重放的 `(id, revision)` 及时间差指标。
3. 使用 `artifacts/diag/archive-pause`（33 文件，247,432 B）在无 NPU 机器执行 `flagprof delivery verify`、`delivery restore` 与 `flagprof report <restored_run>` 独立复现暂停组诊断报告。节点完整原始日志位于 `npu1-25:/tmp/runtime-diagnosis-ascend910c-20261215-220539-z1l_qqui`，仓内仅存轻量摘要。
