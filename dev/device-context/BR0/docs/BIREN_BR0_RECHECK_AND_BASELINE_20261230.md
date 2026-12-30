# 壁仞 BR_0 · 恢复后复验、剩余待确认项收尾与镜像基座初期核对（2026-12-30）

> ⏸ **口径前提**：2026-12-21「壁仞年底不要求接入 ⇒ 挂起、不再排期」**不变**。
> 本文是把 12-30 恢复后的复验、六项待确认项的收尾、以及对照其他四家得出的基座初期核对结论归档，
> **不构成恢复接入排期**，也不改写挂起前的结论。
> 判读入口：`EVIDENCE_INDEX_BR0.md`；原始证据：`../probes/biren_recheck_20261230_out/`（含 `MANIFEST.md`）。

---

## 0. 结论先行

| # | 上一轮挂的待确认项 | 本轮结论 | 是否关闭 |
|---|---|---|---|
| 1 | 13:59 `card_5` 节点重建原因、我方容器内仍是旧节点 | 可读日志无复位/驱动重载证据；节点 inode 变了但 `rdev` 未变，容器内 `rdev` 与宿主一致 ⇒ **「旧节点」不等于「节点失效」**，此前「复跑须重建容器」的表述据此订正 | 证据侧关闭；**原因仍需提供方确认** |
| 2 | 官方 Host driver 前置说明 | 机器上只有安装包元数据与 `brsw_set_env.sh`，**没有官方说明文档**；可归档的宿主侧事实已逐项抄录到本文 §2 | 事实侧关闭；**官方文档需提供方给** |
| 3 | 可归档 digest / 重建配方 / `dev/images` case、是否入锁 | 按 `dev/images/CASE-TEMPLATE.md` §1–§2 的准入条件**不建 case、不入锁**（`RepoDigests=[]`、无 `Dockerfile.repro`/`REBUILD.md`/`image.baseline.yaml`、挂起口径） | 判定关闭（不建即结论） |
| 4 | SUDNN `br_generator` 归属 | **厂商 SDK 1.10.0.0-24145.lkg 的 `sulib/lib/br_generator`**（namespace package，内嵌 python36 标准库副本），由 `brsw_set_env.sh` 注入 `PYTHONPATH`；被复验脚本覆盖注入后不可导入 ⇒ SUDNN 编译期失败 | **关闭**（归属已钉死） |
| 5 | 干净卡容器 A/B 定性 S13 | 已做：临时容器只绑 `card_5`（1 卡、不传 `--device`），与现有容器（2 卡）交替对照；两坐标判定线全绿，S13 在 1 卡时按探针口径不适用跳过 | **关闭**（临时容器跑完即删） |
| 6 | 工具 5 处 `sys.flags.safe_path` 兼容修法统一 | 公共分支 `dev-1.0` 同期已由寒武纪方向用等价修法 `getattr(sys.flags, "safe_path", 0)`（附 py3.10 注释）落地同 5 处；本轮合并采用公共分支版本，个人分支的 `getattr(..., False)` 与之布尔等价。发包仓 `main` 只放 `runtime/`，无这些工具文件，无需同步 | **关闭（无差异）** |
| 附 | 证据矩阵归档纪律 | 命名别名、`BR0/probes/.gitignore` 的 `!*.log`、`EVIDENCE_INDEX_BR0.md`、`MANIFEST.md` 已补齐；剩余 ❌ 逐项分类为「命名差异 / 挂起不排期的真缺」 | **关闭** |

**最重要的读数订正**：14:15 复验轮的「审计 60/1/17、多流 7/8」是**执行环境注入被覆盖**那一坐标的读数；
在「保留 SDK 的 `PYTHONPATH` 追加 + 修后工具 + 干净卡」的坐标下，同一批判据为
**审计 61/0/17 `DUTY_RESPONSE_PASS`、多流 8/8 `STREAM_SEMANTICS_PASS`、C5 `[OK]`、契约不变式 4/4**。
两组读数并存、失败轮原样留档，不用后者抹掉前者。

