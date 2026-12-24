# 历史验收结果回放核对（回应总组 12-17 问询 §二.4）

> 时间：2026-12-18 ｜ 范围：`dev/device-context/` 下**12 份历史归档 `summary.tsv`**（PPU 7 份、MLU590 3 份、含空表 1 份、PPU 衍生复核 1 份）与同目录步骤日志；**+ 2026-12-18 复验新增 2 份**（`PPU/probes/retest_20261218_out/`，见 §7）
> 复算入口：`prototype/scripts/replay_acceptance_history.py`（输出机器可读结果 `docs/acceptance_history_replay_20261218.json`）
> 触发问题：**「之前几轮的复跑（比如 11 月 3 日平头哥基座那次 13 段全过）有没有可能也掩盖过真实失败？」**

## 0 结论

| 问题 | 回答 |
|---|---|
| 历史归档里有没有被「旧式只看 rc」掩盖的真实失败？ | **有且只有 1 条：12-16 衍生快照复核的 `s09`** —— 当天已发现、已修脚本、已写入报告（`SERVE_STANDARD_FAIL (ready=1 smoke=0)`，rc 被委派脚本写回 0）。**不是新问题** |
| 11-03 平头哥 v2 镜像那次 13 段全过是真的吗？ | **是真的**。`s09` 服务标准臂实测通过（`s09_t3_form_flat/serve_standard.log`：`✅ 服务就绪 t=45s`、`维度=1024 范数=1.000000`、`[verdict] SERVE_STANDARD_PASS (ready=1 smoke=1)`），消费方腿 `SERVE_LEG_PASS \| 10/10`（91.65 句/s、p50 34.3 ms、区分度 0.4118）；`summary.tsv` 里 s09 列的是消费方腿 verdict，**未掩盖失败**。当时控制台印的 `[A] 未通过` 是**假 FAIL**（写读目录不一致，已在该轮修复并留下 `MANIFEST.md §3` 反证） |
| 10-26 首轮 PPU 复跑呢？ | 失败模式相同但方向相反：`s09` 的 `(no-verdict)` 是**假 FAIL**（同一路径 bug；form 臂原始日志未归档、此轮无法直接复验），消费方腿 10/10 与 11-03 同底座 form 实测 PASS 可交叉作证。另 `s06` 的 `rc=139⚠️SIGSEGV` 是真实非零退出（平台 weakref UAF 第 5 载体，`PPU_EXIT_SEGV_CARRIER5_20261026.md`，当日修到 rc=0），**判据本身 4/4 PASS，不是掩盖** |
| 寒武纪三轮呢？ | 11-03 验收（9 段）、12-16 能力复测（12 段）、12-17 收口（4 段）**全部 verdict 含 PASS、无失败词**；旧脚本 `overall` 只看 rc 的隐患未造成掩盖（逐行重判全部通过） |

**局限（如实）**：① 本回放是「历史归档 + 现规则重算」，无法重跑物理实验；② 10-26 的 form 臂原始 `serve_standard.log` 未入库（当时 `O`/`HO` 路径 bug 导致写到扁平目录且后续被覆盖），只能靠同轮消费方日志与 11-03 同底座复跑交叉证明；③ 910C / P800 没有单入口 `summary.tsv` 产物（各自分项脚本，未产生 rc 汇总表），本缺陷形态不适用于它们，但也不在本回放的逐文件覆盖范围内。

## 1 重算规则（与加固后的 `run_acceptance_ppu.sh` 一致）

一行判失败 ⇔ 以下任一成立：

1. `rc ≠ 0`（包括 `139⚠️SIGSEGV`）；
2. verdict 含 `FAIL` / `PARTIAL` / `no-verdict` / `not-ready`；
3. verdict 既不含 `PASS` 也不含 `通过`（缺判定）；
4. 该步同目录前缀匹配的 `.log` 里出现明确结论词（`SERVE_STANDARD_FAIL`、`SERVE_LEG_FAIL`、`TRAIN_LEG_FAIL`、`INFER_LEG_FAIL`、`CONFORMANCE_FAIL`、`CONTRACT_INVARIANTS_FAIL`、`GRAPH_CAPTURE_FAIL`、`STREAM_QUOTA_FAIL`、`STREAM_SEMANTICS_FAIL/PARTIAL`、`DUTY_RESPONSE_FAIL`、`ERROR_RECOVERY_LOOP_FAIL`、`MLU_CAPABILITY_MATRIX_FAIL`、`LEGPARITY_FAIL`）。

对照列：`旧式(只看 rc)` = 所有行 rc=0 即 PASS；`加固后` = 上述规则全部满足。

## 2 全部 12 份历史 summary.tsv 重判结果（12-17 前归档；原文取自脚本输出）

