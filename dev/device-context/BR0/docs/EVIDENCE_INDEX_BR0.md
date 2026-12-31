# 归档：BR_0 证据索引（`probes/` 探针脚本 + 原始证据）

> ⚠️ **这是归档索引，不是看板。** BR_0 看板：`../README.md`；口径与命名规范见
> `../../prototype/docs/VERIFICATION_MANIFEST_20260920.md` §2、§5，
> 接入流程见《新芯片接入手册》`../../prototype/docs/NEW_CHIP_ONBOARDING_MANUAL_20260920.md`。
> 判读纪律：**证据只作复核入口，结论一律看引用它的报告**。
> ⚠️ 本目录 `*.log` 是**原始证据**（随仓库分发），故 `probes/.gitignore` 开了 `!*.log` 例外。
> ⏸ **2026-12-21 挂起口径不变**：本实例年底不要求接入、不再排期；12-30 的复核与归档是
> 对既有证据的完整性与机器可读性补正，**不构成恢复接入排期**，也不改写挂起前的结论。

---

## 1. 证据目录一览

| 目录 | 内容 | 对应报告 |
|---|---|---|
| `biren_resource_20261111_out/` | 接入手册第 0 步资源普查 `biren_step0..4.sh` | `BIREN_BR0_RESOURCE_SURVEY_20261111.md` |
| `biren_image_20261111_out/` | 镜像定档、容器装配与 L2 依赖链探针脚本 | `BIREN_BR0_IMAGE_AND_RUNTIME_20261111.md` |
| `biren_card02_20261111_out/` | 卡 0/2 故障时间线与深挖脚本 | `BIREN_CARD02_FAULT_REPORT_20261111.md` |
| `biren_conf_stream_20261111_out/` | conformance 13/13 与推理 6/6、多流 16 项逐项对照、优先级探针 | `BIREN_BR0_CONFORMANCE_AND_STREAM_20261111.md` |
| `biren_dist_20261111_out/` | `sccl` 后端名探测、2-rank `all_reduce` 与错名对照 | `BIREN_BR0_DIST_BACKEND_20261111.md` |
| `biren_recheck_20261230_out/` | **2026-12-30 恢复后复验、基座事实与 A/B 对照原始证据** | `BIREN_BR0_RECHECK_AND_BASELINE_20261230.md` |

## 2. `biren_recheck_20261230_out/` 文件与判据的对应关系

**判据面（复验判定线）**

| 文件 | 判据 / 读数 |
|---|---|
| `preflight_env_20261230.log` | 手册第 0 步环境普查（`--vendor biren`），9,178 B |
| `stack_survey_20261230.log`（= `stack_and_card_20261230.log` 别名） | 手册第 1/2 步厂商栈判别与最小算子：`torch_br` → `torch.supa` |
| `offline_check.log` | 离线契约自检 **83/0/1** |
| `smoke.log` | 真机接入自检 **46/0** |
| `conf13.log` / `conf13.json` | conformance 设备上下文与多流 **13/13 `CONFORMANCE_PASS`** |
| `confinfer6.log` / `confinfer6.json`（= `conf6.*` 别名） | conformance 推理 **6/6 `CONFORMANCE_PASS`**，rc=0、40s |
| `bc_contract.json` | B/C 契约探针 `PASS=true` |
| `op_ab_ord0.log` / `op_ab_ord1.log` | 最小算子 ordinal 0/1 各 `512.0` |
| `exit_normal.log` / `exit_bypass.log` | 退出期 A/B：normal exit 与 `os._exit(0)` 均 rc=0 |
| `duty_audit.json` / `duty_audit.log` | 14:15 复验轮（PYTHONPATH 被覆盖）：职责响应审计 78 项 OK 60 / FAIL 1 / SKIP 17，唯一 FAIL 为 C5 |
| `stream8.log` / `stream_semantics_full_result_biren.json` | 14:15 复验轮多流 8 项 `STREAM_SEMANTICS_PARTIAL 7/8`（S13 与退出期 `ErrorCode: 46`） |
| `current_coninvariants.*` / `coninvariants_biren_20261230.*`（别名） | 契约不变式 I1–I4 **4/4 `CONTRACT_INVARIANTS_PASS`**（本轮补齐） |
| `current_duty_audit.*` / `current_c5_only.*` | 正确环境注入轮：78 项 **OK 61 / FAIL 0 / SKIP 17 `DUTY_RESPONSE_PASS`**，C5 `[OK]` |
| `current_stream_semantics.*` / `stream8_overlay.log` | 正确环境注入轮多流 **8/8 `STREAM_SEMANTICS_PASS`** |
| `clean2_*` | 临时容器只绑 card_5（1 卡，不传 `--device`）的干净卡 A/B：conf6 6/6、不变式 4/4、审计 61/0/17、C5 `[OK]`、多流 8/8（S13 因可见设备数=1 不适用跳过） |