---

## 1. 复验判定线（12-30，按《新芯片接入手册》）

原型为协作仓 `dev-1.0` 的 `dev/device-context/prototype`（`__component_version__=0.5.0`），
按手册纪律 20 先同步进容器并复核 `__file__` 与 `_KNOWN_BACKENDS` 才开跑；
`/work/dc/prototype` 的 v0.3.0 旧副本未用。

| 判据 | 读数 | 证据 |
|---|---|---|
| 手册第 0 步环境普查 | `preflight_env.sh --vendor biren` 报告 9,178 B | `preflight_env_20261230.log` |
| 离线契约自检 | **83 通过 / 0 失败 / 1 跳过** | `offline_check.log` |
| 真机 smoke | **46 / 0** | `smoke.log` |
| conformance 设备上下文与多流 | **13/13 `CONFORMANCE_PASS`** | `conf13.log/json` |
| conformance 推理 6 例 | **6/6 `CONFORMANCE_PASS`**，rc=0、40s（收尾批再次 6/6、10s） | `confinfer6.log/json`、`current_conf6.log`、`clean2_conf6.log` |
| B/C 契约探针 | `PASS=true`（m1/c1–c4 如实 SKIP，9 个能力键） | `bc_contract.json/log` |
| 契约不变式 I1–I4 | **4/4 `CONTRACT_INVARIANTS_PASS`**（现有容器与干净卡容器各一次） | `coninvariants_biren_20261230.*`、`clean2_coninvariants.*` |
| 最小算子 | ordinal 0/1 各 `512.0` | `op_ab_ord0.log`、`op_ab_ord1.log` |
| 职责响应审计 78 项 | 覆盖轮 **60/1/17**；正确注入轮 **61/0/17 `DUTY_RESPONSE_PASS`**（干净卡容器同值） | `duty_audit.*`、`current_duty_audit.*`、`clean2_duty_audit.*` |
| 多流 8 项 | 覆盖轮 **7/8 `STREAM_SEMANTICS_PARTIAL`**；正确注入轮 **8/8 `STREAM_SEMANTICS_PASS`**（干净卡容器 8/8，S13 不适用跳过） | `stream8.log`、`current_stream_semantics.*`、`clean2_stream_semantics.*` |

上午 10:47–11:16 的受阻项（`infer_cases` 两轮 `rc=124`、`ErrorCode: 100, no device`、
`import torch_br` 挂死）本轮不复现；`import torch_br` 初始化实测需 12–35s，
normal exit 与 `os._exit(0)` 两路均 rc=0（29s/35s）⇒ 25s 上限的 124 属手册坑 21 同族的参数上限假失败。
上午与下午是同一容器、同一选卡参数但宿主卡状态不同，因此只说「受阻项未复现、判定线转绿」，不推根因。

---

## 2. 官方 Host driver 前置说明（可归档事实）

机器上**没有厂商的 README / release notes / 安装手册**，只有安装包元数据与脚本；
以下均为 12-30 实测抄录，可充当「宿主侧前置说明」的事实部分，官方文档仍需提供方补。