| summary.tsv | 行数 | 旧式(只看 rc) | 加固后 | 标记 |
|---|---|---|---|---|
| `MLU590/probes/acceptance_20261103_out/run/summary.tsv` | 9 | PASS | **PASS** | — |
| `MLU590/probes/capability_recheck_20261216_out/summary.tsv` | 12 | PASS | **PASS** | — |
| `MLU590/probes/closeout_20261217_out/summary.tsv` | 4 | PASS | **PASS** | — |
| `PPU/probes/rerun_20261026_out/batch-a-s01-s08/summary.tsv` | 8 | FAIL | FAIL | `s06` rc=`139⚠️SIGSEGV`（见 §3.3） |
| `PPU/probes/rerun_20261026_out/batch-b-s09-s13/summary.tsv` | 5 | PASS | FAIL | `s09` verdict=`(no-verdict)`（见 §3.2） |
| `PPU/probes/rerun_20261026_out/batch-c-s13-c13fix/summary.tsv` | 1 | PASS | **PASS** | — |
| `PPU/probes/rerun_20261026_out/batch-d-s13-c13dir/summary.tsv` | 1 | PASS | **PASS** | — |
| `PPU/probes/rerun_20261027_out/batch-v2img-s03-s06/summary.tsv` | 2 | PASS | **PASS** | — |
| `PPU/probes/rerun_20261027_out/summary.tsv` | 5 | PASS | **PASS** | — |
| `PPU/probes/v2_acceptance_20261103_out/acceptance/summary.tsv` | 13 | PASS | **PASS** | —（见 §3.1 补充：form 臂另验真 PASS） |
| `PPU/probes/derived_img20261208_review_20261216_out/acceptance_ppu/img20261208_20261216/summary.tsv` | 0 | PASS | PASS（空） | 首轮失败尝试，无行 |
| `PPU/probes/derived_img20261208_review_20261216_out/acceptance_ppu/img20261208_20261216_full/summary.tsv` | 13 | PASS | **FAIL** | `s09` `(no-verdict)` + 日志 `SERVE_STANDARD_FAIL`（见 §3.4） |
| `PPU/probes/retest_20261218_out/acceptance_ppu/r1218_base/summary.tsv` | 1 | PASS | **FAIL** | **12-18 新增**（对照臂，未打补丁）：`s09` verdict=`SERVE_STANDARD_FAIL SERVE_STANDARD_FAIL ` —— **真失败、属预期**（见 §7） |
| `PPU/probes/retest_20261218_out/acceptance_ppu/r1218_patch/summary.tsv` | 1 | PASS | **PASS** | **12-18 新增**（实验臂，容器内一行补丁）：`SERVE_STANDARD_PASS SERVE_LEG_PASS \| 10/10 SERVE_STANDARD_PASS `（见 §7） |

汇总（**12 份历史**）：**旧式 PASS 11/12 · 加固后 PASS 9/12**；3 条 flagged 的逐条定性见 §3。
若计入 12-18 新增的 2 份（§7）：**14 份 → 旧式 PASS 13/14 · 加固后 PASS 10/14**；新增 flagged 1 条 = `r1218_base` 的 `s09`（对照臂的真失败，预期之内）。

## 3 三条 flagged 的逐条定性

### 3.1 PPU v2 11-03 的 s09：真 PASS，但 form 臂 verdict 没进 summary.tsv（不是失败）

- `acceptance/summary.tsv` 的 s09 verdict 为 `SERVE_LEG_PASS | 10/10`（rc=0），按旧/新规则均 PASS。
- 另验 form 臂原始日志 `v2_acceptance_20261103_out/s09_t3_form_flat/serve_standard.log`：
  `✅ 服务就绪 t=45s` → `维度=1024 范数=1.000000` → `[verdict] SERVE_STANDARD_PASS (ready=1 smoke=1)`。
- 同轮 `acceptance/s09-serve.log` 中 `[A] 未通过` 是**假 FAIL**：原因 = `run_t3_ppu_serve_20261014.sh` 只给宿主视角 `HO` 拼了 `$RUNID`、容器视角 `O` 没拼 ⇒ 判据读 `$HO/<runid>/form/`、实际写入扁平目录；已修（`O=$O/$RUNID`），并在 `v2_acceptance_20261103_out/MANIFEST.md §3` 留了反证文件。
- 结论：**11-03 的 13 段全过成立**（form 臂与消费方腿都通过，只是 summary 只来得及记最后一个 verdict）。

### 3.2 PPU 10-26 batch-b s09：`(no-verdict)` 是同一假 FAIL，不是真失败

- `rerun_20261026_out/batch-b-s09-s13/s09-serve.log`：`form rc=0`（11:16:26→11:17:29，耗时 63 s），但随后 `[A] 未通过`；消费方段随后仍测到 `SERVE_LEG_PASS | 10/10`（105.74 句/s、p50 28.0 ms、区分度 0.4118）→ `summary.tsv` 记 `(no-verdict)`。
- 原因同 §3.1（`O` 未拼 `$RUNID`）⇒ 判据读不到嵌套日志。该轮 form 臂原始 `serve_standard.log` 未入库（写入扁平目录后被后续轮覆盖，`rerun_20261026_out/batch-b-s09-s13/t3/form/` 为空可证）；同轮报告 `PPU/docs/PPU_RERUN_20261026.md` 记载标准臂 `SERVE_STANDARD_PASS`，且 11-03 同底座复跑已有 form 臂原始 PASS 日志。**没有真实失败的证据**。
- 结论：属**假 FAIL**（脚本缺陷），不影响「10-26 无隐藏真失败」的判定；但归档证据不完整（如实记录）。

