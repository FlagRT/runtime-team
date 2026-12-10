# 验收样例 · e2e-vllm-kv-offload-ascend —— 真实 vLLM 服务 + FlagMemory npu KV 卸载 connector 端到端（昇腾 910C）

> 功能验收样例（形态：四件套 run.sh / env（直接引用现行环境目录）/ scripts / REPORT+evidence，
> 规范见 [`dev/images/CASE-TEMPLATE.md`](../../../images/CASE-TEMPLATE.md)「验收样例四件套」）。

## 结论（现状，2026-12-10）

**尚未 PASS。仓内 `evidence/` 是 2026-12-10 08:49 在 910c-11 die 0 的一次完整真跑：`result: FAIL`。**

那次真跑第一次走完了第 1–6 步（起环境、aclInit、connector 加载、服务就绪、发请求、收尾），
说明「真实 `vllm serve` 经 connector 工厂加载 `flagmemory.tiering.offload.npu`、服务对
`/v1/completions` 请求正常应答」这条路是通的。FAIL 落在三项判据上，**三项都出在样例侧（日志取证方式、
请求路径），不是 FlagMemory 功能缺口**（见下节）。两处缺陷已修，但**修复后的脚本还没有真跑过**——机器上的
带卡容器不满足停容器条件，`run.sh` 的前置核对不放行（见「修复后为什么还没有真跑」）。所以下表是修复前
那次的结果，不能当作修复后脚本的成绩。

| 判据 | 对应 RUNBOOK §4 | 2026-12-10 08:49 真跑（修复前的脚本） |
|---|---|---|
| `env_up_strict` | — | true |
| `acl_init_probe` | — | true |
| `connector_import_probe` | — | true |
| `service_ready` | — | true |
| `cp1_worker_registered` | 检查点 1 | **false**（缺陷 ①） |
| `cp2_host_memory_mode_logged` | 检查点 2 | **false**（缺陷 ①） |
| `request_completed` | 检查点 4 | **false**（缺陷 ②：两条 chat 请求 404） |
| `request_content_sane` | 检查点 4 | true |
| `teardown_clean` | — | true |
| 池数字与「关 connector」基线一致 | 检查点 3 | 未判定（设计上只记录、不下判定） |

证据：[`evidence/summary.json`](evidence/summary.json)（`result: FAIL`，`aborted_at_stage: requests`）、
[`evidence/checkpoint-excerpt.txt`](evidence/checkpoint-excerpt.txt)。
完整日志在 910c-11 `/tmp/e2e-vllm-kv-offload-ascend-20261210-084957/`（临时目录）。

## 两处样例自身缺陷与修法

**① 检查点 1/2 的两行日志在真实 `vllm serve` 下默认发不出来（`cp1` / `cp2` 判 false）。**

- 现象：服务日志里没有 `NpuSimpleCPUOffloadWorker: N unique GPU KV tensors, allocating M CPU blocks`
  和 `NpuSimpleCPUOffloadWorker: host memory mode: …`；而 connector 自己写的旁证 marker 显示 worker 侧
  注册整段走完：`register entered n_entries=28` → `dedup done n_unique=56 … cpu_blocks=2340` →
  `backend init done pin_modes=['pinned']` → `register COMPLETED`。
- 根因在日志级别本身，不是日志采集丢数据：connector 用 `vllm.logger.init_logger(__name__)`，logger 名在
  `flagmemory.*` 下。vLLM 只给 `vllm.*` 这棵树配 handler 并设 INFO；`flagmemory` 这棵树没有 handler、
  级别 NOTSET，一路继承到根 logger 的 WARNING ⇒ `flagmemory.tiering.offload.npu.npu_worker` 的有效级别是
  WARNING，`logger.info(...)` 在级别检查这一步就被丢弃。2026-12-10 在 910c-11 真机日志与同一镜像的无卡
  容器里都核对过。
