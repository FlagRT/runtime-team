# 接口冻结 v1 · 统一内存句柄与显存池界面

> **这是什么**：招标功能拆分表「统一内存句柄与显存池界面」交付条目的**联合冻结文件**——句柄定义、用途标签枚举、所有权 / 所属流 / 强持有生命周期 / 能力缺失返回语义。依据 ADR-0013 §3.4（登记处 = 指挥台仓 `flag_RT/decisions/` 同号文件；一句话 = 该接口由显存方向与设备方向联合冻结同一份文件，只冻接口、不合写实现）。
> **冻结状态**：v1 已冻结（2026-11-05）——池侧草案经用户与 device-context 负责人（刘鸿彬）同步，**双方无异议**。变更规则：只追加新版本（v2），既有语义不改写；用途标签枚举「可增不可改语义」。｜ **v1.1 追加（2026-12-17）：见 §八**（两开放项落定、枚举登记 v2 引用、MLU590 使用约束、§五 三查询口答复；v1 正文 §一–§七 **不改写**）。
> **归属**：本文件落 device-context 目录（接口面在统一后端接口侧更自然，池侧建议、对方认可）；显存方向的设计文档（FlagMemory `docs/design/`）与接口文档已改指本文件为准。
> **不是什么**：不是池的设计文档（在 FlagMemory `docs/design/`）；不要求 device-context 实现任何池行为——**标签只透传，语义由池解释**。

---

## 一、不变部分（沿用统一后端接口既有定义，一字不改）

| 项 | 内容 |
|---|---|
| 既有五公共字段 | 句柄号、种类、后端名、设备序号、字节数——含义不变 |
| 纪律一 | **厂商指针不进句柄**（否则「换芯片不改代码」被悄悄破坏） |
| 纪律二 | **成对释放；重复释放与非本层句柄必须报错**（统一层已用句柄登记表统一拦截，沿用、不重造第二套） |
| 纪律三 | **能力如实声明：未声明的能力被调用时报错，不得静默退化** |

## 二、新增字段一：用途标签

- **谁填**：申请方（谁申请谁打标）；**谁解释**：显存池；**device-context 只透传、不实现任何标签行为**。
- 枚举六类，**可增不可改语义**：

| 标签 | 含义 | 池的处理（解释侧，写明供核对） |
|---|---|---|
| 权重 | 模型参数，服务生命周期常驻 | 永不回收、不进复用池，只记账 |
| KV 缓存 | 推理上下文缓存 | 可复用、可分页、可降级主机侧（分层存储主对象） |
| 激活 | 前向/反向中间结果 | 短生命周期，优先复用（块复用主战场） |
| 通信缓冲 | 集合通信收发缓冲 | **不得被池回收**，只记账 |
| 临时工作区 | 算子工作空间 | 最优先回收 |
| 未声明 | 申请方没给 | 最保守：不回收、不复用 |

- **为什么必须在句柄上**：通信缓冲等由其他方向申请，池只有从句柄看到标签才知道「这块别动」——这是「通信缓冲与显存生命周期协同」条目的接口前提。

## 三、新增字段二：所属流（可选）

- 存**流标识**，不是流对象（避免生命周期纠缠）；缺省 = 默认流。
- 用途：流有序分配与回收屏障需要知道块当初在哪条流上分配（显存池「分级块池 + 流有序分配」交付的接口前提）。

## 四、写进使用约束的三条硬规则

> 注：`I-1` / `I-3` / `I-9` 为显存池组件内部不变量编号（命名空间 = 组件内部；唯一登记处 = FlagMemory `docs/design/显存池概念与设计基础.md` 第三节第 5 小节，不与总组编号体系撞号）。

1. **同一句柄在不同后端下的底座不同（昇腾 910C 接厂商裸分配原语 / 昆仑芯 P800 与平头哥 PPU 接框架缓存分配器 / 寒武纪 MLU590 未声明），任何消费方不得假设拿到的是裸内存**（`I-9`）。
2. **持有流必须强持有，禁止弱引用自动清理**——依据 device-direction 2026-11-03 四家矩阵：流 + 弱引用 + 被回收 = 进程退出期段错误，平头哥 PPU 与昇腾 910C 两家中招（`I-3`）。此条写在接口文件的使用约束里，不只在池代码内。
3. **所有权与生命周期语义**：成对申请 / 释放；重复、过期、跨池凭据由账本拦截，不依赖厂商报错（两家对二次释放行为相反——昇腾静默成功、昆仑芯如实报错，`I-1`）；池对登记的流强持有至池安全销毁。

## 五、池侧依赖的三个查询口（如已有，登记入口即可）

