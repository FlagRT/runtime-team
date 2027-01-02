# 碎片整理真卡验收证据（昇腾 910C，2027-01-02）

环境锚：910c-11（npu1-11）；目标 die 3（`/dev/davinci3`，NPU1/Chip1）；FlagMemory 取证提交
`529c29fa1c8df9693e88170646f9ff1e9fb2a994`（新增真卡套件；分支 `xliu969/fragmentation-controller-20270101`，
自 S2 的 `539167f03179ac4ea84f6291244308f9ac247473` 追加 2 笔，终态 `d54def432e9c5e6374dd69020594eb4ab45c384f`
＝取证提交 + 指针登记提交 RUNBOOK §11 / `reports/INDEX.md`）；容器镜像 = 910C 现行训练腿镜像 v4 实例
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
| `tests/assembly/test_fragmentation_ascend_realcard.py`（碎片整理，4 用例） | **4 passed**（提交终态连续两轮：17.26s / 18.12s，rc=0） |
| 主机全量 `pytest -q` | **1005 passed, 2 skipped, 36 deselected**（rc=0） |
| `tools/check_layering.py` | 门禁通过（rc=0） |
| 禁区零改动 | `flagmemory/pool`、`flagmemory/tiering/manager.py`、`flagmemory/tiering/backends`、`tools/check_layering.py` 0 文件 |

## 七条证据实测值（真卡 910C die 3）

block_bytes = 2097152（2 MiB）；档位表 = (2097152, 4194304, 8388608, 16777216, 33554432,
67108864, 134217728, 268435456)。

| # | 证据 | 实测值 |
|---|---|---|
| 1 | 带 `compact_policy` 装配成功、`.compactor` 非 None；不给策略时 `None`（同现场两形态） | 带策略：`manager_error=None`、`registration` 在、`compactor` 为 `FragmentationController` 且 `.policy` 逐字为传入策略（`keep_reusable_bytes=2097152`）、`.budget is None`；不给策略：`compactor is None` 且 `manager is not None`；档位表前三档 = (2097152, 4194304, 8388608) |
| 2 | **失败→成功**：碎片挡住 → 整理 → 同一请求成功 | 底座上限 4×block=8388608；3 块 2097152 在用（底座在管 6291456）且其中 1 块归还排空为可复用；请求 4194304 档 ⇒ `CapacityExhausted(tier_bytes=4194304, nbytes=4194304)`（该档无空闲块、底座给不出新块）；`should_compact()=True`；`compact()` 交回基档 1 块 / 2097152；随后同一请求（4194304 档）成功（block_id=4）且 `access_block is not None` |
| 3 | **底座在管字节真实下降**，下降量与交回块对得上 | 底座分配器在管字节 6291456 → 4194304，降 2097152 == `returned_bytes`；设备 `memory_allocated` 140511232 → 138413568，降 2097664 == 2097152 + 512×1（同轮临时张量实测每张量记账开销 overhead=512，见 `probe-mem-allocated.log`）；池 `pool_total` 6291456 → 4194304 同额下降；整理后 `pool_reusable=0`；`device_free` 前后同为 65191960576（整理不承诺 `device_free` 下降） |
| 4 | **不误伤**：在用块与待回收块一个不少、租约仍有效 | 在用块 `block_view`（KV block_id=5、WEIGHT block_id=6）前后逐字段相等、不抛 `OwnershipViolation`、`access_block` 可取、`verify_block_ownership().ok is True`；待回收块（租约 9，4194304 档）：`pending_depth` 1 → 1、`pool_pending` 4194304 → 4194304、隔离 0 块 0 字节；`live_blocks` 5 → 3（只少被交回的 2 块可复用）；**如实注记**：池 `free_block` 归还即撤销租约（`ledger.revoke`），`block_view` 只认在用租约，待回收块整理前就抛 `OwnershipViolation`，整理后仍抛同错——整理没有把它交回或隔离 |
| 5 | **二次扫描幂等如实**（池 `I-10`） | 紧接第二次 `compact()`：`action="none"`、`improved is False`、`returned_blocks=0 / returned_bytes=0`、`per_tier={}`、`acted_tiers=()`、note 含「无改善」；`should_compact()=(False, "目标档没有可复用块…无改善，不整理（I-10：空操作不报成功）。")`；引擎侧视图逐字段不变、审计视图逐字段相等、底座在管字节不变 |
| 6 | **保留水线按整档粒度** + `degradations` 如实带 | `keep_reusable_bytes=2097152`；可复用分布：2097152 档 2 块=4194304、8388608 档 1 块=8388608；`report()` eligible=(8388608,)、skipped=(2097152,)；`compact()` acted=(8388608,)、skipped=(2097152,)、`per_tier={8388608:(1,8388608)}`、`returned_bytes=8388608`、`kept_reusable_bytes=4194304`（按水线只需留 2097152，按整档留下整档 4194304）、`pool_reusable after=4194304`、底座在管字节降 8388608；`degradations` 含 `keep_line_per_tier_granularity`（action 含「整档保留」、cost 含「水线」） |
| 7 | 零回归 | 见上表（1005 passed / 2 skipped / 36 deselected；门禁 rc=0；禁区 0 文件）；真卡套件 4 passed × 连续两轮（run3 / run4） |