| 项 | 实测值 |
|---|---|
| 驱动包 | `BIRENSUPA Driver`，`project_version=1.12.0.0.rc1`，`inner_version=T200P001B25313` |
| 构建信息 | `OS: ubuntu-18.04`、`CPU ARCH: x86_64`、`GPU ARCH: br100`、`Build ID: 25313`、`Build Date: 20260716` |
| 安装时间 | `install_time=Mon Aug  3 04:57:55 AM UTC 2026`，`status=completed`（`driver/scripts/init_install.info`） |
| 组件版本 | `brmsg 1.12.0`、`biren-smi 1.12.0`、`brumd 1.12.0`；内核 `biren.ko 1.12.0`（DKMS 路径 `/lib/modules/5.15.0-119-generic/updates/dkms/biren.ko`，`srcversion B00E10941AE6477BEDA6F05`） |
| 容器运行时 | `container-toolkit 2.1.0`；`/etc/docker/daemon.json` 为 `default-runtime: biren`，`path=/usr/local/birensupa/container-toolkit/biren-container-toolkit/bin/biren-container-runtime`，`data-root=/data/docker` |
| 注入方式 | `brsw_set_env.sh` 的 `INCLUDE_LIST`/`LIBRARY_LIST` 覆盖 `sulib/include/sudnn`、`supa/include` 等；`PYTHONPATH` 注入 SDK 四项（见 `MANIFEST.md`） |
| 容器侧前提 | 不传 `--device`（`HostConfig.Devices=[]`），由 `biren` runtime 注入；选卡只走容器 `-e BIREN_VISIBLE_DEVICES=<设备节点序号>`，进程内改会挂 |

**两套版本口径**：宿主驱动/BRSMI/SUPA 为 `1.12.0`，容器内注入的 SDK 是
`1.10.0.0-24145.lkg`（`libsudnn.so.1.10.0`、`br_generator/python36/` 均在其下）。
这两套数字不能当作「已核对版本匹配」。

---

## 3. 镜像基座与 `dev/images` case 判定

| 事实 | 值 |
|---|---|
| 定档 tag | `birensupa-smartinfer-vllm:26.07.09-py310-pt2.8.0-vllm0.21.0-c066s001t001b24145-br1xx` |
| image id | `sha256:081634a335d4…` |
| `RepoDigests` | **`[]`**（本地镜像无 registry digest） |
| 层之和 / `docker images` 显示 | 14,550,318,790 B / 17.5 GB（两口径，手册坑 7） |
| `Created` | 2026-07-09 |
| 容器内栈 | Python 3.10.12、`torch 2.8.0+cpu`、`torch_br 1.8.7.20800+br1xx`、`triton 3.6.0`、`SUPA` 2 卡（现有容器）/ 1 卡（干净卡容器） |
| 依赖链五判据 | `torch.supa`、`torch_br`、`sccl`（`torch_br/__init__.py:179`）、`<vllm_br.platform.SUPAPlatform>`、`triton 3.6.0`；`flag_gems` / `vllm_fl` / `flagcx` 无 pip 记录 ⇒ P800 的 `vllm-plugin-FL → flag_gems → triton` 断链在此不适用，但 SUDNN 另有编译期依赖 |

对照 `dev/images/CASE-TEMPLATE.md` §1–§2 与现行四家的 case：正式 case 要求
`Dockerfile.repro` / `build.sh` / `REBUILD.md` / `image.baseline.yaml`（含 `base_image.digest`、`image.recipe`）/ `demo/` 等，
并由 `dev/lib/up.sh --strict` 机器核对。壁仞当前 **无 digest、无重建配方、无 `dev/images/<name>/v<N>/` case、
未入任何锁**，且按挂起口径不排期 ⇒ **判定：不建 case、不入锁、不写 `image.baseline.yaml`**，
只归档上述事实快照与 `MANIFEST.md`。

**若日后解挂，需提供方先补 4 项**：① 官方 Host driver 前置说明与版本匹配口径；
② 镜像可归档 digest 或 registry 来源；③ 重建配方（`Dockerfile.repro` / `REBUILD.md`）与 `env.baseline.yaml`；
④ SUDNN `br_generator` 所在 SDK 的装配说明（哪一层负责注入）。补齐后才有条件按 `CASE-TEMPLATE.md` §4 清单建 case。

---

## 4. `br_generator` 归属与 C5 / S13 的 A/B 定性