| # | 查询口 | 用途 | 现状 |
|---|---|---|---|
| 1 | 在世句柄数 | 泄漏判据入口（审计） | 统一层已有，请确认是对外公开口 |
| 2 | 按用途标签聚合的已分配量 | 预算仲裁（池侧不变量 `I-7`，登记处同上） | 待定归属：device-context 提供则复用；不提供则池内自统计并在 `query_budget` 标明来源（依赖第二节标签落地） |
| 3 | 设备级三键查询（总量/已用/空闲）的调用代价 | 池水位检查可能高频，需知是实查还是有缓存 | 请给量级说明；若实查且贵，池自加缓存 |

## 六、待 device-context 落定的两件事（冻结时仍开放，不阻塞 v1）

1. **寒武纪 MLU590 内存句柄能力状态**：「确认不具备」还是「未验证」——两者对池是两种写法（前者 = 该家永久走张量级降级路径并写死；后者 = 等补探测）。明确前池按降级路径处理该家。
2. **用途标签 + 所属流的落地形态**：加在句柄结构上、还是作为申请参数透传——实现细节归 device-context，本文件只锁语义。

> **落定回执（2026-12-16 追加记录，不改冻结语义、不改本文件 v1 正文）**
>
> - **第 2 件：已落定**。选「作为**申请参数**透传」：`allocate(size_bytes, ordinal=0, *, usage_label=0, owning_stream=0)`；两键**不并入** `MEMORY_HANDLE_KEYS`，单列 `HANDLE_EXT_KEYS = ("usage_label", "owning_stream")`；统一层对这两键**纯透传、不解释、不校验语义**，只做类型 + 值域校验（`usage_label ∈ [0,127]`、`owning_stream ∈ {-1} ∪ [0,+∞)`，bool 与越界一次报 `ValueError`）；句柄携回这两键供调用方回读。用途标签枚举登记 v2 同批由 `Proposed` 转 **`Accepted`**（规范名 **`scratch`**，`workspace` / `SCRATCH` 为别名，id 0..5 不改）。判据：`prototype/probes/probe_handle_ext_keys.py`（离线假后端，不挂设备）→ **`HANDLE_EXT_PROBE_PASS 5/5`**（常量导出且与 `MEMORY_HANDLE_KEYS` 不相交 / 缺省 0 / 透传一致 / 9 例越界与 bool 全部 `ValueError` / 判据失败后句柄数不泄漏）；审计脚本 `prototype/scripts/duty_response_audit.py` 同批把 `HANDLE_EXT_KEYS` 纳入 `PROMISED_UNIFIED_CONSTS`。
> - **第 1 件：已落定**（2026-12-16 晚，第三十六轮；同日上午因 `Mlu-1/2` SSH `Connection refused` 曾记「未验证」，当晚两机恢复连通后完成真机复测）。**MLU590 内存句柄能力** 真机（卡 6，`MLU_VISIBLE_DEVICES=6`，容器 `dc-mlu590-hliu553`，torch 2.7.1+cpu / torch_mlu 1.29.2+torch2.7.1）逐键定性：
>   - **具备并已声明 3 键**：`memory_alloc`（底座 `torch.mlu.caching_allocator_alloc(size, device=ordinal)` + **`caching_allocator_delete`**；实测 8 MiB：`memory_allocated` **512 → 8389120 → 512**；⚠️ 该家**无** `caching_allocator_free`，`hasattr=False`，与 P800 同形）、`memory_alloc_stat`（`torch.mlu.memory_allocated(ordinal)` ⇒ `memory_stats()["allocated_mb"]`，分配 8 MiB ⇒ 8、释放 ⇒ 0）、`record_stream`（`Tensor.record_stream(torch.mlu.Stream())` 原生路径、`degradations` **0→0**）。统一 API 成对判据：句柄数 **0→1→0**、句柄键 `['backend','handle_id','kind','ordinal','owning_stream','size_bytes','usage_label']`（**不含厂商指针**）、二次释放/未见过句柄/`allocate(0)`/`allocate(-1)`/`allocate('1024')` 全 `ValueError`。
>   - **确认不具备 2 键**（不是「未验证」，**永久写死**）：`context_lifecycle` / `context_query` —— 三类证据：① `/usr/local/neuware/include/cnrt.h` 含 Ctx/Context 的 token 仅 3 个（`cnrtAttrIpcResourcePerCtx`、`cnrtAttrMultiCtxNotifierWaitSupported`、错误码 `cnrtErrorNoCnrtContext`），**`cnrt*Context*` 函数零个**；② `nm -D --defined-only libcnrt.so.7.4.0` 导出 **177** 个符号，`grep -iE "Ctx|Context|Primary"` **零命中**；③ `torch.mlu` 只有 `StreamContext`/`MemPoolContext` 两个 with 块管理器（不是设备上下文），`torch_mlu` 包内 context 函数文件 0 个。⇒ `supports()` 为 False；`context_query()` 返回固定 6 键 `queryable=False` + 原因；`context_create/count/destroy` 抛 `NotImplementedError`。
>   - **池侧口径据此更新**：MLU590 的**内存句柄面不再走"永久降级"**（三键已声明，可走统一句柄路径）；**上下文面**按「无上下文」写死。⚠️ 本文件 **§四 第 1 条**里「寒武纪 MLU590 未声明」一句是 11-05 冻结时的事实，**冻结条文不改写**，事实更新以本回执为准（句柄三条纪律与「不得假设拿到裸内存」不变）。
>   - 判据与证据：`dev/device-context/MLU590/probes/capability_recheck_20261216_out/`（`capability_matrix.json` 含 `vendor_scan` 三类扫描原文 · `c01_capability_matrix.log` 七子项台账 · `summary.tsv` 12 段 rc+verdict · `MANIFEST.md`）；报告 `MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md`；后端实现 `prototype/runtime/backends/cambricon/backend.py`（`_capabilities` +3 键、`_alloc_raw`/`_free_raw`、`known_issues` 增 `MLU-NO-CONTEXT-API`）。同轮回升：离线自检 **113/0/0**（11-03 为 103/0/0）、审计 **68/0/10**（11-03 为 63/0/15）、12 段逐段 rc=0。