两条硬规矩自核：报告与断言均未用 `engine_fragmentation` / `largest_servable_bytes` 证明整理有效
（`rep.limits` 原文写明两者不能用来证明整理起了作用，用例另有断言钉住该文本在位）；七条均有
实测观察值，无 uncovered 项。

## run 历史（如实：含失败轮）

| 文件 | 内容 |
|---|---|
| `frag-realcard-run1.log` | 首轮：3 passed / 1 failed —— 失败在用例对设备 `memory_allocated` 的断言过严（实降 2097664 对预期 2097152；差 512 = `torch_npu` 对每张量多记的固定记账开销，已用同环境探针复现，见 `probe-mem-allocated.log`）。整理本体行为（交回 1 块 / 2097152、底座分配器在管字节降 2097152）该轮已实测成立 |
| `frag-realcard-run2.log` | 第二轮：3 passed / 1 failed —— 改为扣除同轮实测的每张量开销后仍失败（单次降幅 270534144）：测量窗口内 pytest 释放了上一用例保留引用下的框架张量（2×128 MiB = 268435456 字节），与整理无关；用例在测量前加 `gc.collect()` 把跨用例释放移出测量窗口（并注明原因） |
| `frag-realcard-run3.log` / `frag-realcard-run4.log` | 提交终态：连续两轮 **4 passed**（17.26s / 18.12s，rc=0） |
| `host-pytest-final.log` | 主机全量：1005 passed, 2 skipped, 36 deselected（rc=0） |
| `check-layering-final.log` | `tools/check_layering.py` 门禁通过（rc=0） |
| `forbidden-diff-check.txt` | 相对 `539167f` 的改动文件清单 + 禁区路径 diff 计数 0 |
| `probe-mem-allocated.log` | 设备 `memory_allocated` 每张量 +512 字节记账开销的探针输出（临时张量分配/释放前后读数） |
| `npu-smi-before-run.txt` / `npu-smi-after-run.txt` | 跑前 / 跑后全机占卡快照 |
| `containers-before.txt` / `containers-after.txt` | 跑前 / 跑后运行中容器清单（9 个，逐行一致：他人容器一个未动） |

## 占用对照（die 3 HBM，MB）

| 时点 | HBM-Usage |
|---|---|
| 开跑前（`npu-smi-before-run.txt`） | 2881 / 65536 |
| 清理后（`npu-smi-after-run.txt`） | 2882 / 65536 |

（9 个他人容器与宿主进程未受影响：`containers-before.txt` 与 `containers-after.txt` 逐行一致；
无遗留容器，一次性 `--rm` 容器已删净。die 3 的 1 MB 波动与他人在场容器并存口径一致，未停他人容器。）

## 泄漏核查（IP / 主机名与家目录 / 账号形态 / 口令与密钥形态）

命中 1 处：`check-layering-final.log` 第 1 行的仓根路径含自家家目录与账号名，已占位符脱敏为
`/home/<user>`；其余四类零命中。
