# 验收样例 · e2e-vllm-kv-offload-ascend —— 真实 vLLM 服务 + FlagMemory npu KV 卸载 connector 端到端（昇腾 910C）

> 功能验收样例（形态：四件套 run.sh / env（直接引用现行环境目录）/ scripts / REPORT+evidence，
> 规范见 [`dev/images/CASE-TEMPLATE.md`](../../../images/CASE-TEMPLATE.md)「验收样例四件套」）。
> 本文件只记现行判据口径与已执行结果。从零到判定的过程、踩坑清单、判据口径的由来见
> [`NOTES-step-by-step.md`](NOTES-step-by-step.md)。

## 固化环境真卡结果（2026-12-19）

昇腾 910C（`npu1-11`）die 2 上运行 Qwen2.5-1.5B，退出码 0，九项判据全部为 `true`。
真实请求 7/7 返回 HTTP 200，均有非空生成且结束原因、生成计数符合原判据。两条 chat 回答
未命中内容期望，保留为观察项。服务在 65 秒就绪，注册 56 个唯一 KV 张量，分配 2340 个
CPU 块，宿主内存模式为 `pinned`。记录到 1 批 D2H store（4 块），H2D load 记录为 0 批。

同一运行的[机器判定](evidence/summary.json)、[判据日志截选](evidence/checkpoint-excerpt.txt)、
[原始服务日志](evidence/realcard/container/vllm_serve.log)、[原始请求结果](evidence/realcard/container/responses/)、
[两阶段组件加载证据](evidence/imports.json)和[宿主属主前后对照](evidence/host-ownership/comparison.md)已归档。
两个阶段均在实际解释器内核对了安全路径、搜索路径和发行包来源，遮蔽路径为空。清理后本方环境、
探针容器和进程的残留数均为 0。

## 旧环境真卡记录（2026-12-10）

**PASS。以下为 2026-12-10 22:31 在 910c-11 die 0 的旧环境真机记录：`result: PASS`，9 项判据全部为 true。**

这次真跑走完了第 1–6 步（起环境、aclInit、connector 加载、服务就绪、发请求、收尾）：`vllm serve` 经 connector
工厂加载 `flagmemory.tiering.offload.npu`，worker 侧完成 KV 张量注册与 CPU 块池分配；`/v1/completions` 与
`/v1/chat/completions` 共 7 条请求全部 HTTP 200。

| 判据 | 对应 RUNBOOK §4 | 2026-12-10 22:31 真跑 |
|---|---|---|
| `env_up_strict` | — | true |
| `acl_init_probe` | — | true |
| `connector_import_probe` | — | true |
| `service_ready` | — | true |
| `cp1_worker_registered` | 检查点 1 | true |
| `cp2_host_memory_mode_logged` | 检查点 2 | true |
| `request_completed` | 检查点 4 | true（7/7 条 HTTP 200 且输出非空） |
| `request_content_sane` | 检查点 4 | true（7/7 条：HTTP 200、ok、无 error、`finish_reason` 为 `length` 或 `stop`、`completion_tokens`>0） |
| `teardown_clean` | — | true |
| 池数字与「关 connector」基线一致 | 检查点 3 | 未判定（设计上只记录、不下判定） |

两条 chat 请求（`chat1` / `chat2`）的回答没有命中内容期望（`content_ok: false`）。内容期望是观察项、不计入判定，
逐条取值见「判据口径」。

