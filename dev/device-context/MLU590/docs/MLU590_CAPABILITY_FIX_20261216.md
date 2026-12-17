# MLU590 · B/C 五能力键真机复测 → 声明落定 + 全套回归（2026-12-16，第三十六轮）

> 背景：冻结文档 `../docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§六 第 1 件**（「寒武纪 MLU590 内存句柄能力：**确认不具备** 还是 **未验证**」）卡在「须真机复测」；
> 12-16 `Mlu-1`（`10.1.1.21`）/ `Mlu-2`（`10.1.1.22`）SSH **恢复**（上轮两次 `Connection refused`）⇒ 本轮上真机取数、落声明、按 device-context 职责把全套判据复跑一遍。
> ⚠️ 与上轮的区分：上轮挂账的是**壁仞 `Biren-1`**（`123.159.196.74:38022`，仍 `Connection refused`，未动）；本轮结的是 **MLU590**。
>
> 机器：`tza-0a06-ai01-em9`（`Mlu-1`，宿主观角 `/srv/hliu553` ↔ 容器 `/work`）
> 容器：`dc-mlu590-hliu553`（`/flagos/bin/python3` · **torch 2.7.1+cpu / torch_mlu 1.29.2+torch2.7.1** · 8 卡 MLU590-M9 96 GB）
> 选卡：`MLU_VISIBLE_DEVICES=6`（17:45 实测卡 0–5 有他人作业、卡 6/7 空闲）
> 入口：`../probes/run_mlu590_capability_fix_20261216.sh`（`RUNID=capfix3126b`，12 段）
> 证据：`../probes/capability_recheck_20261216_out/`（`MANIFEST.md`）
>
> 🔁 **后续（2026-12-17 第三十七轮）**：本报告 **§6「本轮未做 / 边界」三项已由收口轮结案** —— 两腿 `VERDICT: LEGPARITY_PASS` 9/0（推理 13/13 ×2 · 训练 50 步 6/6 ×2 · loss `15.4498→11.1479` · 区分度 `0.6391`）· 双卡流语义 `S13=[2.0, 3.0]`（首次真跑）· 服务化 `SERVE_STANDARD_PASS (ready=1 smoke=1)` + 消费方腿 `SERVE_LEG_PASS 10/10`（区分度 `0.4091`），见 `MLU590_CLOSEOUT_20261217.md` §0–§6 · 证据 `../probes/closeout_20261217_out/MANIFEST.md`。本报告正文（含 §6 的 12-16 时点陈述）**不改写**。

## 0 结论（一行）

| 五能力键 | 真机定性 | 落地 |
|---|---|---|
| `memory_alloc` | **具备**（厂商缓存分配器原语可用） | **已声明 + 已实现**（`_alloc_raw` / `_free_raw`） |
| `memory_alloc_stat` | **具备**（`torch.mlu.memory_allocated(ordinal)` 可读） | **已声明**（`memory_stats()` 增 `allocated_mb`） |
| `record_stream` | **具备**（原生路径，`degradations` 0→0） | **已声明** |
| `context_lifecycle` | **确认不具备**（三类扫描无任何上下文 API） | **如实不声明**（`supports()`=False ⇒ 调用抛 `NotImplementedError`） |
| `context_query` | **确认不具备**（同上） | **如实不声明**（`context_query()` 返回固定 6 键 `queryable=False` + 原因） |

| 项 | 结果 |
|---|---|
| 单入口全量（12 段） | **逐段 rc=0 全 PASS**（`c01` + `c02` + `s01`–`s07` + `s11`–`s13`） |
| 能力矩阵探针（子项 C1–C7） | **`MLU_CAPABILITY_MATRIX_PASS: 7/7`** |
| 与 11-03 基线对照 | 离线 **103→113/0/0**、审计 **63/0/15→68/0/10**、s02/s03/s04/s05/s06/s11/s12 **逐字相同** ⇒ **零回归**（增量全为声明后新激活的条件判据） |

## 1 真机取数（C1–C7 原文读数）

| 子项 | 判据 | 读数 | 结果 |
|---|---|---|---|
| C1 | 已声明集合 == 期望 3 键 | `['memory_alloc', 'memory_alloc_stat', 'record_stream']` | ✅ |
| C2 | 厂商原语真分配 8 MiB 且释放回基线 | `memory_allocated` **512 → 8389120 → 512**（Δ=8388608，`ptr_type=int`） | ✅ |
| C3 | `memory_stats` 四键 + 与 `mem_get_info` 同源 | `{'total_mb': 97060, 'used_mb': 96, 'free_mb': 96964, 'allocated_mb': 0}` · `mem_get_info=(101674123264, 101774786560)` · 声明 `memory_alloc_stat=True` | ✅ |
| C4 | 统一 API 成对：句柄数 / 显存 / 扩展键 / 无厂商指针 | 句柄数 **0→1→0**、`memory_allocated` **512→8389120→512**、扩展键 `{'usage_label': 5, 'owning_stream': 3}`、句柄键 `['backend','handle_id','kind','ordinal','owning_stream','size_bytes','usage_label']`（**不含 ptr/native**） | ✅ |
| C5 | 负向 4 例全 `ValueError` | `{'double_free':'ValueError','alloc_zero':'ValueError','alloc_negative':'ValueError','free_unknown':'ValueError'}` | ✅ |
| C6 | `record_stream` 走原生路径（无退化） | `degradations 0→0`、`supports=True` | ✅ |
| C7 | 两个上下文键如实缺失 | `supports_context_lifecycle=False` / `supports_context_query=False`；`context_query={'queryable': False, 'present': None, 'ordinal': None, 'flags': None, 'managed_by': None, 'reason': "后端 'cambricon' 未声明能力 'context_query'（该栈无上下文只读查询入口）"}`；`context_create/count/destroy` 均 `NotImplementedError` | ✅ |

### 1.1 「确认不具备」的三类证据（不是"未验证"）

| # | 扫描对象 | 证据 |
|---|---|---|
| ① | `/usr/local/neuware/include/cnrt.h`（存在） | 含 `Ctx`/`Context` 的 token 仅 **3 个**：`cnrtAttrIpcResourcePerCtx`、`cnrtAttrMultiCtxNotifierWaitSupported`、`cnrtErrorNoCnrtContext`（错误码，**不是函数**）⇒ **`cnrt*Context*` 函数零个**；同头文件里的内存侧函数是 `cnrtMalloc/cnrtFree/cnrtMemAllocAsync/cnrtMemFreeAsync/cnrtMemGetInfo/cnrtMemPoolCreate/cnrtMemPoolDestroy` |
| ② | `nm -D --defined-only /usr/local/neuware/lib64/libcnrt.so.7.4.0`（存在） | 导出 **177** 个符号，`grep -iE "Ctx|Context|Primary"` **零命中**（`libcnrt_scan.ctx = []`） |
| ③ | `torch.mlu` / `torch_mlu` python 面 | `torch.mlu` 里含 context 的属性只有 `StreamContext`、`MemPoolContext`（**with 块管理器**，不是设备上下文）与 `contextmanager` 自身；`torch.mlu` 的内存侧属性 = `caching_allocator_alloc` / `caching_allocator_delete` / `max_memory_allocated` / `mem_get_info` / `memory_allocated` / `memory_reserved`；`torch_mlu` 包内定义 context 函数的文件 **0 个** |

> 与另两家的形态差异（同口径三键对照）：910C「能管」（`context_create/destroy`）、P800「只能观测」；
> **MLU590 连观测口都没有** ⇒ 如实两键都不声明，上层据 `supports('context_query')` / `queryable=False` 走无上下文分支。
> ⚠️ 命名坑：`torch.mlu` **没有** `caching_allocator_free`（`hasattr=False`，与 P800 同形）⇒ 释放原语名是 **`caching_allocator_delete`**，勿按 CUDA 习惯猜名。

## 2 本轮落地（改了什么）

| 文件 | 改动 |
|---|---|
| `../prototype/runtime/backends/cambricon/backend.py` | ① `_capabilities` **+3 键**（`memory_alloc` / `memory_alloc_stat` / `record_stream`），两上下文键**保持不声明**并写明三类证据；② `memory_stats(ordinal)` 返回后追加 `allocated_mb = torch.mlu.memory_allocated(ordinal)/1024/1024`（取不到**省略**该键，不填 0 冒充），docstring 由「⚠️ 未实测」改为实测口径（`mem_get_info(0)` 命中路径①）；③ 新增 `_alloc_raw(size_bytes, ordinal)`（`caching_allocator_alloc(size, device=ordinal)`，切换设备后 `finally` 复原）与 `_free_raw(ptr, handle)`（`caching_allocator_delete`）；④ `known_issues` 增 **`MLU-NO-CONTEXT-API`**（severity=info，结构性边界非缺陷）；⑤ `info()["verified_on_device"]` +4 条 |
| `../prototype/probes/probe_capability_matrix_cambricon.py`（新） | 能力矩阵探针：C1–C7 七子项 + `scan_vendor_stack()`（头文件 token 统计 / `nm` 导出符号 / `torch.mlu` 属性 / 包内文件）→ 写 `capability_matrix.json` |
| `../probes/run_mlu590_capability_fix_20261216.sh`（新） | 单入口 12 段（`c01` 能力矩阵 · `c02` 契约探针 · `s01` 离线 · `s02` 对称性 · `s03` smoke · `s04` conf13 · `s05` confinfer6 · `s06` 不变式 · `s07` 流语义 · `s11` 图捕获 · `s12` 配额 · `s13` 审计），`bash -n` 通过 |

## 3 12 段判据与 11-03 基线对照

| 段 | 本轮（`capfix3126b`） | 11-03 基线（`run1103b`） | 判定 |
|---|---|---|---|
| `c01` 能力矩阵 | **`MLU_CAPABILITY_MATRIX_PASS` 7/7** | 无此段（本轮新写） | ✅ 新增 |
| `c02` `probe_bc_contract` | **`PASS: true`**（m1 能力=true / m2 record_stream=true / c1–c4 按"未声明"跳过） | 无此段 | ✅ 新增 |
| `s01` 离线契约自检 | **113 通过 / 0 失败 / 0 跳过** | 103 / 0 / 0 | ✅ **+10**（下面逐条） |
| `s02` 跨后端对称性 | 7 / 0 | 7 / 0 | ✅ 逐字相同 |
| `s03` 真机 smoke | 46 / 0 | 46 / 0 | ✅ 逐字相同 |
| `s04` conformance 13 例 | `CONFORMANCE_PASS`（13/13） | `CONFORMANCE_PASS` | ✅ |
| `s05` conformance 推理 6 例 | `CONFORMANCE_PASS`（6/6） | `CONFORMANCE_PASS` | ✅ |
| `s06` 契约不变式 I1–I4 | `CONTRACT_INVARIANTS_PASS`（4/4） | `CONTRACT_INVARIANTS_PASS` | ✅ |
| `s07` 流语义全量 | **`STREAM_SEMANTICS_PASS` 8/8** | 无此段（本轮新加） | ✅ 新增（S8 跨流复用 **10.0000**、S11 **6.0000**、S12 优先级 `(7, 0)`） |
| `s11` 图捕获 | `GRAPH_CAPTURE_PASS` 4/4 | 4/4 | ✅ |
| `s12` 流配额 | `STREAM_QUOTA_PASS` 3/3 | 3/3 | ✅ |
| `s13` 职责响应审计 | **`DUTY_RESPONSE_PASS` OK 68 / FAIL 0 / SKIP 10（共 78）** | 63 / 0 / 15 | ✅ **+5**（SKIP 转真跑） |

### 3.1 离线 103 → 113 的 +10 是什么

全部为「声明能力后新激活的条件判据」，与数值路径无关：`allocate` 句柄公共字段且不含厂商指针（1）· `allocate` ⇒ 在世句柄数 +1（2）· `free` ⇒ 回落（3）· 二次释放必 `ValueError`（4）· 未见过的句柄必 `ValueError`（5）· `allocate(0)` / `allocate(-1)` / `allocate('1024')` ⇒ `ValueError`（6–8）· 声明 `memory_alloc_stat` ⇒ `memory_stats` 必须给出 `allocated_mb`（9）· 声明 `record_stream` ⇒ 能力位为真（10）；同时**作废 1 条**已被声明的旧条件判据「未声明 `memory_alloc` ⇒ 必须抛 `NotImplementedError`」（净 **+10**，11 增 − 1 废）。另 4 条同位置文本更新：`memory_stats` 三行读数带上 `allocated_mb`、`I1` 覆盖 **11/17 → 13/17** 能力入口、`I3` 从「不适用」转**真跑**（二次释放 → `ValueError` ✓）、`I4` 增「声明 `record_stream` ⇒ 原生路径零退化」；`known_issues` 结构检查 **5 → 6 条**（已含 `MLU-NO-CONTEXT-API`）。

### 3.2 审计 63/0/15 → 68/0/10 的 +5 与余下 10 项 SKIP

- **+5（SKIP → OK，全是内存句柄面）**：`H2`（`allocate` 非正整数 ⇒ `ValueError`）· `H3`（二次释放）· `H4`（非本层句柄/裸指针）· `H5`（`memory_handle_count()` 与分配/释放联动）· `J3`（契约不变式的失效受管：二次释放/二次销毁/跨种类误用/销毁后用其流）。
- **余下 10 项 SKIP（逐条归属，无一为本轮新缺）**：
  - 上下文 5 项（`I2` / `I3` / `I4` / `I5` / `I10`）—— `context_lifecycle` 如实不声明，属**永久不适用**；
  - 流优先级 3 项（`K2`「未声明 `stream_priority` ⇒ 范围如实 None」/`K3`「未声明 `stream_priority_control`」/`K8`「单点区间才适用」）—— 本家**反倒三键全声明**且区间非单点 `(7, 0)` ⇒ 判据文本按既有约定 SKIP（非缺能力）；
  - `D5`（L1–L4 处置映射表格式）· `F1`（错误隔离分层）—— 11-03 即 SKIP，本轮未变（厂商错误码不透出数字码，`error_map` 如实不声明）。

## 4 环境与现场事实

| 项 | 事实 |
|---|---|
| 选卡 | 17:45 `cnmon`：卡 0–5 有他人作业（**卡 2/3 100% util**、卡 1 3.8 GiB、卡 4/5 288 MiB），**卡 6 / 7 空闲（0 MiB / 0%）** ⇒ 用卡 6（`MLU_VISIBLE_DEVICES=6` ⇒ 容器内设备 0） |
| 跑完复核 | 17:56 复测：卡 6/7 仍 **0 MiB / 0%**、无进程；容器内我方 `probe_/acceptance/smoke` 进程 0 条 ⇒ 卡已释放 |
| 代码副本 | 本轮新建 `/srv/hliu553/dc_cap_20261216`（容器 `/work/dc_cap_20261216`）；**未动** 11-03 归档副本 `dc_rerun_20261027`（保证 11-03 复现路径可重放） |
| 脚本一处自纠 | 首版把代码副本根写成证据根（`$CB/dev/device-context/prototype`）⇒ 12 段全 `rc=1` 且日志只有 `No such file or directory`（`RUNID=capfix3126` 失败轮，宿主同名目录保留作反证）；改为 `CP=/work/dc_cap_20261216` 后 `RUNID=capfix3126b` 全通 |
| `console.log` 未落盘 | 外层 `ssh` 在脚本写完后被信号杀（返回 143），**不是实验失败**：证据以 `summary.tsv` + 各段日志为准（逐段 rc 与 verdict 均已落盘） |
| torch 版本 | `torch 2.7.1+cpu` / `torch_mlu 1.29.2+torch2.7.1`，容器内 `device_count=1`（卡 6 映射后单可见卡） |

## 5 冻结文档第 1 件的落定口径（给池侧）

- **不再是「未验证」**：`Mlu-1`/`Mlu-2` 于 12-16 恢复连通并完成真机复测。
- **内存句柄面 = 已具备**：`memory_alloc` / `memory_alloc_stat` / `record_stream` 三键已声明并实测（底座 = `torch.mlu` 缓存分配器原语；句柄内**不含**厂商指针，成对释放、重复释放 `ValueError` 由统一层登记表拦截）⇒ 池侧**无需**为 MLU590 写死"永久降级路径"。
- **上下文面 = 确认不具备**（永久）：`context_lifecycle` / `context_query` 三类证据俱在（§1.1）⇒ 该家按「无上下文」写死。
- 由此冻结文档 §六 **两件均已落定**（第 2 件在第三十四轮）。回执原文见 `../docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` §六。

## 6 本轮未做 / 边界

- **未重跑**训练腿 50 步与推理腿、服务化：本轮只改 `cambricon` 后端内存句柄面（共享层未动），且 vLLM 服务化容器 `dc-mlu590-vllm-hliu553` 已退出 6 周；如需端到端数值回归须另起一轮。
- `s07` 的 `S13`（多设备流绑定）按可见设备数 1 判「不适用」⇒ **多卡行为本轮未验证**（只放开卡 6）。
- 卡 6 之外未取数；设备间差异不在本轮判据内。
- 性能/吞吐不在本轮判据内（属性能域）。

## 7 证据

- 证据目录：`../probes/capability_recheck_20261216_out/`（`MANIFEST.md` 列全部 22 个证据文件）
- 关键文件：`summary.tsv`（12 段 rc+verdict）· `capability_matrix.json`（C1–C7 + `vendor_scan` 三类证据原文）· `c01_capability_matrix.log` · `c02_bc_contract.json` / `bc_contract.log` · `offline.log` · `duty.log` / `s13_duty.json` · `stream_sem.log` / `stream_semantics_full_result.json` · `s04_conf13.json` · `s05_confinfer6.json` · `s06_invariants.json` · `graph_capture_stream_result.json` · `stream_quota_result.json`
- 复跑入口：`../probes/run_mlu590_capability_fix_20261216.sh`（宿主 `Mlu-1` 上 `bash run_mlu590_capability_fix_20261216.sh`，可 `RUNID=` / `DEV=` / `ONLY=` 覆盖）

<!--
changelog
2026-12-16 新建（第 36 轮）：MLU590 能力键真机复测 + 声明落地 + 12 段回归。
-->