- 修法（样例自带的取证钩子，不属于被测对象）：[`scripts/pyhook/sitecustomize.py`](scripts/pyhook/sitecustomize.py)
  只给 `flagmemory` 这棵树挂一个 stderr handler 并把级别设为 INFO；[`scripts/launch_in_container.sh`](scripts/launch_in_container.sh)
  把该目录追加进 `PYTHONPATH`，`vllm serve` 的 APIServer 与 spawn 出来的 EngineCore 两个解释器启动时都会
  import 它，输出经 stderr 进 `vllm_serve.log`。它不改 connector 的执行路径，不改 FlagMemory / vLLM 的文件。
  开关 `E2E_CONNECTOR_LOG_HOOK`（默认开，经 `docker exec -e` 传进容器）；`summary.json` 的
  `connector_log_sink` 记本次取值。
- 没选 `VLLM_LOGGING_CONFIG_PATH`：它也能让两行可见，但配置必须连带重定义 `vllm` 树的 handler 与格式，
  改到的是 vLLM 自己日志的呈现方式。
- 验证到哪一步：在同一镜像的无卡容器里，经 `npu_worker` 模块自己的 logger 对象发这两行——钩子关：有效级别
  WARNING、两行不出现；钩子开：主进程与 spawn 子进程里两行都落到 stderr，文本能被 `make_summary.py` 的
  正则匹配。又用真实的 `launch_in_container.sh` → 真实 `serve_standard.sh` → `nohup vllm serve`（`vllm` 换成
  打印 logger 状态的垫片）走了一遍，结论相同。**带卡的真实 vLLM 进程里还没有验证过。**

**② 两条 chat 请求打到了不存在的路径 `/v1/chat`（404）。**

- 根因：`scripts/e2e_requests.sh` 用 `/v1/<请求体文件名的 endpoint 段>` 拼路径，chat 被拼成 `/v1/chat`；
  离线自测的 mock 又对任意路径都应答，没拦住。
- 修法：endpoint → 路径的映射显式写死（`completions` → `/v1/completions`，`chat` → `/v1/chat/completions`），
  未登记的 endpoint 直接报脚本用法错误。chat 请求体本来就是 `messages` 数组格式，没改。离线自测的 mock 改成
  对未登记路径回 404，并断言 chat 实际打到 `/v1/chat/completions`。

随同一并修掉的三处（离线自测查出）：响应落盘名回到约定 `<请求体文件名>.response.json`；`run.sh` 只把
`sitecustomize.py` 本体拷进容器并核对落位；离线自测「钩子关」用例的参数个数写错（8 个，签名是 7 个）。

## 修复后为什么还没有真跑

`run.sh` 第 0 步前置核对要求机器上没有别人的带卡容器（env/v1 compose 头注【设备纪律】）。2026-12-10 14:52
之后每次核对都不满足；21:17 实测：

- npu-smi 进程表 16 张 die 全部零进程；
- 但有 14 个别人的带卡容器在跑：8 个只挂着 `sleep infinity` 的占位容器（`npu-eval`、
  `flagos-op-ascend-daizijian`、`temp-cp-npu012345`、`adrec3-acc` / `adrec3-run` / `adrec3-new` / `adrec3-new2`、
  `fs-acc`），另有 6 个 `adrec3-npu1-11-*` 交互式容器（`docker run -it --rm` 起的，各有一个 `/bin/bash`；
  `AutoRemove=true`，一停就被 docker 自动删除，无法恢复）。

临时停掉占位容器来腾机器的前提是「npu-smi 全局零进程，且在跑进程全部是 `sleep infinity` 占位」；有那 6 个
交互式容器在，前提不成立。所以没有停任何容器，也没有放宽门禁与他人共卡。要让修复后的脚本真跑，需要那 6 个
交互式容器退出，或与属主协调。

## 用途与设计（复跑时会发生什么）

- **验收对象**：把 FlagMemory（显存池管理器）的 npu KV→Host 卸载 connector
  （`flagmemory.tiering.offload.npu` / `NpuSimpleCPUOffloadConnector`）接进一条**真实** `vllm serve`
  服务，由 vLLM 的 connector 工厂经 `kv_connector_module_path` 加载，worker 侧完成 KV 张量注册与
  CPU 块池分配，服务对真实请求正常应答。