原环境的[机器判定](https://github.com/FlagRT/runtime-team/blob/62795fb/dev/memory/cases/e2e-vllm-kv-offload-ascend/evidence/summary.json)
与[日志截选](https://github.com/FlagRT/runtime-team/blob/62795fb/dev/memory/cases/e2e-vllm-kv-offload-ascend/evidence/checkpoint-excerpt.txt)。两份文件由现行 `scripts/make_summary.py` 对这次
真跑的完整日志目录离线生成；真跑时仓的提交是 `007f39b`（记在 `runtime_team.head`），用该提交的汇总脚本对同一份
日志给出的 `result` 是 `FAIL`，两者只差 `request_content_sane` 一项的口径。完整日志在 910c-11
`/tmp/e2e-vllm-kv-offload-ascend-20261210-223119/`（临时目录，不进仓）。

## 判据口径

`overall: PASS` 需以下 9 项全真，并通过收集前和执行前的固化组件加载核对（`scripts/make_summary.py` 合成）。没执行到的阶段判据为 `null`，不是 `false`。
退出码 0 / 1 / 2 对应 `PASS` / `FAIL`（环境已起，但服务、connector 或请求不通）/ `ERROR`（环境不满足，无法下判定）。

| 判据 | 判什么 |
|---|---|
| `env_up_strict` | `up.sh --strict` 通过（镜像 id 与首发运行环境基线一致） |
| `acl_init_probe` | 容器内 aclInit 最小探针通过（只见 1 张 die，matmul 与 CPU 参考一致） |
| `connector_import_probe` | `flagmemory.tiering.offload.npu` 从当前解释器的镜像内 `site-packages` 导入，导出类在位 |
| `service_ready` | `GET /v1/models` 返回 200 |
| `cp1_worker_registered` | 服务日志出现 `NpuSimpleCPUOffloadWorker: N unique GPU KV tensors, allocating M CPU blocks` |
| `cp2_host_memory_mode_logged` | 服务日志出现 `NpuSimpleCPUOffloadWorker: host memory mode: …` |
| `request_completed` | 每条请求 HTTP 200 且输出非空 |
| `request_content_sane` | 每条请求 HTTP 200、`ok`、无 `error`、`finish_reason` 为 `stop` 或 `length`、`completion_tokens`>0；不看回答内容 |
| `teardown_clean` | 环境容器已删、停机前容器内进程无残留 |

基线外依赖为一张通过门禁的 NPU die 和模型 `~/models/Qwen2.5-1.5B`（昇腾 910C，主机名 `npu1-11`）。

逐容器核对所选 die 的显式设备映射，特权容器单列并按可能访问所有 die 判定。单 die 探针必须实际打开
设备节点并枚举到 1 张卡。整机容器清单、各 die 的显存及进程照常记录，本方带卡容器串行运行。
发版需同步修订协作仓[昇腾锁定声明的整机单容器约束](../../../stack.lock.910c.v4.yaml#L105)。

**请求腿的内容期望是观察项，不计入判定。** [`scripts/requests/expectations.json`](scripts/requests/expectations.json)
给 `c1` / `c1b` / `chat1` / `chat2` 四条请求设了内容期望（回答应包含的子串，不区分大小写），没列出的三条只要求
输出非空。命中与否记在 `summary.json` 的 `requests[].expect_contains` / `content_ok`：命中 `true`、未命中 `false`、
未设期望 `null`。2026-12-10 22:31 真跑的取值：

| 请求 | endpoint | 期望子串 | 回答（节选） | `content_ok` |
|---|---|---|---|---|
| `chat1` | `/v1/chat/completions` | `tokyo` | `What is the capital of Japan? Answer with just the city name.处置` | **false** |
| `chat2` | `/v1/chat/completions` | `5` | ` Geile` 后跟换行，同一 token 重复 8 次 | **false** |
| `c1` | `/v1/completions` | `paris` | ` Paris. The capital of France is also the capital of the European Union. The` | true |
| `c1b` | `/v1/completions` | `paris` | 与 `c1` 逐字相同 | true |
| `c2` | `/v1/completions` | （未设） | ` jumps over the lazy dog.\nThe quick brown fox jumps over the lazy dog.` | null |
| `long-a` | `/v1/completions` | （未设） | ` The passage is mainly about the history and development of telescopes, their use in astronomy, …` | null |
| `long-b` | `/v1/completions` | （未设） | 与 `long-a` 逐字相同 | null |

其余只记录、不下判定的项：检查点 3（池数字与「关 connector」基线一致，需要开关对照腿；本样例只记池数字，
`checkpoints.cp3_pool_lines`）；`observational_connector_markers`（connector 自写 marker 的摘要，记 scheduler↔worker
是否真走过 store/load）。

## 用途与设计（复跑时会发生什么）

- **验收对象**：把 FlagMemory（显存池管理器）的 npu KV→Host 卸载 connector
  （`flagmemory.tiering.offload.npu` / `NpuSimpleCPUOffloadConnector`）接进一条**真实** `vllm serve`
  服务，由 vLLM 的 connector 工厂经 `kv_connector_module_path` 加载，worker 侧完成 KV 张量注册与
  CPU 块池分配，服务对真实请求正常应答。
- **与 `connector-ascend` 的区别**：那个样例绕开 vLLM、直接驱动 `NpuDmaCopyBackend` 做字节级搬运，
  证明的是搬运函数本身对不对；本样例不直接调用任何拷贝函数，证明的是「这条服务路径本身通不通」。
  两者互补，不能互相替代。
- **环境**：引用[昇腾推理固化镜像的首发运行环境](../../../images/ascend-infer-vllm/v2/env/v0/)。
  仅映射所选 die 和三个控制节点，只读挂载驱动与模型目录。被测组件从镜像内 `site-packages` 加载。
  标准服务入口、样例脚本、探针与日志钩子均经 `docker cp` 送入。
- **服务启动**：走组内启动标准 `dev/device-context/prototype/scripts/serve_standard.sh`（不另拼命令），
  FM 仓 `flagmemory/tiering/offload/npu/RUNBOOK.md` §3 的两处增量经它的 `EXTRA_ARGS` 透传：
  `--enable-prefix-caching --kv-transfer-config '{"kv_connector":"NpuSimpleCPUOffloadConnector","kv_connector_module_path":"flagmemory.tiering.offload.npu","kv_role":"kv_both","kv_connector_extra_config":{"cpu_bytes_to_use":8589934592}}'`。
  **这与 RUNBOOK §3 的逐字原文差一个 `kv_role`**：原文没有它，vLLM 0.20.2 的参数校验直接拒绝
  （`Please specify kv_role when kv_connector is set`）。`run.sh` 核对两串内置参数的关系，归档实际下发串。
  模型用 `~/models/Qwen2.5-1.5B`（RUNBOOK 举例的是 OneRec-8B，这里换成加载快的小模型）。
- **取证钩子**：connector 用 `vllm.logger.init_logger(__name__)` 打的检查点 1/2 两行，在真实 `vllm serve` 下
  默认发不出来（vLLM 只给 `vllm.*` 日志树配 handler，`flagmemory.*` 的有效级别被根 logger 的 WARNING 压住）。
  样例自带的 [`scripts/pyhook/sitecustomize.py`](scripts/pyhook/sitecustomize.py) 只给 `flagmemory` 这棵树挂一个
  stderr handler 并把级别设为 INFO；[`scripts/launch_in_container.sh`](scripts/launch_in_container.sh) 把该目录
  追加进 `PYTHONPATH`，`vllm serve` 的 APIServer 与 spawn 出来的 EngineCore 两个解释器启动时都会 import 它，
  输出经 stderr 进 `vllm_serve.log`。它只影响日志可见性，不改 connector 的执行路径，不改 FlagMemory / vLLM 的文件。
  开关 `E2E_CONNECTOR_LOG_HOOK`（默认开，经 `docker exec -e` 传进容器）；`summary.json` 的
  `connector_log_sink` 记本次取值。
- **流程**（`run.sh`，幂等，失败路径同样收尾）：0 前置核对（设备门禁 / 镜像 id / 端口 / 下发参数 / 模型）→ 1 `up.sh --strict` → 2 容器内探针（aclInit 最小探针，对应
  RUNBOOK §0 坑②；connector import 探针）→ 3 起服务并保持运行 → 4 发真实请求（`/v1/completions`
  与 `/v1/chat/completions`，原始响应整份落盘）→ 5 摘检查点 1/2 原文 → 6 收尾（拷日志 → 清 vLLM
  进程 → `compose down` → 复核容器已删、无残留进程）→ 7 归档[机器判定](evidence/summary.json)和[两阶段组件加载证据](evidence/imports.json)。

## 旧环境的验证范围（2026-12）

**已验证（真机，2026-12-10 22:31，910c-11 die 0）**

1. `up.sh --strict` 起单 die 带卡容器通过，镜像 id 与 env/v1 基线一致（`sha256:2e56022ae5b3…`）。
2. aclInit 最小探针通过：容器内只见 1 张 die，matmul 与 CPU 参考的最大绝对偏差 2.289e-05。
   RUNBOOK §0 坑①②（500000 / 507899）都没有出现。
3. connector import 探针通过：`flagmemory.tiering.offload.npu` 从 `/workspace/FlagMemory` 导入，
   `NpuSimpleCPUOffloadConnector` / `NpuSimpleCPUOffloadWorker` / `NpuDmaCopyBackend` 在位。
4. 服务就绪（70 s）：vLLM 接受补了 `kv_role` 的那串 `--kv-transfer-config`；connector 工厂两次创建
   `NpuSimpleCPUOffloadConnector`（`role=WORKER` 与 `role=SCHEDULER`，`per_rank=8.00 GB, world_size=1,
   mode=eager`）；`serve_standard.sh` 自带的生成冒烟通过（8 tokens）。
5. 检查点 1/2 的两行出现在真实 EngineCore 进程的日志里（`container/vllm_serve.log` 第 194 / 196 行）：
   56 个唯一 KV 张量（28 层 × k/v）、2340 个 CPU 块（8.00 GB）、每层页 3.50 MiB；`host memory mode: pinned`。
6. 7 条请求全部 HTTP 200（`/v1/completions` 5 条、`/v1/chat/completions` 2 条），`completion_tokens` 16–32，
   `finish_reason` 6 条 `length`、1 条 `stop`，无 error。
7. 收尾：容器已删，无残留进程，die 0 上零进程。

worker 侧注册与 store 的旁证（connector 自写 marker，不计入判定）：`register entered n_entries=28` →
`dedup done n_unique=56 … cpu_blocks=2340` → `backend init done pin_modes=['pinned']` → `register COMPLETED`；
scheduler 发过 store（`meta store_ev=0 n_store=4`），worker 回报 `completed_store={0: 1}`；D2H DMA 提交 1 批 4 块，
H2D 0 批。

**已验证（不需要占卡）**

- **离线自测 `scripts/selftest_offline.sh`，49 项全部符合预期**（2026-12-12 在 910c-11 宿主上用 PATH 垫片与 mock）：
  门禁 10 个场景；`launch_in_container.sh → 真实 serve_standard.sh`，截获它交给 `vllm serve` 的 argv，
  `--kv-transfer-config` 后面那一个元素与下发串逐字相等，取证钩子开 / 关两种取值都到达；请求腿对 mock
  7/7（chat 走 `/v1/chat/completions`）；汇总脚本在全通过、内容期望全未命中、`finish_reason` 不合法、HTTP 500、
  `completion_tokens` 为 0、缺检查点 1 六种日志上分别判 `PASS` / `PASS` / `FAIL` / `FAIL` / `FAIL` / `FAIL`。

**未验证**

- **回答内容是否正确**：判据不看回答内容，本样例对此不下判定。2026-12-10 22:31 真跑里两条 chat 请求的回答
  没有命中内容期望（见「判据口径」的观察项表）。
- 检查点 3 需要开关对照腿，本样例设计上不下判定；检查点 5/6 不在范围。
- 换入（H2D load）没有在这次真跑里触发（0 批）；换入换出的正确性是 `connector-ascend` 的事。

## 旧环境的 RUNBOOK 核对（2026-12）

- **翻车表五条在 22:31 真跑里一条都没有挡路**：`NpuDmaCopyBackend` 正常启动（`started for device npu:0`），
  服务日志里没有 Traceback；`pin_memory()` 可用（`host memory mode: pinned`，没走 pageable 降级）；D2H copy
  成功提交 1 批 4 块；worker 回报 `completed_store={0: 1}`；dedup 后 N=56，等于 28 层 × 2。
- **RUNBOOK §0 的三个环境坑**：坑①（500000）、坑②（507899）没出现——容器是 host 网络 + 单 die 设备映射
  （不是 `--privileged`），aclInit 照样通过；坑③按本样例的门禁执行（先查 `npu-smi`，只选零进程的 die；
  这次运行前机器上无其他带卡容器）。
- **表外的一处，现行绕法**：RUNBOOK §3 的启动命令缺 `kv_role`，vLLM 起不来。绕法是下发「原文 +
  `kv_role=kv_both`」，不改 RUNBOOK、不改 vLLM（见「用途与设计」）。
- **取证钩子不算绕过被测路径**：它只让 connector 自己的日志行可见，不碰 connector 的执行路径。
  但要知道：**检查点 1/2 判 true 依赖这个钩子**。关掉它（`E2E_CONNECTOR_LOG_HOOK=0`）就是真实默认行为——
  这两行不出现，`cp1` / `cp2` 判 false。connector 侧自己的 logger 级别问题留给 FlagMemory 属主处理。
- 没有与他人共卡；没有放宽门禁；没有改 FlagMemory、vllm / vllm-ascend、环境目录的任何文件。

## 旧环境的收尾状态（2026-12）

- 22:31 那次：环境容器 `flagrt-infer-v1-env-v1-910c` 已删，无残留进程，die 0 上零进程。
- 机器上 8 个只挂 `sleep infinity` 的占位容器在这次真跑前处于停止状态（腾机器；名字与 id 清单
  `/tmp/xliu969-e2e-r4/restore-list.tsv`），`run.sh` 返回后已 `docker start` 恢复，逐个复核 id 匹配、状态
  running（`/tmp/xliu969-e2e-r4/restore.log`：8/8）。
- 2026-12-12 离线生成现行 `evidence/` 这一步只读了 `/tmp/e2e-vllm-kv-offload-ascend-20261210-223119/`：
  没有起容器、没有占 die，也没有执行 docker / npu-smi 命令（同日跑离线自测时在 PATH 最前放了拒绝执行的守卫
  垫片，守卫日志为空）。
- FlagMemory 仓的文件未做任何修改（HEAD 仍是 `58e60a9`，已跟踪文件无未提交改动）。

## 复跑

仓根执行，例中的 die 2 须先核对现场。预检模式 1 只核对设备映射，模式 2 追加开卡实测。

```bash
export INFER_DIE=2 FLAGRT_MODELS_DIR="$(readlink -f "$HOME/models")"
E2E_GATE_ONLY=2 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh
bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh
bash dev/memory/cases/e2e-vllm-kv-offload-ascend/scripts/selftest_offline.sh
python3 dev/memory/cases/e2e-vllm-kv-offload-ascend/scripts/make_summary.py <日志目录> <summary.json> <checkpoint-excerpt.txt>
```

## 适用边界

- 只验 RUNBOOK §4 检查点 1/2/4。检查点 3 需要「关 connector」的开关对照腿，本样例只记录池数字；
  检查点 5/6（RSS、gen-matrix 开关对照）不在范围。
- 判据不看回答内容：本样例证明的是「接了 connector 的这条服务路径通、请求正常应答」，不证明模型答得对。
- 请求集里有一组长 prompt（约 3 千字符）的重复请求，目的是让 eager 模式的 scheduler 真的调度一次
  D2H store；它是观察项（记在 `observational_connector_markers`），不计入判定，也不代表验证了换入换出
  的正确性——后者是 `connector-ascend` 的事。
- `run.sh` 内置的参数原文录自显存组件仓的 `flagmemory/tiering/offload/npu/RUNBOOK.md` §3。
  运行时核对实际下发串等于该常量加 `kv_role=kv_both`。

<!-- changelog
2026-12-19：出处断言由 /workspace/FlagMemory/ 改为本解释器的镜像内 site-packages，因固化环境
从镜像安装位置加载显存组件。模块、导出类与 connector_import_probe 键保留。设备门禁由整机拒绝
改为核对所选 die 的映射及实测打开、枚举。旧环境的整机单容器条款见协作仓
dev/stack.lock.910c.v4.yaml 第 105、124、158 行，需随推理固化镜像发版同步修订。
-->
