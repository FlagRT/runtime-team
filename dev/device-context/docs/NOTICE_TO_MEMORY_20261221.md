# 给 memory 方向的知会（2026-12-21）——两处过期表述请更新

> 发起：device-context（Kistich）｜ 对象：memory 方向 `dev/memory/STATUS.md`（公共 `dev-1.0 @ 20f034c`）
> 性质：只报事实变化、请对方改文；我方不改 `dev/memory/`。依据均为我方已入档证据。

## 可直接发出的消息（一段）

> memory 方向：device-context 这边有两条 `dev/memory/STATUS.md` 里的表述已经过期，麻烦顺手改一下 ——
> ① **L11「芯片覆盖 4/5（壁仞待接入）」**：**2026-12-21 用户口径「壁仞年底不要求接入」**，我方第五实例 BR_0 已**挂起、不再排期**（`dev/device-context/BR0/README.md` 顶部挂起横幅），矩阵 BR_0 列「待接入」建议改「挂起（不要求接入）」、覆盖计数按 4/4 写或保留 5 列但注明壁仞挂起。
> ② **L16「寒武纪按我方 2026-11-10 真机取证接受改判方向、统一层代码声明待其探测窗口；两字段落地形态已定（…与寒武纪声明更新同窗口）」**：**两件均已于 2026-12-16 结案** —— 寒武纪 MLU590 真机复测后 `memory_alloc` / `memory_alloc_stat` / `record_stream` **3 键已声明**，`context_lifecycle` / `context_query` **确认不具备**（非「未验证」），见 `dev/device-context/MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md`；两字段接口按 `HANDLE_EXT_KEYS = (usage_label, owning_stream)` + `allocate()` 扩签名纯透传落定（枚举登记 v2 转 `Accepted`，规范名 `scratch`），见 `dev/device-context/docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§八 8.1**。
> 除此之外还有一条早前已在回执里的：矩阵寒武纪池格所链 `test_pool_realcard.py` 是旧 CUDA 草稿套件、不能作寒武纪证据锚（我方 12-17 复核结论 `docs/OPEN_ITEMS_CLOSEOUT_20261217.md` §2），一并参考。

## 两处逐条对照（供核对）

| # | `dev/memory/STATUS.md`（`20f034c`）原句 | 现状（我方已入档） | 建议改法 |
|---|---|---|---|
| 1 | L11：`芯片覆盖 4/5（壁仞待接入）` | 2026-12-21 用户口径：**壁仞年底不要求接入**；BR_0 挂起不排期（`BR0/README.md` 横幅 + `OPEN_ITEMS_CLOSEOUT_20261217.md` §7 第 1 条已改「挂起（不要求）」） | 改 `芯片覆盖 4/4`（可括注「壁仞 BR_0 挂起，不要求接入」）；矩阵 BR_0 列「待接入」→「挂起（不要求接入）」 |
| 2 | L16：`寒武纪…统一层代码声明待其探测窗口；两字段落地形态已定（HANDLE_EXT_KEYS 独立扩展键+allocate() 扩签名纯透传，与寒武纪声明更新同窗口）` | **均已结案（2026-12-16）**：MLU590 真机复测 → 3 键已声明 / 2 键确认不具备（`MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md`，证据 `MLU590/probes/capability_recheck_20261216_out/`）；两字段接口已落定、枚举登记 v2 转 `Accepted`（冻结 §八 8.1 / `HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml`） | 去掉「待其探测窗口」「同窗口」，改为「2026-12-16 已落定（3 键声明 / 2 键确认不具备；两字段已按 `HANDLE_EXT_KEYS` + `allocate()` 扩签名落地）」 |

## 依据落点（均在 `dev-1.0`）

- `dev/device-context/MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md` §0–§7（五能力键真机 12 段复核，`memory_alloc` / `memory_alloc_stat` / `record_stream` 已声明；`context_lifecycle` / `context_query` 确认不具备）
- `dev/device-context/docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§八 8.1**（两件开放项落定表）
- `dev/device-context/docs/HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml`（v2 `Accepted`，规范名 `scratch`）
- `dev/device-context/BR0/README.md`（2026-12-21 挂起横幅）
- `dev/device-context/docs/OPEN_ITEMS_CLOSEOUT_20261217.md` §7 第 1 条（A5 改挂起）

> 回执登记：`dev/device-context/docs/OPEN_ITEMS_CLOSEOUT_20261217.md` §7 第 6 条（memory 改文后在此追加一行「已改」）。