**失败轮与对照（原样留档，不改写判据）**

| 文件 | 说明 |
|---|---|
| `conf_infer6_TIMEOUT420_PREFIX.log` | 上午首轮 420s 超时，仅剩 warning（缓冲丢失） |
| `conf_infer6_no_device_20261230.log` | 上午重跑 `-u` 原文 `ErrorCode: 100, no device` |
| `duty_audit_PRE_PY310FIX.log` / `stream8_PRE_PY310FIX.log` | 工具侧 `sys.flags.safe_path` 在镜像 py3.10.12 上的失败轮 |
| `c5_ab1.*` / `c5_ab2.*` / `stream8_ab.log` | 14:15 复验轮 A/B 交替两轮，C5 FAIL detail 逐字相同 |
| `c5_overlay1/2.*` / `c5_append1/2.*` / `stream8_overlay.log` / `stream8_append.log` / `regress_pythonpath_ab_20261230.log`（= `pp_ab_20261230.log` 别名） | 16:37 PYTHONPATH 覆盖/追加四轮交替：C5 `FAIL→OK→OK→OK`、多流 `8/8→7/8`，**不单调** ⇒ 覆盖注入不是稳定根因，仅说明 `br_generator` 在该模式下不可导入 |
| `clean_*` | 首轮临时容器（只绑 card_5）用修前原型副本的失败轮：`AttributeError: 'sys.flags' object has no attribute 'safe_path'`，是工具副本版本不一致，不是卡可用性对照失败 |
| `closeout_current_20261230.log` / `closeout_clean_20261230.log` / `closeout_clean2_20261230.log` / `closeout2_host_20261230.log` | 收尾批宿主侧完整输出、容器参数与前后用卡快照 |
| `baseline_facts_host_20261230.log` / `baseline_facts_container_20261230.log` / `baseline_facts_image_20261230_v2.log` | 宿主组件版本、容器内依赖链、镜像档案快照 |

> 别名说明：`confinfer6.*`、`stack_survey_20261230.log`、`coninvariants_biren_20261230.*`、
> `regress_pythonpath_ab_20261230.log` 是为对齐
> `prototype/scripts/onboarding_evidence_matrix.py` 的文件名正则而复制的**逐字副本**，
> 内容与原文件一致，不改动任何判定；原始命名同时保留。

## 3. 命名差异与真缺项的区分

矩阵扫描只认 `probes/` 下的产物文件，不认文档声明。补正前 BR_0 的 ❌ 要分两类，不能一概说成命名差异：

- **命名差异（已补）**：推理 6 例叫 `conf6.log` 而正则要 `confinfer6|conformance_infer6|infer_6`（S5）、
  栈判别叫 `stack_and_card_20261230.log`（S2）、审计/不变式/回归对照产物名不匹配（S18、S20）、
  `.gitignore` 例外与证据索引缺失（S23、D2）。本目录已用逐字副本与两个新文件补齐。
- **命名差异（保留说明，不伪造报告）**：D1 期望文件名含 `STREAM_BASELINE_16` 或 `DC_STREAM_MAPPING`，
  而 BR_0 的 16 项逐项对照写在 `BIREN_BR0_CONFORMANCE_AND_STREAM_20261111.md` 里，文件名不匹配；
  内容存在但按矩阵口径仍记 ❌。
- **真缺、按挂起口径不排期**：S7 训练腿 50 步、S8 推理腿前向、S9 服务化、S10 错误闭环、
  S12 图捕获 V2、S13 流配额、S16 A2 多卡多进程恢复压测、S19 步 0 模型完整性、
  S21 非空转验证、S22 流优先级调度效果对照。这些既没有产物也没有等价改名文件，**如实留空**。

补正后 `python3 prototype/scripts/onboarding_evidence_matrix.py BR0` 的 ✅ 为
S1–S6、S11、S14、S15、S17、S18、S20、S23、D2；其余 ❌ 的归类如上，均不改写挂起前的结论。

例外生效后，11-11 卡故障时间线 `biren_card02_20261111_out/card02_timeline_20261111.log`
（239 行内核 `smmu` / `PQM hang recovery fail` 原始日志）也从原先被根 `.gitignore` 排除的状态变为可归档，
本轮随证据一并纳入。