**归属（已钉死）**：`/usr/local/birensupa/sdk/1.10.0.0-24145.lkg/sulib/lib/br_generator`
是一个 **namespace package**（`import br_generator` 后 `__file__=None`，`__path__` 指向该目录），
内含 `python36/` 标准库副本，供 SUDNN 运行时初始化内嵌 Python 生成 kernel。
同目录 `libsudnn.so.1` / `libsudnn.so.1.10.0` 属同一 SDK；`SudnnPlanBuilder.h:667` 的报错链来自 `torch_br`。
⇒ **属厂商 SDK / 镜像装配层，不属设备上下文本层，也不属 `flag_gems` / `triton` 依赖链**。

**机制**：`brsw_set_env.sh` 注入 `PYTHONPATH` 的 `sulib/lib` 项使 `br_generator` 可导入；
14:15 复验脚本用 `export PYTHONPATH=/tmp/dc_proto_20261230/prototype` **覆盖**了注入，
于是 `ModuleNotFoundError: br_generator` → `Failed to init python` → `[Kernel] FAILED to compile` →
`SudnnPlanBuilder.h:667 ErrorCode: 6`，C5 FAIL。

**A/B 交替（16:37–16:43，不改判据、只改执行参数）**

| 轮 | PYTHONPATH | C5 | 多流 8 项 |
|---|---|---|---|
| 1 | 覆盖 | **FAIL**（`SudnnPlanBuilder.h:667`） | — |
| 2 | 追加 | `[OK]` | — |
| 3 | 覆盖 | `[OK]` | **8/8 PASS**（35s） |
| 4 | 追加 | `[OK]` | **7/8 PARTIAL**（129s，S13 与退出期 `ErrorCode: 46`） |

环境探针：覆盖模式 `ModuleNotFoundError: No module named 'br_generator'`；
追加模式 `_NamespacePath(['/usr/local/birensupa/sdk/…/sulib/lib/br_generator'])`。
**四轮不单调** ⇒ 按判据纪律，不把「改前 FAIL 改后 PASS」当根因：
覆盖注入是明确的执行参数缺陷，但 C5/S13 的异常还与共享机用卡状态同变
（同期 `card_5` 32384 MiB→0、`card_7` 0→3648 MiB），**不归因单一根因**。

**正确坐标下的读数（16:45–16:50）**

| 坐标 | conf6 | 不变式 | 审计 78 项 | C5 | 多流 8 项 |
|---|---|---|---|---|---|
| 现有容器（`5,7`，2 卡，追加 + 修后工具） | 6/6 | 4/4 | **61/0/17 PASS** | `[OK]` | **8/8 PASS** |
| 临时容器（只绑 `card_5`，1 卡，追加 + 修后工具） | 6/6 | 4/4 | **61/0/17 PASS** | `[OK]` | **8/8 PASS**（S13 因可见设备数=1 不适用跳过） |

临时容器参数：`--network host --shm-size 32g -e BIREN_VISIBLE_DEVICES=5`，
`privileged=false`、`HostConfig.Devices=[]`（禁传 `--device`），跑完 `docker rm -f`；
既有容器 `dc-biren-hliu553` 全程 `Up`、未停未重建。
首轮临时容器用修前原型副本的三项 `AttributeError: 'sys.flags' object has no attribute 'safe_path'`
已按失败轮留档（`clean_*`），并据此把修后 5 文件覆盖进去补跑，不构成卡可用性对照失败。

---

## 5. `card_5` 节点重建追查（只读）

| 时间 / 对象 | 实测 |
|---|---|
| 13:59:19 | 宿主 `/dev/biren/card_5` 的 atime/mtime/ctime 全部刷新；其余 7 张为 12-16/17/22 |
| 宿主节点 | `dev=5 inode=1696 rdev=1fc,5`（508,5）；`card_7` `inode=1686 rdev=1fc,7` |
| 我方容器内 | `dev=58 inode=12 rdev=1fc,5`（12-16 16:32 创建）、`inode=13 rdev=1fc,7` ⇒ **rdev 与宿主一致**，是容器启动时 mknod 的独立 devtmpfs 节点 |
| 13:59:19 厂商运行时日志 | 只有 6 行 `level=info` 的 `ps --format json`（容器 `cee4db9d…`）；13:59 全窗口 408 行均 `level=info`，**无 error / reset / 设备增删** |
| 14:01:43–14:01:58 | 3 个新容器 create，伴随 `warning: libbiren-ml.so.1.12.0 already mounted, mount brml skipped` 等注入警告 |
| 可读日志边界 | `sudo -n` 需要口令 ⇒ `/var/log/{syslog,kern.log,auth.log}` 与 `system.journal` 无权限；`dmesg -T` 空；`docker events` 该窗口无事件 |

