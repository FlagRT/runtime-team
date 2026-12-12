# 从零到判定：逐步操作手记

> 日常复跑直接用 [`REPORT.md`](REPORT.md)「复跑」节的单入口命令。本文件是过程记录：从建样例到现行判据
> 口径之间做过什么、踩了哪些坑、口径为什么是现在这样。REPORT 只记现状，这些放这里。

## 1. 时间线（910c-11，UTC+8）

| 时间 | 做了什么 | 结果 |
|---|---|---|
| 2026-12-08 | 建样例（`run.sh` / `scripts/` / 离线自测），提交 `24c9fd4` | 只有离线自测；当天设备被占，没执行到服务启动 |
| 2026-12-10 08:41 | 第一次起服务 | 服务起不来：RUNBOOK §3 原文缺 `kv_role`，被 vLLM 参数校验拒绝。日志 `/tmp/e2e-vllm-kv-offload-ascend-20261210-084101/` |
| 2026-12-10 08:49 | 第一次走到请求腿 | `result: FAIL`：`cp1` / `cp2` / `request_completed` 三项 false（§2 的两处缺陷）。日志 `/tmp/e2e-vllm-kv-offload-ascend-20261210-084957/` |
| 2026-12-10 09:00–21:35 | 修两处缺陷、加取证钩子；无卡实证 + 离线自测 44/44；提交 `007f39b` | 修复后的脚本没能真跑：设备门禁不放行（§3） |
| 2026-12-10 22:31–22:33 | 修复后的脚本真跑（`007f39b`） | 9 项里 8 项 true；`request_content_sane: false`，当次现场汇总 `result: FAIL`。日志 `/tmp/e2e-vllm-kv-offload-ascend-20261210-223119/` |
| 2026-12-10 22:44 | 无卡对照：两条 chat 回答为什么跑题（§4） | 与 connector 无关，是模型自身的输出 |
| 2026-12-12 | 判据口径对齐 PTG_1（§4）；对 22:31 的完整日志离线重算 `evidence/`（§5） | `result: PASS`，9 项全 true |

以上 `/tmp/…` 路径都在 910c-11 上，是临时目录，不进仓。

## 2. 样例自身两处缺陷与修法（2026-12-10 22:31 真跑确认都已修好）

**① 检查点 1/2 的两行日志在真实 `vllm serve` 下默认发不出来（`cp1` / `cp2` 判 false）。**

- 现象：08:49 那次服务日志里没有 `NpuSimpleCPUOffloadWorker: N unique GPU KV tensors, allocating M CPU blocks`
  和 `NpuSimpleCPUOffloadWorker: host memory mode: …`；而 connector 自己写的旁证 marker 显示 worker 侧
  注册整段走完：`register entered n_entries=28` → `dedup done n_unique=56 … cpu_blocks=2340` →
  `backend init done pin_modes=['pinned']` → `register COMPLETED`。
- 根因在日志级别本身，不是日志采集丢数据：connector 用 `vllm.logger.init_logger(__name__)`，logger 名在
  `flagmemory.*` 下。vLLM 只给 `vllm.*` 这棵树配 handler 并设 INFO；`flagmemory` 这棵树没有 handler、
  级别 NOTSET，一路继承到根 logger 的 WARNING ⇒ `flagmemory.tiering.offload.npu.npu_worker` 的有效级别是
  WARNING，`logger.info(...)` 在级别检查这一步就被丢弃。2026-12-10 在 910c-11 真机日志与同一镜像的无卡
  容器里都核对过。
- 修法（样例自带的取证钩子，不属于被测对象）：[`scripts/pyhook/sitecustomize.py`](scripts/pyhook/sitecustomize.py)
  只给 `flagmemory` 这棵树挂一个 stderr handler 并把级别设为 INFO；
  [`scripts/launch_in_container.sh`](scripts/launch_in_container.sh) 把该目录追加进 `PYTHONPATH`，
  `vllm serve` 的 APIServer 与 spawn 出来的 EngineCore 两个解释器启动时都会 import 它，输出经 stderr 进
  `vllm_serve.log`。开关 `E2E_CONNECTOR_LOG_HOOK`（默认开）。现行行为见 REPORT「用途与设计 · 取证钩子」。
- 没选 `VLLM_LOGGING_CONFIG_PATH`：它也能让两行可见，但配置必须连带重定义 `vllm` 树的 handler 与格式，
  改到的是 vLLM 自己日志的呈现方式。
- 22:31 真跑：钩子 on，两行出现在 `container/vllm_serve.log` 第 194 / 196 行，`cp1` / `cp2` 判 true。

**② 两条 chat 请求打到了不存在的路径 `/v1/chat`（404）。**

- 根因：`scripts/e2e_requests.sh` 用 `/v1/<请求体文件名的 endpoint 段>` 拼路径，chat 被拼成 `/v1/chat`；
  离线自测的 mock 又对任意路径都应答，没拦住。
- 修法：endpoint → 路径的映射显式写死（`completions` → `/v1/completions`，`chat` → `/v1/chat/completions`），
  未登记的 endpoint 直接报脚本用法错误。chat 请求体本来就是 `messages` 数组格式，没改。离线自测的 mock 改成
  对未登记路径回 404，并断言 chat 实际打到 `/v1/chat/completions`。