## 七、冻结判据回执

出口原文（总组任务 T-054，登记处 = 指挥台仓 `flag_RT/tasks/BOARD.md` 及同号任务卡，含义 = 显存池管理器 18 条交付）：「与设备方向双方认可同一份文件（句柄定义 + 用途标签枚举 + 所有权/所属流/强持有生命周期/能力缺失返回语义）；归属目录两方自定；只冻接口、不合写实现。」

达成情况（2026-11-05）：双方认可同一份文件 ✓（用户与刘鸿彬同步，无异议）；归属目录 ✓（本文件，device-context 侧）；只冻接口、不合写实现 ✓。原出口日 11-25，提前完成。

## 八、v1.1 追加（2026-12-17）

> 版本规则：v1 正文（§一–§七，2026-11-05 冻结）**一字不改**；本节为 v1.1 追加（只追加、不改写）。
> 追加内容：两件开放项落定、枚举登记 v2 引用、寒武纪 MLU590 使用约束、§五 三个查询口的答复。

### 8.1 两件开放项：均已落定

| 件 | 结论 | 依据（判据与证据） |
|---|---|---|
| 第 2 件 · 用途标签 + 所属流的落地形态 | **走申请参数透传**：`allocate(size_bytes, ordinal=0, *, usage_label=0, owning_stream=0)`；两键**不并入** `MEMORY_HANDLE_KEYS`，单列 `HANDLE_EXT_KEYS = ("usage_label", "owning_stream")`（五公共字段不变）；本层**纯透传、不解释、不校验枚举语义**，只校验 int 与登记值域（`usage_label ∈ [0,127]`、`owning_stream ∈ {-1} ∪ [0,+∞)`），越界/bool 一律 `ValueError` | `prototype/probes/probe_handle_ext_keys.py` → `HANDLE_EXT_PROBE_PASS 5/5`（P1–P5）；离线自检 **5 后端全通过**（ascend 92/0/2 · kunlun 114/0/1 · ppu 118/0/1 · cambricon 113/0/0 · biren 83/0/1；对称性 7/0，2026-12-17 本地 `--all` 复核）；`duty_response_audit` 的 `PROMISED_UNIFIED_CONSTS` 同批纳入 `HANDLE_EXT_KEYS`。落定回执见 §六 |
| 第 1 件 · 寒武纪 MLU590 内存句柄能力状态 | **已定性**：`memory_alloc` / `memory_alloc_stat` / `record_stream` **具备且已声明**；`context_lifecycle` / `context_query` **确认不具备**（不是「未验证」，永久写死）。⇒ 池侧：MLU590 内存句柄面**不再走「永久降级」**（可走统一内存句柄路径）；上下文面按「无上下文」写死 | 真机 `Mlu-1` 卡 6（2026-12-16，`MLU_VISIBLE_DEVICES=6`，容器 `dc-mlu590-hliu553`，torch 2.7.1+cpu / torch_mlu 1.29.2）：① `caching_allocator_alloc(size, device=ordinal)` + **`caching_allocator_delete`**（无 `caching_allocator_free`）；8 MiB：`memory_allocated` 512 → 8389120 → 512；② `memory_stats()["allocated_mb"]` = `memory_allocated(ordinal)`（分配 8 / 释放 0）；③ `Tensor.record_stream(torch.mlu.Stream())` 原生路径、`degradations` 0→0；④ 上下文三类扫描：`cnrt.h` 无 `cnrt*Context*` 函数（仅错误码 `cnrtErrorNoCnrtContext=632019`）、`nm -D libcnrt.so.7.4.0` 177 符号 `Ctx\|Context\|Primary` 零命中、`torch.mlu` 仅 `StreamContext`/`MemPoolContext` 两个 with 管理器。证据 `MLU590/probes/capability_recheck_20261216_out/`（`capability_matrix.json` + `c01_capability_matrix.log` 7/7 + 12 段 rc=0 `summary.tsv`）；报告 `MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md`；后端 `prototype/runtime/backends/cambricon/backend.py`（`_capabilities` +3 键、`_alloc_raw`/`_free_raw`、`known_issues` 增 `MLU-NO-CONTEXT-API`） |

