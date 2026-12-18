# MLU590 能力键复测 + 12 段回归证据清单（2026-12-16，第三十六轮）

> 入口：`MLU590/probes/run_mlu590_capability_fix_20261216.sh`（`RUNID=capfix3126b`，宿主 `Mlu-1` 上执行）
> 容器 `dc-mlu590-hliu553` ｜ torch 2.7.1+cpu / torch_mlu 1.29.2+torch2.7.1 ｜ 选卡 `MLU_VISIBLE_DEVICES=6`
> 结论：**12 段逐段 rc=0 全 PASS**（能力矩阵 **7/7**）。详见 `../../docs/MLU590_CAPABILITY_FIX_20261216.md` §0–§3。

| 段 | rc | verdict |
|---|---|---|
| `c01` 能力矩阵（C1–C7） | 0 | `MLU_CAPABILITY_MATRIX_PASS: 7/7 子项通过` |
| `c02` `probe_bc_contract.py` | 0 | `"PASS": true`（m1 能力=true / m2 record_stream=true / c1–c4 按"未声明"跳过） |
| `s01` 离线契约自检 | 0 | **113 通过 / 0 失败 / 0 跳过** |
| `s02` 跨后端对称性 | 0 | 7 通过 / 0 失败 |
| `s03` 真机 smoke | 0 | 46 通过 / 0 失败 |
| `s04` conformance 13 例 | 0 | `CONFORMANCE_PASS`（13/13） |
| `s05` conformance 推理 6 例 | 0 | `CONFORMANCE_PASS`（6/6） |
| `s06` 契约不变式 I1–I4 | 0 | `CONTRACT_INVARIANTS_PASS`（4/4） |
| `s07` 流语义全量 | 0 | `STREAM_SEMANTICS_PASS` 8/8（S8 跨流复用 10.0000 / S11 6.0000 / S12 `(7, 0)`） |
| `s11` 图捕获 | 0 | `GRAPH_CAPTURE_PASS` 4/4 |
| `s12` 流配额 | 0 | `STREAM_QUOTA_PASS` 3/3 |
| `s13` 职责响应审计 | 0 | `DUTY_RESPONSE_PASS`（OK **68** / FAIL 0 / SKIP **10**，共 78） |

## 文件

| 路径 | 说明 |
|---|---|
| `summary.tsv` | 机读汇总（12 段 rc + verdict，脚本自写） |
| `capability_matrix.json` | C1–C7 结构化结果 + **`vendor_scan`**（`cnrt.h` token 统计 / `libcnrt.so.7.4.0` 177 符号 `ctx=[]` / `torch.mlu` 属性 / `torch_mlu` 包内 context 函数文件 0 个） |
| `c01_capability_matrix.log` | 七子项逐行台账（含 `[C2]` `memory_allocated 512 → 8389120 → 512`、`[C3]` `mem_get_info`、`[C7]` `context_query` 6 键原文） |
| `c02_bc_contract.json` · `bc_contract.log` | 契约探针（m1/m2/c1–c4 分组 + `verdict` B1/B3/B4） |
| `offline.log` | 离线自检全文（113 PASS，含 3 能力键激活后的条件判据） |
| `symmetry.log` · `smoke.log` | 对称性 7/0 · 真机 smoke 46/0 |
| `s04_conf13.json` · `s05_confinfer6.json` | conformance 两组结构化结果 |
| `s06_invariants.json` · `invariants.log` | 契约不变式 4/4 |
| `stream_semantics_full_result.json` · `stream_sem.log` | 流语义 8/8 结构化 + 台账 |
| `graph_capture_stream_result.json` · `graphcap.log` | 图捕获 4/4 |
| `stream_quota_result.json` · `quota.log` | 流配额 3/3 |
| `s13_duty.json` · `duty.log` | 审计 78 行逐条（OK 68 / FAIL 0 / SKIP 10） |

## 与 11-03 基线的差异（同口径对照）

- `s01` **103→113**：+10 全为「声明能力后新激活的条件判据」（句柄公共字段/不含厂商指针、句柄数 +1 与回落、二次释放、未见过句柄、`allocate(0)/(-1)/('1024')`、`memory_alloc_stat ⇒ allocated_mb`、`record_stream ⇒ 能力位为真`），并**作废 1 条**「未声明 `memory_alloc` ⇒ 必须 `NotImplementedError`」；另 4 处同位置文本更新（`memory_stats` 三行读数带 `allocated_mb`、`I1` 覆盖 11/17→13/17、`I3` 转真跑、`known_issues` 5→6 条）。
- `s13` **63/0/15 → 68/0/10**：`H2/H3/H4/H5/J3` 由 SKIP 转 OK；余 10 项 SKIP = 上下文 5（`I2/I3/I4/I5/I10`，如实不声明）+ 优先级 3（`K2/K3/K8`）+ `D5` / `F1`（11-03 即 SKIP）。
- `s02`/`s03`/`s04`/`s05`/`s06`/`s11`/`s12` **与 11-03 逐字相同** ⇒ 零回归。
- `c01`/`c02`/`s07` 为本轮新增段（11-03 的 9 段不含）。

## 反证与说明

- ⚠️ **`RUNID=capfix3126` 为失败轮（脚本首版路径错）**：证据根写到 `/srv/hliu553/cap_recheck_20261216_out/run_capfix3126/`（12 段全 `rc=1`、日志只有 `No such file or directory`），**未收入本目录**；保留在宿主原位以便解释「同一脚本两次结果不同」。修复点：代码副本根改为 `CP=/work/dc_cap_20261216`。
- ⚠️ **本轮无 `console.log`**：外层 `ssh` 在脚本跑完后被信号杀（返回 143），非实验失败；逐段 rc 与 verdict 已由脚本写入 `summary.tsv`（上表即其原文），各段日志齐备。
- 跑完 17:56 复核 `cnmon`：卡 6/7 仍 **0 MiB / 0%**、无进程 ⇒ 选卡已释放。