- **与 `connector-ascend` 的区别**：那个样例绕开 vLLM、直接驱动 `NpuDmaCopyBackend` 做字节级搬运，
  证明的是搬运函数本身对不对；本样例不直接调用任何拷贝函数，证明的是「这条服务路径本身通不通」。
  两者互补，不能互相替代。
- **环境**：直接引用现行环境目录
  [`dev/images/ascend-infer-vllm/v1/env/v1`](../../../images/ascend-infer-vllm/v1/env/v1/)（华为昇腾官方
  vllm-ascend 镜像，单 die 映射，`up.sh --strict` 核对镜像 id）。FlagMemory 仓不在本仓版本管理内，
  靠整仓挂载到 `/workspace` 让 `/workspace/FlagMemory` 可见，容器内 `PYTHONPATH` 前置该路径。
- **服务启动**：走组内启动标准 `dev/device-context/prototype/scripts/serve_standard.sh`（不另拼命令），
  FM 仓 `flagmemory/tiering/offload/npu/RUNBOOK.md` §3 的两处增量经它的 `EXTRA_ARGS` 透传：
  `--enable-prefix-caching --kv-transfer-config '{"kv_connector":"NpuSimpleCPUOffloadConnector","kv_connector_module_path":"flagmemory.tiering.offload.npu","kv_role":"kv_both","kv_connector_extra_config":{"cpu_bytes_to_use":8589934592}}'`。
  **这与 RUNBOOK §3 的逐字原文差一个 `kv_role`**：原文没有它，vLLM 0.20.2 的参数校验直接拒绝
  （`Please specify kv_role when kv_connector is set`，2026-12-10 08:41 在 910c-11 真跑时的服务日志，
  `/tmp/e2e-vllm-kv-offload-ascend-20261210-084101/`），服务起不来。`run.sh` 仍逐字
  核对原文在位，下发「原文 + `"kv_role":"kv_both"`」，两串都记进 evidence；RUNBOOK 自身没在本样例里改。
  模型用 `~/models/Qwen2.5-1.5B`（RUNBOOK 举例的是 OneRec-8B，这里换成加载快的小模型）。
- **流程**（`run.sh`，幂等，失败路径同样收尾）：0 前置核对（设备门禁 / 镜像 id / 端口 / RUNBOOK 原文
  仍含同一串 kv-transfer-config / 模型）→ 1 `up.sh --strict` → 2 容器内探针（aclInit 最小探针，对应
  RUNBOOK §0 坑②；connector import 探针）→ 3 起服务并保持运行 → 4 发真实请求（`/v1/completions`
  与 `/v1/chat/completions`，原始响应整份落盘）→ 5 摘检查点 1/2 原文 → 6 收尾（拷日志 → 清 vLLM
  进程 → `compose down` → 复核容器已删、无残留进程）→ 7 `evidence/summary.json`。
- **判据**：`overall: PASS` 需 9 项全真（见 `run.sh` 头注）。退出码 0 / 1 / 2 对应 `PASS` / `FAIL`
  （环境已起但服务、connector 或请求不通）/ `ERROR`（环境不满足，无法下判定）。没执行到的阶段判据为
  `null`，不是 `false`。

## 已验证的与未验证的（请按这个口径看待本目录）

**已验证（真机，2026-12-10 08:49，910c-11 die 0，修复前的脚本）**

1. `up.sh --strict` 起单 die 带卡容器通过，镜像 id 与 env/v1 基线一致（`sha256:2e56022ae5b3…`）。
2. aclInit 最小探针通过：容器内只见 1 张 die，matmul 与 CPU 参考的最大绝对偏差 1.9e-05。
   RUNBOOK §0 坑①②（500000 / 507899）都没有出现。
3. connector import 探针通过：`flagmemory.tiering.offload.npu` 从 `/workspace/FlagMemory` 导入，
   `NpuSimpleCPUOffloadConnector` / `NpuSimpleCPUOffloadWorker` / `NpuDmaCopyBackend` 在位。