### 8.2 引用：用途标签枚举登记 v2（Accepted）

- 登记文件：`docs/HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml`，`status: Accepted`（2026-12-16 写入；memory 侧 2026-11-13 回复无异议）。
- 规范名：`id=5` → key **`scratch`**；`workspace` / `SCRATCH` 转别名；id 0..5 集合不改。
- 两字段落点与值域校验见 8.1 第 2 件；`owning_stream` 的标识分配主体 = **申请方（池）**，本层不建流 ID 登记表、不校验与任何真实流的对应关系。

### 8.3 寒武纪 MLU590 使用约束（随改判转记；防按 CUDA 语义外推）

> 来源 = memory 方向 2026-11-10 寒武纪真机取证（FlagMemory《分层存储概念与设计基础》§十补记二）——**外部依据**；本方向 2026-12-16 只复测能力键三件，**三条约束未复测**。同文转记于枚举登记 yaml 的 `mlu590_usage_constraints` 与 `cambricon/backend.py` 的 `known_issues` 条目 `MLU-IPC-FORK-MEMPOOL-LIMITS`（2026-12-17）。

1. **IPC 只对裸驱动分配的内存有效**（`cnrtMalloc` 级）；本层内存句柄来自 `caching_allocator_alloc`，**不是**裸驱动分配 ⇒ 不得拿本层句柄跨进程共享。
2. **跨进程不能用 fork，须 exec 新进程。**
3. **自建 mempool 分配接口在现行驱动档位实测静默崩溃**；本层不提供、也不接该路径。

### 8.4 §五「三个查询口」的答复（2026-12-17）

| # | 查询口 | 本方向答复 |
|---|---|---|
| 1 | 在世句柄数 | **对外公开口已有**：`runtime.memory_handle_count()`（`prototype/runtime/__init__.py`）——返回当前在世统一内存句柄数（泄漏判据取数入口）；`allocate` 成功 +1、`free` 成功 −1；重复释放/非本层句柄 `ValueError` 不计入（见 12-16 探针 [C4]/[C5]） |
| 2 | 按用途标签聚合的已分配量 | **本层不提供**：统一层对 `usage_label` 只透传 + 随句柄记账，**不解释语义**（「标签只透传，语义由池解释」）。⇒ 由池侧自统计并在 `query_budget` 标明来源；若将来要本层提供，属新增接口，须走变更条款（升 v2） |
| 3 | 设备级三键查询的调用代价 | `runtime.memory_stats(ordinal)` **无缓存、每次实查**：各家后端直调厂商接口（`mem_get_info` + `memory_allocated`），一次调用 = 一次设备级查询 + 整数换算。⚠️ 本方向**未测单次时延量级**（未记录）；池若高频水位检查，建议池侧自加缓存，并注明「缓存读数、非实时」 |

<!--
changelog
2026-11-05 v1 冻结。内容取自池侧草案（经用户与刘鸿彬同步、双方无异议；草案登记处 = 指挥台仓
            flag_RT/inbox/联合冻结稿草案-统一内存句柄与显存池界面-20261125.md），除冻结状态
            头部与判据回执外未改动实质内容。显存方向侧 FlagMemory 设计文档 §4.3 与接口文档
            已同步改指本文件。
2026-12-16 追加 §六 落定回执（两件开放项落定）；v1 正文（§一–§七）未改写。
2026-12-17 追加 §八 v1.1（两开放项落定表、枚举登记 v2 引用、MLU590 使用约束、§五 三查询口
            答复）；文件头加 v1.1 指针。v1 正文仍未改写。
-->
