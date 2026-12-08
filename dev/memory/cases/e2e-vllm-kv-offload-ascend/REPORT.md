# 验收样例 · e2e-vllm-kv-offload-ascend —— 真实 vLLM 服务 + FlagMemory npu KV 卸载 connector 端到端（昇腾 910C）

> 功能验收样例（形态：四件套 run.sh / env（直接引用现行环境目录）/ scripts / REPORT+evidence，
> 规范见 [`dev/images/CASE-TEMPLATE.md`](../../../images/CASE-TEMPLATE.md)「验收样例四件套」）。

## 结论（现状，2026-12-08）

**未执行到服务启动：`result: ERROR`，止于 run.sh 第 0 步前置核对——设备不空闲。**
2026-12-08 09:06–09:57 在 910c-11 多次复查（含 3 次 `run.sh` 真机执行），16 张 die 全部有进程占用，
且机器上有别人的带卡容器在跑。按「先确认没有别的带卡容器在跑、挑一张真正空闲的 die」的纪律，
`run.sh` 拒绝起环境，**全程没有起过任何带卡容器**。

所以「真实 vLLM 服务经这条 connector 加载、并对真实请求正常应答」这件事**尚未得到验证**——
不是测出了失败，是没跑到能判定的那一步。下表没有任何一行是执行过的结果。

| 判据 | 对应 RUNBOOK §4 | 结果 |
|---|---|---|
| `cp1_worker_registered`：worker 侧日志 `N unique GPU KV tensors, allocating M CPU blocks` | 检查点 1 | **未执行**（服务未启动） |
| `cp2_host_memory_mode_logged`：`host memory mode` | 检查点 2 | 未执行 |
| 池数字与「关 connector」基线一致 | 检查点 3 | 未执行（本样例设计上只记录、不下判定） |
| `request_completed` / `request_content_sane` | 检查点 4 | 未执行 |
| `env_up_strict` / `acl_init_probe` / `connector_import_probe` / `service_ready` / `teardown_clean` | — | 未执行 |

证据：[`evidence/summary.json`](evidence/summary.json)（机器可判，`result: ERROR`，判据全 `null`，
`gate` 节记录当时 16/16 die 被占、7 个带卡容器）、
[`evidence/checkpoint-excerpt.txt`](evidence/checkpoint-excerpt.txt)（门禁输出与收尾后机器状态）。
完整日志在 910c-11 `/tmp/e2e-vllm-kv-offload-ascend-20261208-095727/`（临时目录）。

## 卡在哪一步、为什么停在这

门禁两项都不满足（2026-12-08 09:57 实测，原文见证据截选）：

- **带卡容器 7 个在跑**，按 env/v1 compose 头注【设备纪律】（一机同时只一个带卡容器）即应停：
  - `npu-eval`（huyongquan，已运行 16 小时）映射 `/dev/davinci2`–`15`；
  - `flagos-op-ascend-daizijian`（daizijian，已运行 11 天）映射 `/dev/davinci0`–`1`；
  - `adrec3-acc` / `adrec3-run` / `adrec3-new` / `adrec3-new2` / `fs-acc`（jiangxuhui，已运行 3–6 天）
    没有显式映射设备，但以 `--privileged` 启动、可访问全部宿主设备，门禁同样计入。
  - 前两个合起来覆盖全部 16 张 die，没有任何一张满足「无其他容器映射」。
- **没有空闲 die**：16 张 die 各有一个 python 进程（PID 1509169–1509184，属主 jiangxuhui，裸机进程、
  不在容器里，启动于 2026-12-07 20:46:59），每张占 HBM 22.9–25.6 GB；启动命令是 2 节点 × 16 进程的
  torchrun（`flagscale/train/train_retrieval.py`，本机为 node-rank 0）。其运行目录对本人不可读，
  结束时间无法估计。

这些都不是本人的资源，任务也明确要求不与他人共卡，所以没有让位、没有动别人的容器和进程。
即使那个训练任务结束，只要上面两个映射了设备的容器还在，门禁仍然不会放行——**需要先与属主协调**。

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
  `--enable-prefix-caching --kv-transfer-config '{"kv_connector":"NpuSimpleCPUOffloadConnector","kv_connector_module_path":"flagmemory.tiering.offload.npu","kv_connector_extra_config":{"cpu_bytes_to_use":8589934592}}'`。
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

**已验证（都不需要占卡）**

1. **镜像内静态核查**（不带卡的短命容器，已删除）：vllm 0.20.2+empty / vllm-ascend 0.20.2rc1 /
   torch 2.10.0+cpu / torch_npu 2.10.0 / transformers 5.5.3 / Python 3.11.15，与 RUNBOOK §0 的定档一致；
   `flagmemory.tiering.offload.npu` 在镜像内可 import，导出 `NpuSimpleCPUOffloadConnector`；
   vLLM 工厂的 `kv_connector_module_path` 分支确实是 `importlib.import_module` + `getattr`，外部模块
   优先于内置注册表（读的是镜像内 `kv_connector/factory.py` 源码）。
