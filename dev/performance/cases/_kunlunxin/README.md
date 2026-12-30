# P800 真机验收的共同前提

P800-A 与 P800-C 共用冻结的版本、镜像和输入。按[阶段版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)中各格的 `raw` 字段定位实际主机和运行目录。同一组对照必须在同机同卡完成。

从[矩阵](../../delivery/MATRIX.md)选择一格，在协调仓根目录执行该格的 `run.sh`。主机需要 Linux x86_64、Python 3.11+、PyYAML 6、Git、Docker Compose v2、`xpu-smi`、`fuser` 和可用的数据盘。复验者需先取得设备使用窗口。脚本只使用空闲卡，不干预同机任务。B1 会分配显存至有界 OOM，限获得独占容量测试授权后执行。

### 先检查四项输入

| 输入 | 获取及核验 |
|---|---|
| 产品 | 从 [FlagRT/FlagPerf](https://github.com/FlagRT/FlagPerf/tree/40c52e9be5676d42d5cb1bb57bba4b48a88bed0b) 取得完整干净 Git 副本，默认放在协调仓的 `FlagPerf/`，或设置 `FLAGPERF_ROOT`。现行版本固定在 `dev-1.0@40c52e9be5676d42d5cb1bb57bba4b48a88bed0b`（Tag [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)，[PR #26](https://github.com/FlagRT/FlagPerf/pull/26)）；F01/F02/B1/O1 真机证据锚定其直接祖先 `2bd521ff`（与 `v0.3.2` 零功能代码差异），F03–F06 与 B2 沿用 `18fa059e` 实测证据，详见[阶段版本清单](../../delivery/kunlunxin-p800-stage-20261230/versions.json)。 |
| 环境 | [团队锁](../../../stack.lock.kunlunxin.v2.yaml)的推理 [v2/env/v0](../../../images/kunlun-infer-vllm/v2/env/v0/) 和算子 [v3/env/v0](../../../images/kunlun-operator-runtime/v3/env/v0/)。按各自 ARCHIVE.md 还原镜像。算子环境还需在协调仓下的 `FlagGems/` 准备 [4a00b845](https://github.com/FlagRT/FlagGems/commit/4a00b8451e41ab9b35cff317972d39683121a4dc) 干净副本。默认使用镜像内版本，GEMM 兼容模式按该环境说明显式启用。 |
| 安装包 | 在 `FLAGPERF_WHEEL_DIR` 放置[制品锁](../../package.lock.json)的正式 `v0.3.2` wheel（`flagperf_inference-0.3.2-py3-none-any.whl`，SHA-256 `2da39d99…`，与 `v0.3.2` `inference/` 目录 Git 树 `56d37e59…` 一致）。F04 如需补装 accelerate，再放置 PyPI 的 1.10.1 纯 Python wheel。两者在离线包的 `source/` 内均可取得，按[清单](versions.json)验证哈希。只在临时容器装包，禁止覆盖固化组件。 |
| 数据 | 预置团队 Qwen3-Embedding-0.6B。将 `FLAGRT_MODELS_DIR` 指到其父目录，模型只读挂载；没有模型负载的样例也要提供一个存在的目录。正式样本按权重 SHA-256 比对。用 `FLAGPERF_RUN_ROOT` 指定已有的数据盘输出目录，避免大 trace 占用系统盘。 |

### 以单卡复验为例

```bash
export FLAGRT_MODELS_DIR=/data/models
export FLAGPERF_RUN_ROOT=/data/flagperf-runs
export FLAGPERF_WHEEL_DIR=/data/delivery/source
bash dev/performance/cases/profile-kunlunxin/run.sh
```

先看终端打印的 `work` 路径，再按下表核对结果。未指定输出目录时沿用系统临时目录。每次使用全新目录，只有显式传入 `--update-evidence` 或设置 `FLAGPERF_UPDATE_EVIDENCE=1` 才更新验收摘要。

| 阶段 | 可核验结果 | 异常处理 |
|---|---|---|
| 选卡 | 宿主监控索引 → PCI 地址和 UUID → 设备节点 minor → 框架逻辑卡。见 `before-*.txt`、`identity.json` 与设备回执。可用 `--cards 2` 或 `--cards 2,3` 限定已预约卡。 | 利用率、显存、进程、ECC 或 UUID 异常时停止。双卡默认取同 NUMA 连续卡。推理和微基准也可用 `--cards 4,6` 显式指定已核实空闲的同 NUMA 卡对。Toolkit 还可显式指定同机跨 NUMA 的空闲卡对，先通过原生 P2P 短测。换卡要重做完整对照组。 |
| 环境 | 从已校验的原始 Compose 派生独立项目名、验收目录和设备选择，保持镜像与固化依赖，执行 `up.sh --strict`。见 `strict.log` 和本次目录内的 `strict-*/`。 | 保持 `XPU_EVENT_KL3_ENABLE` 未设置。只有算子基座推理设置 `VLLM_FL_PREFER=vendor`。设备类型使用 XPyTorch 提供的 `cuda`。 |
| 采集与分析 | `summary.json` → `groups` → 各组的 `checks`、`metrics`、`artifacts`。各条检查对应本格验证器中的实测条件。 | `PASS/0` 表示本格检查通过，`FAIL/1` 表示已观察到未通过的检查，`ERROR/2` 表示未能完成检查。报告逐项说明支持边界。 |
| 清理 | 原生执行器或独立项目按本次身份清理容器，释放租约，用 `after-*.txt` 复核设备身份、进程和显存。 | 保留原始失败及中断记录。无法确认清理时先处理本次残留，再复验。 |

F01、F02 同机同卡串行执行原生与组件组，单独复核可传入 `native` 或 `components`。F03 与 F05 需要宿主的昆仑芯兼容遥测库，非标准位置用 `FLAGPROF_TELEMETRY_LIBRARY` 指定。F05 的跨容器凭据使用同一 UID。B1/B2 在通过团队基线核对后，用同一完整镜像 ID 和原生入口的受限容器执行，按实际授卡集合重新核对 PCI 和 UUID。

F04 阶段验收在[双卡入口](../comm-tp2-kunlunxin/env/README.md)显式指定 `BKCL_INFERENCE=1`。两后端各核验 168 次模型通信的双端计时。此设置仅用于 F04。