4. 服务就绪（60 s）：vLLM 接受补了 `kv_role` 的那串 `--kv-transfer-config`；connector 工厂两次创建
   `NpuSimpleCPUOffloadConnector`（`role=WORKER` 与 `role=SCHEDULER`，`per_rank=8.00 GB, world_size=1,
   mode=eager`）；`serve_standard.sh` 自带的生成冒烟通过（8 tokens）。
5. worker 侧注册走完（marker 旁证，不计入判定）：56 个唯一 KV 张量（28 层 × k/v）、2340 个 CPU 块、
   pin 模式 `pinned`；scheduler 发过 store（`meta store_ev=0 n_store=4`），worker 回报
   `completed_store={0: 1}`。
6. `/v1/completions` 5 条请求全部 200 且输出非空，带内容期望的两条（`c1` / `c1b` 含 Paris）符合。
7. 收尾：容器已删，无残留进程，die 0 上零进程。

**已验证（不需要占卡）**

- **离线自测 `scripts/selftest_offline.sh`，44 项全部符合预期**（910c-11 宿主上用 PATH 垫片与 mock）：
  门禁 10 个场景；`launch_in_container.sh → 真实 serve_standard.sh`，截获它交给 `vllm serve` 的 argv，
  `--kv-transfer-config` 后面那一个元素与下发串逐字相等，取证钩子开 / 关两种取值都到达；请求腿对 mock
  7/7（chat 走 `/v1/chat/completions`）；汇总脚本在全通过与缺检查点 1 两种日志上分别判 `PASS` 与 `FAIL`。
- **取证钩子在同一镜像的无卡容器里**按上文「验证到哪一步」验过。

**未验证（必须占一张 die）**

- **修复后的脚本在真机上的完整一轮**：检查点 1/2 的两行是否出现在真实 EngineCore 进程的日志里、chat 请求
  是否 200、九项是否全真（即 `result: PASS`）。这部分只有离线与无卡实证，**无卡验证通过不等于样例通过**。
- 检查点 3 需要开关对照腿，本样例设计上不下判定；检查点 5/6 不在范围。

## 有没有踩到 RUNBOOK §5 翻车表里的坑、用了哪种绕过

- **翻车表五条在 08:49 那次真跑里一条都没遇到**：`torch.npu.Stream` 构造没报错；`pin_memory()` 可用
  （marker `pin_modes=['pinned']`，没走 pageable 降级）；服务日志里没有 Traceback；dedup 后 N=56，
  等于 28 层 × 2。
- **RUNBOOK §0 的三个环境坑**：坑①（500000）、坑②（507899）没出现——容器是 host 网络 + 单 die 设备映射
  （不是 `--privileged`），aclInit 照样通过；坑③按本样例的门禁执行（先查 `npu-smi`，只选零进程的 die）。
- **表外撞到并绕开的一处**：RUNBOOK §3 的启动命令缺 `kv_role`，vLLM 起不来。绕法是下发「原文 +
  `kv_role=kv_both`」，不改 RUNBOOK、不改 vLLM（见「用途与设计」）。
- **取证钩子不算绕过被测路径**：它只让 connector 自己的日志行可见，不碰 connector 的执行路径。
  但要知道：**检查点 1/2 判 true 依赖这个钩子**。关掉它（`E2E_CONNECTOR_LOG_HOOK=0`）就是真实默认行为——
  这两行不出现，`cp1` / `cp2` 判 false。connector 侧自己的 logger 级别问题留给 FlagMemory 属主处理。
- 没有与他人共卡；没有放宽门禁；没有改 FlagMemory、vllm / vllm-ascend、环境目录的任何文件。

## 收尾状态