### 3.3 PPU 10-26 batch-a s06：`rc=139⚠️SIGSEGV` 是真非零退出，已单独立项

- 日志 `batch-a-s01-s08/s06-invariants.log`：4/4 全 `[PASS]`、`结论: CONTRACT_INVARIANTS_PASS`；rc 字段 `139⚠️SIGSEGV` → 进程退出期段错误，与判据失败无关。
- 已定性为第 5 个 weakref 载体（`PPU/docs/PPU_EXIT_SEGV_CARRIER5_20261026.md`、`PPU/docs/PPU_T11_EXIT_SEGV_ROOTCAUSE_20261014.md`）；当日改强持有后复测该段 **rc=0**、判据仍 4/4。**不是被掩盖的判据失败**。

### 3.4 PPU 12-16 衍生快照 s09：唯一被掩盖的真失败（已知、已修）

- `summary.tsv` 行：`s09  0  (no-verdict)` → 旧式只看 rc 会判 PASS。
- 实际 `s09-serve.log` 含 `SERVE_STANDARD_FAIL (ready=1 smoke=0)`：`POST /v1/embeddings` → HTTP 500，`AssertionError` at `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1034`；消费方臂 `Connection refused`。
- 当天已修 `run_acceptance_ppu.sh`（s09 verdict grep 补 `SERVE_STANDARD_FAIL`；`overall` 加 `$3 ~ /FAIL/`），报告见 `PPU/docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md §5`；**12-18 再加固**：`(no-verdict)`/`PARTIAL`/`not-ready`/缺 `PASS` 一律判失败（见 §5）。
- 根因归属第三方插件（与昆仑芯 11-22 登记的 `dev/issues/vllm-plugin-fl-pooling-dispatch` 同源同断言）；我方无隐藏未报。

## 4 未 flagged 的 9 份为什么可信

- 逐行 rc=0，verdict 均含 `PASS` 或 `通过`（如 `113 通过 / 0 失败 / 0 跳过`、`"PASS": true`、`SERVE_LEG_PASS | 10/10`、`LEGPARITY_PASS`），且对应步骤日志中无上述任何明确失败词。
- 说明：`MLU590` 11-03 脚本的 `overall` 当时只看 rc（`$2!=0`），但逐行重判后 verdict 全部 PASS、日志无失败词 ⇒ 同样没有掩盖；该脚本为已归档的日期脚本，本轮不改写，改用本回放器统一复算。

## 5 本轮伴随的脚本加固与证据

| 文件 | 变更 |
|---|---|
| `PPU/probes/run_acceptance_ppu.sh` | `sel_fail()` 改为：`rc≠0` 或 verdict 含 `FAIL\|PARTIAL\|no-verdict\|not-ready` 或缺 `PASS\|通过` 均判失败；`bash -n` 通过；用本文件 §2 样本回放：12-16 全量表判出 s09 失败、11-03 v2 表 0 失败；**12-18 实测里它把对照臂（rc=0 但 `SERVE_STANDARD_FAIL`）判成 `overall: FAIL`、把补丁臂判成 `overall: PASS`** |
| `prototype/scripts/replay_acceptance_history.py` | 新增：扫描全部 `summary.tsv` + 步骤日志，按加固规则重算并列出 flag（可复算） |
| `docs/acceptance_history_replay_20261218.json` | 上述脚本的机器可读输出 |

## 6 对总组问询的答复（一句话）

**除已发现并已修复的 12-16 `s09` 之外，历史归档没有发现第二例被掩盖的真实失败；11-03 的 13 段全过经原文日志复核成立。**

## 7 12-18 新增两份（复验 A/B，非历史；已计入 §2 表尾两行）

来源：`PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md`（同日 PTG_1 真机，同派生镜像 `thead-base-vllm024-test:20261208`）。

| summary.tsv | 臂 | verdict（逐字） | 旧式(只看 rc) | 加固后 | 定性 |
|---|---|---|---|---|---|
| `retest_20261218_out/acceptance_ppu/r1218_base/summary.tsv` | A 未打补丁 | `SERVE_STANDARD_FAIL SERVE_STANDARD_FAIL ` | PASS（rc=0） | **FAIL** | **真失败、属预期对照**（复现 12-16）；外壳日志 `overall: FAIL` |
| `retest_20261218_out/acceptance_ppu/r1218_patch/summary.tsv` | B 容器内一行补丁 | `SERVE_STANDARD_PASS SERVE_LEG_PASS \| 10/10 SERVE_STANDARD_PASS ` | PASS | **PASS** | 判据转绿；外壳日志 `overall: PASS` |

说明：这两份**不是历史归档**，是本轮为回答「带修复后 s09 能否转绿」新做的两轮；把 A 臂算作第 4 条 flagged 只是因为**旧式规则同样会把它误判成 PASS**（`run_t3` 恒 exit 0）—— 正好再次说明加固的必要。
