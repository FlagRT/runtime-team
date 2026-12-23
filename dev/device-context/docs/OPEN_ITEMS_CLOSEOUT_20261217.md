# 跨方向挂账收尾（2026-12-17）—— memory 侧挂账与推迟未完成项逐条回填（除壁仞 A5）

> 触发：用户 2026-12-17：「把除了 biren 之外的、其他方向给我们的、在寒武纪上以及其他芯片关于设备上下文的适配修改意见，全部进行收尾」。
> 挂账来源：`memory方向挂账与推迟未完成项_20261216.md`（2026-12-16 核对稿；A1–A6 = memory 方向挂在我方，B1–B5 = 我方看板 / 交付自身挂账）；口径参照 `dev/memory/STATUS.md`（`origin/dev-1.0 @ 741643a`，2026-12-16）。
> 本文件只写**实测到的事实与产物路径**；未做 / 需他方动作的如实写。
> 基准：`dev/device-context/` 相对路径，本文件位于 `docs/`。

## 0 结论一行

**除壁仞 A5（`Biren-1` 仍 `Connection refused`，按本轮指令排除）外，A1–A4、A6 与 B1–B2、B5（首轮下游反馈收档）全部收口；B3（910C 框架格固化）/ B4（v0.5.0 双份收口）/ B5 的「全组联合 demo 合稿」三项不属本方向单方可结，已写明责任方与当前状态。**

## 1 A 类（memory 侧挂在我方）逐条

| 项 | 事项 | 2026-12-17 状态 | 证据 / 说明 |
|---|---|---|---|
| A1 | 枚举登记 v2 转 `Accepted` | ✅ **已结**（2026-12-16） | `docs/HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml` L27 `status: Accepted`；规范名 `scratch`（`id=5`；`workspace` / `SCRATCH` 转别名）；id 0..5 不改；登记同批新增 `mlu590_usage_constraints` 节（见 §3.2）。落地提交 `a56758e`（12-16） |
| A2 | 两字段落地（`HANDLE_EXT_KEYS` + `allocate()` 扩签名纯透传） | ✅ **已结**（2026-12-16） | `prototype/runtime/__init__.py`：`allocate(size_bytes, ordinal=0, *, usage_label=0, owning_stream=0)` + `HANDLE_EXT_KEYS = ("usage_label","owning_stream")`（不并入 `MEMORY_HANDLE_KEYS`）；`duty_response_audit.py` 的 `PROMISED_UNIFIED_CONSTS` 同批纳入。判据 `prototype/probes/probe_handle_ext_keys.py` → **`HANDLE_EXT_PROBE_PASS 5/5`**（本地复跑 12-17 仍 5/5）；离线 5 后端通过（§4） |
| A3 | 寒武纪统一层能力声明更新 | ✅ **已结**（2026-12-16） | 真机卡 6 复测后 `prototype/runtime/backends/cambricon/backend.py` 声明 3 键（`memory_alloc` / `memory_alloc_stat` / `record_stream`）、`memory_stats` 增 `allocated_mb`、新增 `_alloc_raw`/`_free_raw`；`context_lifecycle` / `context_query` **确认不具备**（三类扫描证据）⇒ `known_issues` 增 `MLU-NO-CONTEXT-API`。报告 `MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md`；证据 `MLU590/probes/capability_recheck_20261216_out/`；12 段 rc=0、离线 113/0/0、审计 68/0/10。**三条使用约束随改判转记**见 §3.2（原清单 A3 末句要求） |
| A4 | 冻结文件出 v1.1 | ✅ **已出**（2026-12-17） | `docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` 追加 **§八 v1.1（2026-12-17）**：8.1 两件开放项落定表 / 8.2 枚举登记 v2 引用 / 8.3 MLU590 使用约束 / 8.4 §五 三个查询口答复；文件头加 v1.1 指针；v1 正文（§一–§七）**未改写** |
| A5 | 壁仞 BR_0 接入收尾（两腿 / 服务化 / 审计 78） | ⏸ **挂起（2026-12-21 用户口径：壁仞年底不要求接入，不再排期）**；未做（原：`Biren-1` 仍 `Connection refused`） | 已验证部分不变：离线 83/0/1 · conformance 13+6 · 多流 8/8 · 后端名 `sccl`（双卡 all_reduce PASS）。`serve_standard.sh` 仍无 `biren)` 分支；`BR0/README.md` 已加挂起横幅 |
| A6 | memory 矩阵链接口径复核（MLU 格链 `test_pool_realcard.py`） | ✅ **已复核、结论如下（§2）；改链接归 memory 侧** | 复核对象：`dev/memory/STATUS.md`（`origin/dev-1.0 @ 741643a`）矩阵「池本体」行寒武纪列 + `dev/memory/cases/pool-ascend910c/REPORT.md` 末条建议 |