- 22:31 真跑：两条 chat 请求都是 `/v1/chat/completions`、HTTP 200。

随同一并修掉的四处：响应落盘名回到约定 `<请求体文件名>.response.json`；`run.sh` 只把 `sitecustomize.py` 本体
拷进容器并核对落位（整目录拷会把宿主自测留下的 `__pycache__` 带进容器）；`E2E_CONNECTOR_LOG_HOOK` 须显式
`docker exec -e` 传进容器（docker exec 不继承宿主环境变量，否则宿主上设 0 时容器内钩子仍是 on、`summary.json`
却记 off）；离线自测「钩子关」用例的参数个数写错（8 个，签名是 7 个）。

## 3. 设备门禁与占位容器

`run.sh` 第 0 步前置核对要求机器上没有别人的带卡容器（env/v1 compose 头注【设备纪律】）。2026-12-10 14:52
之后每次核对都不满足；21:17 实测：

- npu-smi 进程表 16 张 die 全部零进程；
- 但有 14 个别人的带卡容器在跑：8 个只挂着 `sleep infinity` 的占位容器（`npu-eval`、
  `flagos-op-ascend-daizijian`、`temp-cp-npu012345`、`adrec3-acc` / `adrec3-run` / `adrec3-new` /
  `adrec3-new2`、`fs-acc`），另有 6 个 `adrec3-npu1-11-*` 交互式容器（`docker run -it --rm` 起的，各有一个
  `/bin/bash`；`AutoRemove=true`，一停就被 docker 自动删除，无法恢复）。

当时守的规矩：临时停掉占位容器来腾机器的前提是「npu-smi 全局零进程，且在跑进程全部是 `sleep infinity`
占位」；有那 6 个交互式容器在，前提不成立。所以没有停任何容器，也没有放宽门禁与他人共卡。

22:23 再开工时负责人已清掉这 14 个容器并授权直接真跑。8 个占位容器是 `docker stop`（未 rm），名字与完整 id
记在 `/tmp/xliu969-e2e-r4/restore-list.tsv`；`run.sh` 返回后由 `/tmp/xliu969-e2e-r4/restore8.sh` 逐个
「按名字查 → id 与清单一致才 `docker start`」恢复，`restore.log` 记 8/8 running、id 匹配。那 6 个
`AutoRemove=true` 的交互式容器已永久删除，无法恢复，也不需要恢复。

以后复跑若机器上有占位容器，走同一套流程：先核对「npu-smi 全局零进程 + 在跑进程全部是 `sleep infinity`」
两条都成立 → 记下名字与完整 id → `docker stop` → 跑 `run.sh` → EXIT trap 里按 id `docker start` 恢复，另挂
一个到点兜底恢复的看门狗。只 stop 不 rm；`AutoRemove=true` 的容器不碰。上一轮的脚本还留在 910c-11
`/tmp/xliu969-e2e-r3-protocol_four_conditions.sh`（临时目录，被清了就按这里的描述重写）。

## 4. 两条 chat 回答为什么跑题，以及判据口径的决定

**现象。** 2026-12-10 22:31 真跑：9 项里 8 项 true，只有 `request_content_sane: false`。逐条看，是
`chat1`（问日本首都，期望含 `tokyo`）把问题原样复述了一遍，`chat2`（问 2 + 3，期望含 `5`）回答成同一个
token 重复 8 次。两条请求本身都是 HTTP 200、`completion_tokens` 16、`finish_reason: length`。带内容期望的
两条 completions 请求（`c1` / `c1b`，期望含 Paris）是命中的。

**排查。** 测试模型 `Qwen2.5-1.5B` 是 base 模型，不是 Instruct。同一天用 HF transformers 在纯 CPU 上
（float32、贪心解码）跑同一份权重、同一批请求体——与 vLLM / NPU / FlagMemory connector 完全独立，chat 请求
按模型自带的 `chat_template` 渲染：

- `chat1` / `chat2` 的输出与真机 vLLM 的输出**逐字相同**；
- `c1` / `c1b` / `long-a` / `long-b` 也逐字相同；`c2` 的开头一致（对照脚本设了 `min_new_tokens=max_tokens`，
  没有在 EOS 处停，所以比真机多出几个 token）。

所以回答跑题是这个模型在 chat 模板下的固有行为，与 FlagMemory 的 connector / vLLM / NPU 无关。`content_ok`
量的是「模型会不会答题」，不是「接了 connector 的这条服务路径对不对」。对照脚本与输出留在 910c-11
`/tmp/xliu969-e2e-r4/`（`cpu_ref.py`、`cpu-ref-fp32.log`、`cpu-ref-out/cpu_ref.json`；临时目录，不进仓）。

