# 预算仲裁真卡验收证据（昇腾 910C，2027-01-01）

环境锚：910c-11（npu1-11）；目标 die 3（`/dev/davinci3`，NPU1/Chip1）；FlagMemory 提交
`b735479f794ec447d2e001a4f02b2502ca9b152b`（分支 `xliu969/budget-arbiter-20270101`，自 S2 的
`5ba26135fc3b2425cac92a0ebd75cf0bc7450394` 追加 1 笔）；容器镜像 = 910C 现行训练腿镜像 v4 实例
（image id `sha256:9d3b597d60b6…`，版本事实以 runtime-team 现行锁定声明为准）；
`FLAGMEMORY_REALCARD_DEVICE=3`（容器内逻辑号 3 = 物理 davinci3）。

用卡纪律：与他人空闲占位容器共存（die 3 已被 `nano-pd-link` 显式映射，未停任何他人容器）；
自己的容器一次性 `--rm`，用完删净、die 显存回落。910c-11 十六张 die 全被他人运行中容器
显式映射时，非特权 `--device` 容器 aclInit 报 507899、`device_count()==0`，故取证用
`--privileged` 一次性容器点名 die 3（不加 `ASCEND_RT_VISIBLE_DEVICES`，改由
`FLAGMEMORY_REALCARD_DEVICE` 点名）。

## 结论

| 套件 | 结果 |
|---|---|
| `tests/assembly/test_budget_ascend_realcard.py`（预算仲裁，3 用例） | **3 passed**（提交终态连续两轮：17.03s / 17.95s；原始接线层另有一轮 3 passed，见文件表） |
| 主机全量 `pytest -q` | **974 passed, 2 skipped, 32 deselected**（rc=0） |
| `tools/check_layering.py` | 门禁通过（rc=0） |
| 禁区零改动 | `flagmemory/pool`、`flagmemory/tiering/manager.py`、`flagmemory/tiering/backends`、`tools/check_layering.py` 0 文件 |

## 七条证据实测值（真卡 910C die 3）

block_bytes = 2097152（2 MiB）；policy = `BudgetPolicy(total_bytes=8*block, per_purpose={KV_CACHE: 2*block})`，
铺 4 块 KV（4 个候选）。

| # | 证据 | 实测值 |
|---|---|---|
| 1 | 带 `budget_policy` 装配成功、`.budget` 非 None；无策略时 `.budget is None` | `manager_error=None`；带策略 `budget is not None`（policy 逐字）、`registration` 在；不给策略 `budget=None` 且 `manager is not None` |
| 2 | 超支判定用真数（经 `pool.query_budget()`） | `in_use_by_purpose == allocated_by_purpose`，`KV_CACHE=8388608`（4 块）；`pool_total=8388608`；`over_by_purpose={KV_CACHE: 4194304}`；`over_bytes=4194304`；`zone=OBSERVE`；`source` 与 `compressible_reading` 与池视图逐字相等；`reusable_by_purpose` 六项全 `None` + 降级键 `per_purpose_reusable_unavailable` |
| 3 | 让位量精确可控（够量即停） | 候选 4 块 `(1,2,3,4)`；`target_bytes=requested_bytes=4194304`；`reclaim.tier_offloaded_bytes=4194304`（2 块）；级二 `entry_count=2 / used_bytes=4194304`；仲裁后 `in_use KV=4194304=2 块`（`[3,4]` 仍在用，只换出 `[1,2]`）；`resolved=True` |
| 4 | 级二账本与审计对账 | `audit.evicted_bytes=4194304 == reclaim.tier_offloaded_bytes`；`evicted_entries=2 == watermark.level2.entry_count`；`copy_failures=0`；`evict_calls=1` |
| 5 | D2H 字节级一致（主机侧比较） | `torch.equal(adapter.cpu_cache[row].cpu(), expected) is True`（两块换出块逐字节相同） |
| 6 | 未超支不调池、`reclaim is None`、不报成功 | `over_bytes=0`；`pool.reclaim` 调用 0 次；`requested=target=0`；`reclaim/met_target/resolved` 全 `None`；`before is after`；note 含「未超预算」「不报成功」 |
| 7 | 零回归 | 见上表（974 passed / 2 skipped / 32 deselected；门禁 rc=0；禁区零改动） |

## run 历史（如实：含失败轮）

| 文件 | 内容 |
|---|---|
| `budget-realcard-run1.log` | 首轮（原始接线层）：2 passed / 1 failed —— 失败在用例自身断言笔误（`over_by_purpose` 含封顶标签 0 值，判 `{}` 不等于 `{KV_CACHE: 0}`），已改为 `sum(values)==0`；非产品缺陷。该轮证据 2–5 已实测并打印 |
| `budget-realcard-run2.log` | 原始接线层（无等待包装）：**3 passed**（17.16s，rc=0） |
| `budget-realcard-run3.log` | 原始接线层偶发失败：`TierCopyFailed: 换出条目 b2 完成确认不通过`（`manager.py:1239`）—— 既有 `manager._confirm` 是 8 次紧轮询（间隔 0.0），而完成事件由 copy backend 后台线程入表，两者存在调度竞态；与预算仲裁逻辑无关。该轮如实保留 |
| `budget-realcard-run4.log` / `budget-realcard-run5.log` | 提交终态（含测试侧等待包装，见下）：连续两轮 **3 passed**（17.03s / 17.95s，rc=0） |
| `host-pytest-final.log` | 主机全量：974 passed, 2 skipped, 32 deselected（rc=0） |
| `check-layering-final.log` | `tools/check_layering.py` 门禁通过（rc=0） |
| `forbidden-diff-check.txt` | 相对 `ae4c6bf` 的改动文件清单 + 禁区路径 diff 计数 0 |
| `npu-smi-before-run.txt` / `npu-smi-after-run.txt` | 跑前 / 跑后全机占卡快照 |
| `containers-before.txt` / `containers-after.txt` | 跑前 / 跑后运行中容器清单（9 个，逐行一致：他人容器一个未动） |

## 测试侧等待包装（如实）

提交终态的 `test_budget_ascend_realcard.py` 用 `_AwaitingConfirmNpuTierBackend(NpuTierBackend)`：
`copy_out` 返回前轮询 `confirm(ticket)` 直到完成事件入表（最多 5 秒）。既有多线程搬运的完成事件由
copy backend 后台线程追加进事件表，而管理器 `_confirm` 是 8 次紧轮询（间隔 0），run3 因此偶发
`TierCopyFailed`。包装只改变等待时机：搬运仍在后台线程执行、确认判据与全部被测口径不变。
（`manager.py` / `tiering/backends/**` 属禁区零改动，故不改既有代码。）

## 占用对照（die 3 HBM，MB）

| 时点 | HBM-Usage |
|---|---|
| 开跑前（`npu-smi-before-run.txt`，16:36） | 2881 / 65536 |
| 中途读数（16:38，run3 跑后） | 2883 |
| 清理后（`npu-smi-after-run.txt`，16:42） | 2881 |

（9 个他人容器与宿主进程未受影响：`containers-before.txt` 与 `containers-after.txt` 逐行一致；无遗留容器。）

## 泄漏核查（IP / 主机名与家目录 / 账号形态 / 口令与密钥形态）

命中 1 处：`check-layering-final.log` 第 1 行的仓根路径含自家家目录与账号名，已占位符脱敏为
`/home/<user>/runtime-team/FlagMemory`；其余四类零命中。