2. **离线自测 `scripts/selftest_offline.sh`，29 项全部符合预期**（910c-11 宿主上用 PATH 垫片与 mock）：
   门禁 8 个场景（自动选 die / 指定被占 die / 指定空闲 die / die 越界 / 已有带卡容器 / 两者同时 /
   无空闲 die / 端口被占）；`launch_in_container.sh → 真实 serve_standard.sh`，截获它交给
   `vllm serve` 的 argv 共 16 项，`--kv-transfer-config` 后面那一个元素与 RUNBOOK §3 的 JSON **逐字相等**；
   请求腿对 mock 接口 7/7；汇总脚本在全通过与缺检查点 1 两种日志上分别判 `PASS` 与 `FAIL`。
3. **真机门禁**：`run.sh` 在被占机器上 3 次执行均 `overall: ERROR`、退出码 2、未起任何容器。

**未验证（必须占一张 die）**

- 第 1–6 步在真机上一步都没有执行过：`up.sh --strict` 起带卡容器、aclInit 探针（会不会撞
  RUNBOOK §0 坑② 的 507899 未知）、vLLM 是否接受这组参数并经工厂加载 connector、检查点 1/2 的
  日志行与 N、M 的实际数值、请求是否正常应答、收尾后 die 是否释放干净。
- 这部分代码只经过逐行阅读和上面的离线自测。**离线自测通过不等于本样例通过。**
- 复跑时可供对照的期望（推算，非实测）：Qwen2.5-1.5B 为 28 层，按 RUNBOOK「N=层数×2（k/v 分条）」
  应有 N=56；M 取决于 vllm-ascend 的 block size，不预设。

## 有没有踩到 RUNBOOK §5 翻车表里的坑、用了哪种绕过

- **翻车表五条一条都没遇到**——服务没有启动，还没走到能触发它们的阶段。也没有表外的新报错可报：
  这次没有得到任何 vLLM 侧的报错。
- **没有使用任何绕过写法**。具体没做的事：没有与他人共卡；没有停、没有动别人的容器和进程；
  没有放宽门禁；没有改 FlagMemory、vllm / vllm-ascend、环境目录的任何文件。
- RUNBOOK §0 坑② 给的修法是「同机已有带卡容器时，先起最小 aclInit 探针验证可初始化再正式跑」。
  它的前提是仍然起容器，与本次「先确认没有别的带卡容器在跑」的纪律冲突，**没有采用**。
  如果项目方决定在共卡条件下也可以测，那就是换一个前提的另一次实测，不是这一次。

## 收尾状态

- 全程未起过带卡容器；`docker ps -a` 里不存在本环境的容器 `flagrt-infer-v1-env-v1-910c`；无残留进程。
- 调试期间起过 3 个**不带卡**的短命容器（镜像静态核查 2 次、docker 管线核对 1 次），均已删除。
- FlagMemory 仓的文件未做任何修改（HEAD 仍是 `58e60a9`，已跟踪文件无未提交改动）。

## 复跑

```bash
# 机器空出来之后（仓根执行；从别的 worktree 运行时加 E2E_WORKSPACE_ROOT=<含 FlagMemory/ 的仓根>）
E2E_GATE_ONLY=1 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh   # 先预检，输出 gate: PASS 再继续
bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh                   # 全流程，末尾 overall: PASS / FAIL / ERROR
E2E_WAIT_IDLE_SECS=1800 bash dev/memory/cases/e2e-vllm-kv-offload-ascend/run.sh   # 设备不空闲时最多等 30 分钟，每 60s 重查
# 不占卡的自测
bash dev/memory/cases/e2e-vllm-kv-offload-ascend/scripts/selftest_offline.sh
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

1. **`npu-smi` 芯片行是 3 个单元格**（AICore、Memory、HBM 并在同一格），不是看表头以为的 4 格。
   `dev/memory/npu-who.sh` 从这一格里取 HBM 已用值时取错了 token，输出里 HBM 列显示 `0/65536`，
   而实测每张 die 已用约 26 GB。本样例的解析（`scripts/npu_smi_die_table.awk`）按行尾取，两种版式都兼容。
2. 本机同时存在两个映射了 Ascend 设备的容器（davinci0–1 与 davinci2–15），与 env/v1 compose 头注
   「第二个带卡容器一律 EBUSY」的说法不一致。只记录，没有排查。
3. Python 模块路径 `flagmemory.tiering.offload.npu` 与目录路径 `flagmemory/tiering/offload/npu` 是
   两回事；本目录的脚本曾把前者当后者去拼 RUNBOOK 的位置，是离线自测的「只预检」模式把它查出来的。