**决定（负责人）。** 910C 这边的 `request_content_sane` 对齐 PTG_1 已通过样例的口径：判据本身不再要求回答
命中 `expect_contains`，只要求每条请求 HTTP 200、`ok`（无 error）、`finish_reason` 合法、`completion_tokens`>0。
PTG_1 的 `e2e-vllm-kv-offload-ppu-ptg1`（分支 `xliu969/e2e-vllm-kv-offload-ppu-ptg1-20261208`，
`scripts/request.py`）断言的正是：HTTP 200、输出非空、`finish_reason in ("length", "stop")`、
`completion_tokens > 0`。

**改动范围：只放宽通过条件，不删测试覆盖。**

- 改的是判据的计算（[`scripts/make_summary.py`](scripts/make_summary.py) 的 `request_sane`）：`content_ok`
  继续算、继续记，只是不再参与 `request_content_sane` 和 `result` 的真假判断。
- 两条 chat 请求仍然发送，同样判 HTTP 200 / `finish_reason` / `completion_tokens`。这一点比 PTG_1 的覆盖
  更全——它只发一条 `/v1/completions`。
- `scripts/requests/expectations.json` 没动；`summary.json` 的 `requests[].expect_contains` / `content_ok`
  照实记录，未命中就是 `false`。
- `finish_reason` 的合法值取 `stop` 与 `length`，与 PTG_1 同一集合；`abort` / `cancel` / `error` 不算合法。
- 随同一并同步：`run.sh` 头注的【判据】和第 4 步的一行提示文字（执行逻辑没动）；离线自测加 5 项检查点 4
  的正反向用例。

## 5. evidence 的离线重算

`scripts/make_summary.py` 只读日志目录里的文件（`facts.tsv`、`run.log`、`container/*.log`、`requests.log`、
`w2_marker_*.txt`、`docker-ps-after.txt`、`die-table-after.txt`），不执行 docker / npu-smi。所以判据改了以后
不需要重新占卡，对 22:31 那次的完整日志目录重跑一遍即可（与 `run.sh` 收尾里调用它的命令行相同）：

```bash
python3 dev/memory/cases/e2e-vllm-kv-offload-ascend/scripts/make_summary.py \
  /tmp/e2e-vllm-kv-offload-ascend-20261210-223119 \
  dev/memory/cases/e2e-vllm-kv-offload-ascend/evidence/summary.json \
  dev/memory/cases/e2e-vllm-kv-offload-ascend/evidence/checkpoint-excerpt.txt
```

2026-12-12 10:36 在 910c-11 上执行，核对结果：

- 现行脚本：`RESULT PASS`。
- `007f39b` 的脚本对同一份日志：`RESULT FAIL`，唯一为 false 的判据是 `request_content_sane`。
- 新 `summary.json` 与 22:33 现场生成的那份逐字段比对，只有三处不同：`result`（`FAIL` → `PASS`）、
  `criteria.request_content_sane`（`false` → `true`）、`scope_note`（补了请求腿口径的说明）。每条请求的
  `expect_contains` / `content_ok` 原样未动。
- `summary.json` 的 `runtime_team.head` 记的是真跑时仓的提交 `007f39b`，这是事实记录，没有改。截选文件头的
  生成时间是重算时间（2026-12-12T10:36:11+08:00）；`executed_at` / `finished_at` 是真跑时间。
- 日志目录全程只读：重算前后 42 个文件的 sha256 一致。
- 这一步没有起容器、没有占 die、没有执行 docker / npu-smi 命令。同日的离线自测在 PATH 最前放了拒绝执行的
  守卫垫片，守卫日志为空。

## 6. 顺带发现（不属本样例范围，均未处理）

1. **RUNBOOK §3 的启动命令缺 `kv_role`**，vLLM 0.20.2 的 `KVTransferConfig` 校验直接拒绝，照抄原文起不来服务。
2. **RUNBOOK §4 检查点 1/2 的两行在真实 `vllm serve` 下默认不可见**：connector 的 logger 名不在 `vllm.*`
   树下，有效级别被根 logger 的 WARNING 压住。按文档「看启动日志确认」这一步，不抬日志级别是看不到的。
3. **`npu-smi` 芯片行是 3 个单元格**（AICore、Memory、HBM 并在同一格），不是看表头以为的 4 格。
   `dev/memory/npu-who.sh` 从这一格里取 HBM 已用值时取错了 token，输出里 HBM 列显示 `0/65536`，
   而实测每张 die 已用约 26 GB。本样例的解析（`scripts/npu_smi_die_table.awk`）按行尾取，两种版式都兼容。
4. 本机同时存在多个映射了 Ascend 设备的容器（2026-12-10 21:17 实测 14 个带卡容器），与 env/v1 compose 头注
   「第二个带卡容器一律 EBUSY」的说法不一致。只记录，没有排查。
5. 本机没有 docker0 网桥，容器走默认 bridge 网络起不来（`could not find bridge docker0`），只能用
   host 网络或 `--network none`。env/v1 的 compose 文件用的是 host 网络，不受影响。
6. Python 模块路径 `flagmemory.tiering.offload.npu` 与目录路径 `flagmemory/tiering/offload/npu` 是
   两回事；本目录的脚本曾把前者当后者去拼 RUNBOOK 的位置，是离线自测的「只预检」模式把它查出来的。