- 08:49 那次：环境容器 `flagrt-infer-v1-env-v1-910c` 已删，无残留进程，die 0 上零进程。运行前机器上 7 个
  只挂 `sleep infinity` 的占位容器（当时 npu-smi 全局零进程）被临时 `docker stop` 腾机器，运行后已
  `docker start` 恢复（`/tmp/e2e-vllm-kv-offload-ascend-20261210-occupancy/stopped.tsv` 记了名字与 id；
  这 7 个容器 09:08 起重新在跑，id 与记录一致）。
- 本样例在 08:52 之后没有再起过任何带卡容器。调试取证钩子时起过不带卡的短命容器，均已删除。
- FlagMemory 仓的文件未做任何修改（HEAD 仍是 `58e60a9`，已跟踪文件无未提交改动）。

## 复跑

```bash
# 机器上没有别人的带卡容器、且有零进程的 die 时（仓根执行；从别的 worktree 运行时加
# E2E_WORKSPACE_ROOT=<含 FlagMemory/ 的仓根>）
E2E_GATE_ONLY=1 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh   # 先预检，输出 gate: PASS 再继续
bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh                   # 全流程，末尾 overall: PASS / FAIL / ERROR
E2E_WAIT_IDLE_SECS=1800 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh   # 设备不空闲时最多等 30 分钟，每 60s 重查
# 不占卡的自测
bash dev/memory/cases/e2e-vllm-kv-offload-ascend/scripts/selftest_offline.sh <含 FlagMemory/ 的仓根>
```

跑完后 `evidence/summary.json` 与 `evidence/checkpoint-excerpt.txt` 会被该次结果覆盖，REPORT 的结论节
与判据表需要按实际结果重写。

## 适用边界

- 只验 RUNBOOK §4 检查点 1/2/4。检查点 3 需要「关 connector」的开关对照腿，本样例只记录池数字；
  检查点 5/6（RSS、gen-matrix 开关对照）不在范围。
- 请求集里有一组长 prompt（约 3 千字符）的重复请求，目的是让 eager 模式的 scheduler 真的调度一次
  D2H store；它是观察项（记在 `observational_connector_markers`），不计入判定，也不代表验证了换入换出
  的正确性——后者是 `connector-ascend` 的事。
- FlagMemory 仓钉在提交 `58e60a94929e8920166fe634b1709290fef1bf4f` 时编写；RUNBOOK §3 原文若改动，
  `run.sh` 会在预检阶段拒绝执行（防止文档改了、脚本还在跑旧参数）。

## 顺带发现（不属本样例范围，均未处理）

1. **RUNBOOK §3 的启动命令缺 `kv_role`**，vLLM 0.20.2 的 `KVTransferConfig` 校验直接拒绝，照抄原文起不来服务。
2. **RUNBOOK §4 检查点 1/2 的两行在真实 `vllm serve` 下默认不可见**：connector 的 logger 名不在 `vllm.*`
   树下，有效级别被根 logger 的 WARNING 压住。按文档「看启动日志确认」这一步，不抬日志级别是看不到的。
3. **`npu-smi` 芯片行是 3 个单元格**（AICore、Memory、HBM 并在同一格），不是看表头以为的 4 格。
   `dev/memory/npu-who.sh` 从这一格里取 HBM 已用值时取错了 token，输出里 HBM 列显示 `0/65536`，
   而实测每张 die 已用约 26 GB。本样例的解析（`scripts/npu_smi_die_table.awk`）按行尾取，两种版式都兼容。
4. 本机同时存在多个映射了 Ascend 设备的容器（21:17 实测 14 个带卡容器），与 env/v1 compose 头注
   「第二个带卡容器一律 EBUSY」的说法不一致。只记录，没有排查。
5. 本机没有 docker0 网桥，容器走默认 bridge 网络起不来（`could not find bridge docker0`），只能用
   host 网络或 `--network none`。env/v1 的 compose 文件用的是 host 网络，不受影响。
6. Python 模块路径 `flagmemory.tiering.offload.npu` 与目录路径 `flagmemory/tiering/offload/npu` 是
   两回事；本目录的脚本曾把前者当后者去拼 RUNBOOK 的位置，是离线自测的「只预检」模式把它查出来的。