## 2 A6 复核结论：memory 矩阵寒武纪池格链接口径

**被核的两处原文**

- `dev/memory/STATUS.md`（`origin/dev-1.0 @ 741643a`）矩阵「池本体（分级块池）」行**寒武纪 MLU 列**：
  「已验收（[池三生命周期真卡用例](https://github.com/FlagRT/FlagMemory/blob/dev-1.0/tests/pool/test_pool_realcard.py)；句柄能力已实测具备、统一层声明与接线待设备方向窗口，见 [接口冻结文件]…）」
- `dev/memory/cases/pool-ascend910c/REPORT.md`（2026-11-15）末条：
  「STATUS.md 矩阵昇腾池格锚的是 ascend-pool-lifecycle 证据（正式入口产物）；链接 test_pool_realcard.py 的是寒武纪 MLU 格（建议交 FM 线与设备方向复核该链接口径）」，并转述 FlagMemory `tests/README` 备注：**`test_pool_realcard.py` = 旧 CUDA 草稿、禁作昇腾结果**；该套件在 910C 上跑需置 `FLAGMEMORY_ENABLE_LEGACY_CUDA=I_ACCEPT_LEGACY_RISKS`（torch.cuda 兼容命名空间套件）。

**设备方向复核结论（2026-12-17）**

1. **该链接不能作为寒武纪「池三生命周期真卡用例」的证据锚**：按 memory 自己的转述，该文件是**旧 CUDA 草稿套件**（FlagMemory `tests/README` 备注禁作昇腾结果），且 11-15 的 11/11 通过是**910C** 上跑出来的，不是寒武纪真机产物；寒武纪 11-10 的真机取证在**《分层存储概念与设计基础》§十补记二**，不是该文件。
2. **也不属统一层口径**：统一层 MLU590 的内存句柄能力 2026-12-16 才落定声明（3 具备 / 2 确认不具备，见 `MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md`），此前「统一层声明待设备方向窗口」。
3. **建议（由 memory 方向改其矩阵一格，我方不改 `dev/memory/`）**：寒武纪池格证据锚改指《分层存储概念与设计基础》§十补记二（或加冻结文件 v1.1 §八 8.1 第 1 件回执作统一层口径指针）；若保留该链接，须在格内注明「**旧 CUDA 草稿套件、非寒武纪 / 非统一层验收口径**」。
4. **事实边界**：本方向**未直接读取 FlagMemory 仓 `tests/README` 原文**（仅据 memory 2026-11-15 报告的转述核对）；FM `tests/README` 过时备注由 FM 线自修。
5. 我方对应证据指针（可供 memory 侧链接）：`MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md` §0–§7 · `MLU590/probes/capability_recheck_20261216_out/MANIFEST.md`。

## 3 A 类补齐的两处（12-16 清单末句要求，本轮补上）

### 3.1 寒武纪三条使用约束转记（防池侧按 CUDA 语义外推）

来源 = memory 方向 2026-11-10 寒武纪真机取证（FlagMemory《分层存储概念与设计基础》§十补记二）——**外部依据**；本方向 2026-12-16 只复测能力键三件，**三条未复测**。

| # | 约束 | 对池 / 消费方的含义 |
|---|---|---|
| 1 | **IPC 只对裸驱动分配的内存有效**（`cnrtMalloc` 级） | 本层句柄来自 `caching_allocator_alloc`，不是裸驱动分配 ⇒ **不得拿本层句柄跨进程共享** |
| 2 | **跨进程不能用 fork，须 exec 新进程** | 需跨进程消费一律 exec |
| 3 | **自建 mempool 分配接口在现行驱动档位实测静默崩溃** | 本层不提供、也不接该路径 |

**载体（三处一致）**：`docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` §八 8.3 · `docs/HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml` `mlu590_usage_constraints` · `prototype/runtime/backends/cambricon/backend.py` `known_issues` 新条目 **`MLU-IPC-FORK-MEMPOOL-LIMITS`**（该条目使 MLU590 `known_issues` 由 6 条变 7 条；离线自检仍 113/0/0，条目结构检查 7 条通过）。

### 3.2 §五「三个查询口」答复（写入冻结文件 §八 8.4）

- ① 在世句柄数：对外公开口已有 = `runtime.memory_handle_count()`。
- ② 按用途标签聚合的已分配量：本层**不提供**（标签只透传 + 记账，不解释语义）⇒ 池侧自统计并标来源；若需本层提供属新增接口，走升 v2 变更条款。
- ③ 设备级三键查询代价：`runtime.memory_stats(ordinal)` **无缓存、每次实查**（各家直调 `mem_get_info` + `memory_allocated`）；⚠️ 本方向**未测单次时延量级**（未记录）⇒ 池若高频可自加缓存并注明「缓存读数、非实时」。

## 4 跨芯片共享层回归（本轮本地复跑，无设备）

12-16 共享层改动（`allocate` 扩签名 + `HANDLE_EXT_KEYS`）与 12-16/17 文档改动之后，**五个后端**本地离线契约自检与跨后端对称性自检全通过（本地命令：`python3 prototype/scripts/backend_offline_check.py --backend <name>` / `--all`）：

| 后端 | 离线自检（通过 / 失败 / 跳过） |
|---|---|
| ascend（910C） | **92 / 0 / 2** |
| kunlun（P800） | **114 / 0 / 1** |
| ppu | **118 / 0 / 1** |
| cambricon（MLU590） | **113 / 0 / 0** |
| biren（BR0） | **83 / 0 / 1** |
| 跨后端对称性（`--all`） | **7 / 0** |

⚠️ 边界同脚本自述：离线自检只证明实现逻辑与契约形态，不替代 conformance、不证明真机可用。真机侧 MLU590 12-16/12-17 已跑 12 段 + 收口 4 段全 PASS（见第三十六、三十七轮）；910C / P800 / PPU 本轮**未上机复跑**（共享层 12-16 改动只增键/扩缺省参数，离线形态已覆盖）。

## 5 B 类（我方看板 / 交付挂账）逐条

| 项 | 事项 | 2026-12-17 状态 | 说明 |
|---|---|---|---|
| B1 | 看板停在第三十三轮（11-11 后零推进） | ✅ **已刷新** | 12-16 第三十六轮（MLU590 能力键）+ 第三十七轮（MLU590 收口轮）+ 本轮第三十八轮（本文件）；STATUS / README / 实例看板已同步至 12-17 |
| B2 | PPU 两格仍 🟡 + 三入口不可达 | ✅ **已解**（2026-12-16） | PTG_1 已连通（`192.168.5.117`）；矩阵 **v0.12**：操作系统格 🟡→✅（宿主 `Alibaba Cloud Linux 3 (Soaring Falcon)` + v2 容器 `Ubuntu 24.04.2 LTS`）、替代库格 🟡→⚪（v2 镜像内无 FlagGems ⇒ 缺件）。**尚余 1 格 🟡 = PPU 框架格**，归因平台侧退出期 weakref UAF（本层已自保，材料 `PPU/docs/PPU_VENDOR_WEAKREF_ISSUE_20261026.md`）——非本层可闭 |
| B3 | 910C 框架格修复形态 = env 层挂载覆盖（`torch_npu 2.10.0.post7`），镜像内仍 `2.10.0` | ⏳ **已定性，固化待总组裁定** | 属基座镜像重修（总组裁定），非本方向动作；矩阵已写明「对外声明必须带『挂载覆盖』形态」（`docs/CHIP_COMPAT_MATRIX_20261104.md` §3.1c） |
| B4 | 自建仓双份过渡未收口 | ⏳ **Phase 1 已同步；Phase 2 待 v0.5.0** | `FlagRT/flagos-device-context`：12-16 已同步 `runtime/backends/cambricon/backend.py`（`582092e`）；12-17 再同步（`MLU-IPC-FORK-MEMPOOL-LIMITS` 那条）。Phase 2（删协作仓 `prototype/runtime/`、README 只推 pip）按 `docs/REPO_SPLIT_PLAN_20261103.md` 约定在 v0.5.0 做；**本轮未发 Release**（未改 tag） |
| B5 | 组件下游反馈收集 · 全组联合 demo 合稿 | ① 下游反馈：✅ **首轮已收档**（§6）② 联合 demo 合稿：⏳ **全组组织事项**，非本方向单独可结 | §6 汇总 memory / communication / framework-adapter / rag_ljy / performance 各方向已公开的反馈与处置；demo 合稿待全组排期 |

## 6 下游反馈首轮收档（B5-①）

| 方向 | 已收到的反馈 / 诉求 | 我方处置（含证据） |
|---|---|---|
| memory | ① 下游建议 #1–#4（`dev/memory/STATUS.md` 建议表）② 枚举 v2 五处修订无异议（2026-11-13）③ 三条 MLU590 使用约束（11-10 取证）④ 矩阵链接口径复核（11-15） | ① 已认领并落地背书（下方注 1）：`serve_standard.sh` embed 默认 `gmu=0.4`，`max_num_seqs` 默认**不传**，`enforce_eager` 默认 1 可 `EAGER=0`；② 12-16 转 `Accepted`；③ §3.1（v1.1 + yaml + known_issues）；④ §2 复核结论 |
| communication | 复用 `runtime.use/device_count/set_device/current/synchronize`；不新增设备后端/流登记表（`PARALLEL_MINIMAL_20261111.md` 等） | 接口面已覆盖，无待改；其消费文档自证通过 |
| framework-adapter | 下一步第 3 条：与 device-context 确认「模型身份 / 审核的稳定传递接口」 | ⚠️ **未收到具体提案**；统一层现无该字段（接口面只有 `info()` / `supports()` / `known_issues()` 等）。如需新增，按接口变更提案流程（我方接口文档 `prototype/docs/INTERFACE_CONTRACT_DC_20260908.md`）→ 记为「待对方提提案」，非我方单方动作 |
| rag_ljy | `device-context compatibility check`（2026-10-28）：7 项专项通过（实际 RAG/runtime/Ascend 代码 + 模拟厂商接口）；「无需变更」；RAG 读数唯一来源 = `runtime.memory_stats()` | 无需改动；其 tests 未跑真机（其自述） |
| performance | 汇总 device-context / communication / memory / 调度 / 监控证据（`performance/README.md` 第 5 条） | 本方向证据已按各轮报告与目录公开，无待我方动作 |

> 注 1（memory 建议的落地背书，2026-11-03 已完成，纠正旧表「排期中」口径）：四实例 `gmu` 外部采样与 A/B：**910C** 0.9→91.3%（59,811 MB）/ 0.4→43.4%（28,452 MB），吞吐 41.72 / 40.65 句/s（−2.6%，p50 同档），两臂区分度 0.4123 一致、消费方腿 10/10、**同卡共存 smoke 均 52 通过 / 0 失败**；**PPU** 90.0% / 40.0%；**MLU590** 89.4%（87,858 MiB）/ 40.0%（39,274 MiB）；**P800** 0.25→23%。证据 `910C/probes/gmu_ab_20261103_out/` · `PPU/probes/gmu_ab_20261103_out/` · `MLU590/probes/gmu_ab_20261103_out/` · `P800/probes/gmu_ab_20261103_out/`。⚠️ 残留 1 条（**2026-12-21 已补采**）：memory 建议 #3 的「`/metrics kv_cache_usage_perc`」—— P800 上 gmu 0.4 / 0.9 两臂 `curl /metrics` 均 `vllm:kv_cache_usage_perc{...} 0.0`（embedding pooling 形态不使用 KV 池；gmu 只影响 `num_gpu_blocks` 21609→49696），原始响应见 `P800/probes/kv_metrics_20261221_out/`，报告 `P800/docs/P800_T1RE_RERUN_AND_KV_METRICS_20261221.md` §4。

## 7 未结 / 边界（如实）

1. **A5 壁仞 BR_0**：⏸ **挂起（2026-12-21 用户口径：壁仞年底不要求接入）** —— 未做项（训练腿 / 推理腿 / 服务化 / 审计 78）**不再排期**；挂起前证据保留于 `BR0/`（离线 83/0/1 · conformance 13+6 · 多流 8/8 · 后端名 `sccl`），`BR0/README.md` 已加挂起横幅与状态更新。
2. **B3 910C 框架格固化**：待总组基座裁定（env 层挂载覆盖已在用，镜像内未固化）。
3. **B4 v0.5.0 双份收口**：待发版（Phase 2）。
4. **B5 全组联合 demo 合稿**：全组组织事项。
5. **memory 建议 #3 残留**：~~`/metrics kv_cache_usage_perc` 未采集~~ ✅ **2026-12-21 已采**：P800 卡 3 上两臂（gmu 0.4 / 0.9）均 `vllm:kv_cache_usage_perc 0.0`（pooling 形态不用 KV 池；`num_gpu_blocks` 21609 / 49696），原始响应 `P800/probes/kv_metrics_20261221_out/`、报告 `P800/docs/P800_T1RE_RERUN_AND_KV_METRICS_20261221.md`。
6. **A6 修复归 memory**：矩阵寒武纪格链接由 memory 方向改（我方未动 `dev/memory/`）。
7. **framework-adapter 接口诉求**：未收到提案。
8. 本轮本地离线复验只证明契约形态；910C / P800 / PPU **未上机**复跑（MLU590 已 12-16/17 真机全量）。**2026-12-21 补**：P800 已上机复跑（离线 114/0/1 · 不变式 4/4 · 审计 68/0/10 · 扩展键 5/5，`P800/docs/P800_T1RE_RERUN_AND_KV_METRICS_20261221.md`）；**910C 已上机复跑**（T4：离线 92/0/2 · smoke 52/0 · 不变式 4/4 `rc=0` · 审计 73/0/5 · 扩展键 5/5，`910C/probes/rerun_20261221_out/`）；PPU 仍未上机。
10. **910C 的 T2 / T3 / T6 未做（阻塞：镜像不在本机）**：910C 上 `docker images --no-trunc` 无 v4（`sha256:9d3b597d…`）/ v2（`sha256:69db39d9…`），只有 v3 血统 `e13a15d0d02b`；两镜像离线归档在构建机 `910c-11`（`npu1-11`，10.120.72.11）而本机无外网（harbor/github/hf-mirror 全 `http=000`）、也无该机 ssh 权限（`Permission denied`）。⇒ T2（v4 训练镜像功能用例）/T3（v2 推理镜像功能用例）/T6 FlagGems 复测待镜像分发到 910C 后补；T6 的「依据句已过期」已先改（矩阵 v0.13，状态 🟡 未改）。✅ **2026-12-23 完成**（镜像 09:55–09:57 从 `npu1-11` 直传取回，`PIPE_RC_SAVE=0 LOAD_RC=0`）：T2 v4 固化 0.4.0 真卡功能用例 **8 通过 / 0 失败**（rc=0）· T3 v2 同款 **8/0**（rc=0）· T6 v4 内 `flag_gems.enable()` 真实前向 OK（`1.812500` = vendor 同值）+ 逐算子 304 条 **PASS 228 / FAIL 0 / SKIP 76** ⇒ 矩阵 **v0.14** 910C 替代库格 **🟡→✅**。报告 `910C/docs/ASCEND_910C_BAKED_WHEEL_VERIFY_20261223.md`、证据 `910C/probes/baked_wheel_v4_v2_20261223_out/`。
9. **memory 两处过期表述知会（2026-12-21）**：已备一页消息 `docs/NOTICE_TO_MEMORY_20261221.md`（① L11「芯片覆盖 4/5（壁仞待接入）」→ 壁仞 12-21 挂起不要求；② L16「寒武纪…待其探测窗口／同窗口」→ 12-16 已结案）；待 memory 侧改文后在此追加「已改」回执。