**结论**：唯一确证是「宿主 `card_5` 节点的 inode/ctime 变化」，其 `rdev` 未变、容器内 `rdev` 一致，
因此**不能把「容器内仍是旧节点」推成「节点失效、复跑必须重建容器」**；干净卡临时容器复跑全绿也印证容器侧注入正常。
13:59 是否人为复位/驱动重载，可读日志无证据，**仍需提供方确认**（`sudo dmesg` 与 journal 需管理员权限）。

---

## 6. 工具侧 Python 3.10 兼容修法与证据归档纪律

工具 5 处 `if not sys.flags.safe_path:`（`prototype/scripts/duty_response_audit.py` 与
`prototype/probes/` 下 4 个探针）在镜像 py3.10.12 上直接 `AttributeError`。
本轮在个人分支统一改为 `getattr(sys.flags, "safe_path", False)`；同步公共分支时发现
`dev-1.0` 已由寒武纪方向（其镜像同为 py3.10）以 `getattr(sys.flags, "safe_path", 0)` 加注释
`# py3.10 无该标志（寒武纪镜像 Python 3.10）` 修了同样 5 处，两者布尔等价，
**合并冲突按「保留公共分支已有结论」处理为后者**，不重复引入差异。
`compile()` 语法校验 5/5 通过、无 `__pycache__` 残留。发包仓 `main` 只放 `runtime/`，不含这些工具文件，无需同步。
`PPU/probes/baked_acceptance.py` 另有 2 处同族用法，但其运行环境为 py3.12（`safe_path` 存在），按最小变更本轮未改。

归档纪律已补齐：`BR0/probes/.gitignore` 开 `!*.log`；`EVIDENCE_INDEX_BR0.md` 建索引；
`biren_recheck_20261230_out/MANIFEST.md` 记坐标与复现入口；
为矩阵正则补的 4 组**逐字副本**别名（`confinfer6.*`、`stack_survey_20261230.log`、
`coninvariants_biren_20261230.*`、`regress_pythonpath_ab_20261230.log`）均不改动判定。
补正后 `onboarding_evidence_matrix.py BR0` 的 ✅ 为
S1–S6、S11、S14、S15、S17、S18、S20、S23、D2；剩余 ❌ 已在索引 §3 逐项归类为
「命名差异（D1）」或「按挂起口径不排期的真缺（S7/S8/S9/S10/S12/S13/S16/S19/S21/S22）」。

---

## 7. 边界与未关闭项

- 挂起口径不变：训推两腿、服务化、错误闭环、A2 多卡压测、图捕获 V2 / 流配额 / 调度效果等仍不排期。
- **不声明 8 卡可用**（`brsmi` 正常 ≠ 卡可用，本轮只在 1 卡/2 卡坐标跑设备侧判据）、不声明性能、不声明服务化可用（只验到平台对象存在）。
- 不把 `RepoDigests=[]`、两套 SDK 版本、宿主与容器节点 inode 差异说成「已核对匹配」。
- 仍需提供方：13:59 `card_5` 节点变化原因、官方 Host driver 说明与版本匹配口径、镜像 digest/重建配方、SUDNN 装配说明。
- 本轮未改 `dev/images/`、未改锁文件、未动既有容器配置；改动仅在协作仓 `dev/device-context/BR0/`，
  `prototype/` 的 5 个工具文件与公共分支既有修法合并为同一版本，未引入新差异。
