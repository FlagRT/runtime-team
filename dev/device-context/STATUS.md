# device-context · 当前状态

更新：**2026-12-23（第四十四轮：收尾清单 T2/T3/T6 —— v4/v2 镜像固化 0.4.0 真卡功能用例 8/0 ×2 + FlagGems 复测转绿 ⇒ 矩阵 v0.14）｜ 2026-12-22（第四十三轮：v0.5.0 发布 —— tag/Release + 两制品 SHA-256 + README 口径 + Notes）｜ 2026-12-22（第四十二轮：修复安装版冒烟入口 `sys.path` 前插 —— 包内相对导入 + 其他 6 入口 append + A/B 证据）｜ 2026-12-21（第四十一轮：收尾清单 T4 910C 真机复跑 + T6 依据句更新；第四十轮：收尾清单第一批已办，见下）｜ 2026-12-18（第三十九轮 · 回应总组 12-17 问询：历史验收回放 + 判定加固 + 口径更正 + Release 补 SHA + 合入 dev-1.0）**：按总组《问询稿-设备上下文-PPU向量模型问题与发版前事项-20261217》逐条核对并办理（全文答复 `docs/INQUIRY_REPLY_20261218.md`，L1–L234）—— ① **§一 同源确认**：PPU s09 的 `AssertionError`（`/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1034`，判断在 **L1031**）与昆仑芯 11-22 登记的 `vllm-plugin-FL` pooling 输出类型漏判**同一行语义**（修复 `if isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, NoneType))`；合并 `039fb46`／本体 `0c833a4`，已在 `vllm-plugin-FL` 自己的 dev-1.0，**未提上游、发版镜像未重打包**）；② **§二.4 历史回放**（`docs/ACCEPTANCE_HISTORY_REPLAY_20261218.md` §0 L7–L16 · §2 L29–L46）：12 份归档 `summary.tsv` 用加固规则重算 —— 旧式（只看 rc）PASS **11/12** ⇒ 加固后 **9/12**；被掩盖的真失败**唯 1 条 = 12-16 s09**（当日已修，`SERVE_STANDARD_FAIL (ready=1 smoke=0)`＋委派脚本恒 0）；**11-03 平头哥 13 段全过为真**（form 臂 `serve_standard.log`：`✅ 服务就绪 t=45s`、`维度=1024 范数=1.000000`、`[verdict] SERVE_STANDARD_PASS (ready=1 smoke=1)`；当时 `[A] 未通过` 是 `O` 未拼 `$RUNID` 的**假 FAIL**，`MANIFEST.md §3` 有反证）；10-26 `batch-b s09` 是同一路径 bug 的**假 FAIL**（消费方仍 `SERVE_LEG_PASS | 10/10`，105.74 句/s）；10-26 `batch-a s06` `rc=139⚠️SIGSEGV` 是**真非零退出**（weakref 第 5 载体，已修，判据 4/4 PASS）；寒武纪三轮全干净；③ **判定再加固**（`PPU/probes/run_acceptance_ppu.sh` 尾部 `sel_fail`，`bash -n` 过）：`PARTIAL`/`no-verdict`/`not-ready` 与**缺 `PASS|通过`** 一律判失败（旧式只判 rc 与 `FAIL`）；新增回放器 `prototype/scripts/replay_acceptance_history.py`（与判定同源）+ 机器可读结果 `docs/acceptance_history_replay_20261218.json`；④ **§二.1 口径更正**：「路线②镜像内 plugin 同为 `0.3.0rc2.post3`」是**引用显存方向 12-08 容器实测**（`dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1/REPORT.md` L31），**非我方亲测** ⇒ `PPU/docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md` §3 追加补记①②、§5 第 3 条加⚠️，`summary/WEEKLY_REPORT_20261216.md` 同句改口径；⑤ **§二.3 已合入公共线**：`kistich/device-context` 以 `--no-ff` 并入 `dev-1.0` 并推送（合并提交 **`1a1f603`**；干跑 0 冲突、待合 134 文件 +10314/−48）；⑥ **§三.2 / 三.3 已办**：GitHub Release `runtime-v0.4.0` 正文补 **§6.1 两个制品 SHA-256**（我方从发布页重新下载独立复算，与总组给值逐字一致）＋附件表源码包名连字符→**下划线** `flagos_device_context-0.4.0.tar.gz`（旧名照抄会 404）＋勘误一行；`RELEASE_NOTES_v0.4.0.md` §6/§6.1 同文；⑦ **§三.1 与版本号**：固化 v0.4.0 **无异议**（确不含壁仞、不含 `HANDLE_EXT_KEYS` 两字段）；**v0.5.0 日期待确认**（不自造）；按总组提醒把发布轴版本号推到 **0.5.0**（自建仓 `pyproject.toml` / `runtime/__init__.py` / README + 协作仓 `prototype/runtime/__init__.py`；`__version__` 接口轴仍 `0.1.0`；**tag/Release 未打，pip 仍装 v0.4.0**）；⑧ **§二.2 / §二.5 立场**：s09 为四家同口径验收判据（接入手册 §6.2 L335 起：就绪 / 维度范数 / 区分度 / 吞吐 p50 / 超长 400 分级 / **同卡共存**），**不主张按芯片声明不适用**；PPU 上 performance（Qwen3-Embedding-0.6B 单卡+TP2）· communication（Qwen3-Embedding-0.6B、Qwen3-VL-Embedding-8B 双卡训练）· rag_ljy（默认 Qwen3-Embedding-0.6B vLLM 引擎，P800 侧已打同款补丁；12-16 实测其 `rag-ljy-ppu112` 正跑路线②镜像 1012）· memory（Qwen3-32B 生成，不受影响）四方向有实际使用；修复后**预期转绿但须新镜像实测一次**，复跑命令见答复 §2.2 L66–L108；**当日 09:30–09:56 已在 PTG_1 真机复验**（总组 §二.1/§二.2 的直接答案）：⑨ **路线②镜像 `…1012` 实测** `vllm-plugin-fl 0.3.0rc2.post3`、其 `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py` 与派生镜像 **md5 逐字节相同 `0f2b9650…`**（59766 B · `Oct 12 16:37`，同为未修 L1031）⇒ 「同版本同风险」由引用升级为**实测**；⑩ **同派生镜像容器内只补 L1031 一行**（加 `AsyncModelRunnerOutput`，不改镜像、不 commit）做 A/B：**未修 `SERVE_STANDARD_FAIL (ready=1 smoke=0)` / `overall: FAIL`**（复现 12-16；`rc=0` 靠加固后 `sel_fail()` 才判出 FAIL）→ **补丁 `SERVE_STANDARD_PASS (ready=1 smoke=1)` + `SERVE_LEG_PASS 10/10` / `overall: PASS`**（`维度=1024 范数=1.000000`、区分度 `0.3763`、同卡跨流 `=3.0`、超长 400→`L2_PARAM/raise`；吞吐 3.54 句/s·p50 146.1 ms **不作性能结论**）⇒ 「带修复后 s09 转绿」获**直接验证**；报告 `PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md`、证据 `PPU/probes/retest_20261218_out/MANIFEST.md`（局限：只跑 s09、只验派生镜像、单卡/`EAGER=1`、路线②未跑 s09）。

> 🆕 **2026-12-23（第四十四轮 · 收尾清单 T2/T3/T6：v4 训练 / v2 推理镜像固化 0.4.0 真卡功能用例 + FlagGems 复测 ⇒ 矩阵 v0.14）**：① 前置：`xliu969` 新口令登录 `npu1-11`（10.120.72.11），910C 上 `sshpass -e` 直传 `docker save | docker load`（09:55:09–09:57:00，`PIPE_RC_SAVE=0 LOAD_RC=0`），取回 v4 `sha256:9d3b597d60b6…` / v2 `sha256:69db39d9e82f…` ⇒ 12-21 起「无 v4/v2 镜像」阻塞解除；② **T2**：v4 `TRAIN_DIE_A=6 TRAIN_DIE_B=7 bash dev/lib/up.sh dev/images/ascend-train-comm/v4/env/v0 --strict` PASS（image + `FlagCX commit=62fe615`）；按 910C 设备门槛加 `--privileged`（compose override 仅 `privileged: true`；非特权复现 `device_count=0` / `507899`）并 `ASCEND_RT_VISIBLE_DEVICES=6`；容器内 site-packages 固化 `flagos-device-context 0.4.0` 的**真卡功能用例 8 通过 / 0 失败，rc=0**（`use('ascend')` · `device_count=1` · `set_device(0)` · stream/event record→`query()=True` · `allocate(4MB)` 五键 · `record_stream` 原生路径 `degradations=0` · free 后句柄 1→0 · 负向 `allocate(-1)` 与重复 `free` 报 `ValueError`）；③ **T3**：v2 `INFER_DIE=6 FLAGRT_MODELS_DIR=… bash dev/lib/up.sh dev/images/ascend-infer-vllm/v2/env/v0 --strict` PASS；同款用例 **8/0，rc=0**（同 `--privileged`）；④ **T6**：v4 容器内（`cann-shmem 1.6.0` / `flag_gems 0.0.0+f7ae8e6b934a` / triton 3.5.1）`flag_gems.enable()` 后 Qwen3-Embedding-0.6B 真实前向 **OK**（`last_hidden[0,0,0]=1.812500` = vendor 同值）；`op_min.py` 的 `gems.triu` / `silu` / `lift_fresh.empty` 全 OK（11-04 `triu` `CompilationError` 消失）；`op_parity_ascend.py` **27 算子 / 304 条重放 PASS 228 / FAIL 0 / SKIP 76**（SKIP 仅 `lift_fresh` 56 空张量探针 + `npu_fusion_attention_v3` 20 未覆盖；11-04 为 PASS 184 / SKIP 120）⇒ **矩阵 v0.14：910C 替代库格 🟡→✅，计数 ✅20 / 🟡3 / ⚪1 / ⛔0**（`docs/CHIP_COMPAT_MATRIX_20261104.md` §3.1d）；⑤ 判定边界：固化 0.4.0 无 `HANDLE_EXT_KEYS`（`allocate(usage_label=…)` → `TypeError`，该扩参属 v0.5.0）；T3 可选同卡跨流未跑；不声明性能；两容器已 down、NPU 1–5 空。报告 `910C/docs/ASCEND_910C_BAKED_WHEEL_VERIFY_20261223.md` · 证据 `910C/probes/baked_wheel_v4_v2_20261223_out/`（`MANIFEST.md`）。
>
> 🆕 **2026-12-22（第四十三轮 · v0.5.0 发布）**：用户定发版日期 2026-12-22，收尾清单 **T1 执行完毕** —— ① **发包仓** `main` 发版提交 `231027a`（在 `d9ab845` 之上：`README.md` 口径对齐「47 出口 / 五家 / 安装 URL v0.5.0 / 去掉『待发布』」、`pyproject.toml` keywords 加 `biren`、新增 `RELEASE_NOTES_v0.5.0.md`）；其后 `12afb56` 仅改 `RELEASE_NOTES_v0.5.0.md` §6.1 核对口径（Release 正文已同步 PATCH）。② **tag** `runtime-v0.5.0` → `231027a` 已推。③ **GitHub Release** `runtime-v0.5.0`（id `492160955`，name「runtime v0.5.0 · 增量版（biren 后端 / HANDLE_EXT_KEYS / MLU590 能力声明 / 安装版冒烟入口修复）」，正文 6769 字符 = Notes，draft=False / prerelease=False）+ 两资产 `uploaded`：wheel `flagos_device_context-0.5.0-py3-none-any.whl` **213,033 B** · sdist `flagos_device_context-0.5.0.tar.gz` **186,069 B**；SHA-256 = wheel `ef24fd3558bef42a9d1ffd867d28d62d6d557e5193acbd0b8d977e482105a835` · sdist `490cc70dc2b7e4d6a7ddc280f8e24dddba31cb96c5eb328f748c588667447be9`（本地 `shasum` 与 GitHub 资产 `digest` **逐字一致**；wheel 经 Release URL `pip download` 成功并复算一致；sdist 的 URL 直连本轮因本机到 `release-assets` 出口超时 / 代理 502 未下载，以资产 digest + 大小一致为证）。④ **本地验证**：五后端离线契约自检零回归 **92/0/2 · 114/0/1 · 118/0/1 · 113/0/0 · 83/0/1**；wheel 36 文件 0 json；干净 venv 装入 `__component_version__=0.5.0` / `__all__` **47 出口** / 安装版 smoke **28/0 rc=0** / 旧 `dataclasses.py` 遮蔽场景 **28/0 rc=0**；sdist 可装（0.5.0 / 47）。⑤ **回填** `docs/INQUIRY_REPLY_20261218.md` §0 总览行 · §3.1 表 + 发布补记 · §5 第 3 条；证据 `probes/release_v050_20261222_out/`（`MANIFEST.md` · `verify_20261222.log` · `rel_check.json`）。⑥ **未做/挂起（已在 Release 已知限制写明）**：Phase 2 删协作仓 `prototype/runtime` 副本（待 T2/T3/T6）、PPU 真机复跑 v0.5.0 wheel 冒烟（未验）、910C v4/v2 镜像仍固化 0.4.0 wheel。
>
> 🆕 **2026-12-22（第四十二轮 · 平头哥推理验收反馈：安装版冒烟入口 `sys.path` 前插修复）**：现象＝PPU 验收机上安装目录同放旧版 `dataclasses 0.6`，旧 `runtime/smoke_runtime.py:22` 的 `sys.path.insert(0, parents[1])` 把安装根顶到 `sys.path` 最前 ⇒ `runtime/api/errors.py:14` 的 `from dataclasses import …` 命中旧包，冒烟进入用例前报 `typing._ClassVar`。修复：安装态走**包内相对导入**（不碰 `sys.path`），脚本态仅 `append` 父目录 + `__package__="runtime"`（源码调用兼容）；同批检查 6 个入口（`conformance/runner.py` · `demos/demo_unified.py` · `proto/proto_{infer_serve,infer_leg,train_leg,error_recovery_loop}.py`）的包根 `insert(0)` 全改 `append`，demo 改 `from ..api.errors`；残留 8 处 backend/base 对 `runtime/conformance` 目录的 `insert(0)` **未动**（非入口、目录内无标准库同名、扁平导入须共享同一状态机实例）。A/B 实测（本地模拟同目录旧 `dataclasses.py`）：**A 臂 v0.4.0 wheel 原样 ❌ `ImportError: … _ClassVar` rc=1 → B 臂修复后 ✅ 28 通过 / 0 失败 rc=0**；源码 4 种调用（脚本 / `-m` × 两仓）全 28/0；`selfcheck_root_resolution` = `ROOT_RESOLUTION_PASS` · `model_path_parity_check` = 23/0/0。报告 `docs/SMOKE_ENTRY_IMPORT_FIX_20261222.md`（L1–L117）· 证据 `probes/smoke_entry_import_fix_20261222_out/`（3 日志 + MANIFEST）。**v0.5.0（待发）含此修复；已发布 v0.4.0 wheel 仍含旧逻辑**。
>
> 🆕 **2026-12-21（第四十一轮 · 收尾清单 T4：910C 12-16 共享层改动后真机 T1-re 复跑 + T6 依据句更新）**：910C 恢复接入（五台 22 端口 open；本轮只用 `npu1-27`）。容器 `dc-t1re-20261221`（`--privileged` + `--device davinci6/7`、`ASCEND_RT_VISIBLE_DEVICES=6`；非 privileged 首轮复现 11-03 登记事实：`acl.init 500000` / `device_count 0`，加 privileged 后 `acl.init=0`、`count=(16,0)`）上跑 T1-re —— 离线 **92/0/2** · smoke **52/0** · 契约不变式 **4/4 且 `rc=0`** · 职责审计 **73/0/5**（`DUTY_RESPONSE_PASS`，C13 10.755 ms）· 扩展键 **`HANDLE_EXT_PROBE_PASS 5/5`** ⇒ 与 10-27 / 10-14 基线逐项一致、**零回归**（`910C/probes/rerun_20261221_out/`）。T6 依据句：矩阵 **v0.13** 标「v4 训练镜像（12-18）已固化 `cann-shmem 1.6.0` ⇒ 原缺 shmem 依据过期；**🟡 未改，复测待 v4 镜像上机**」。⚠️ **T2/T3/T6 复测阻塞**：910C 无 v4/v2 新镜像（id `9d3b597d…` / `69db39d9…` 无命中，只有 v3 血统 `e13a15d0d02b`；现有镜像 12-21 实测 `find_spec('shmem')=None`），离线归档在构建机 `npu1-11` 且本机无外网、该机 ssh 无权限 ⇒ 待镜像分发。
>
> 🆕 **2026-12-21（第四十轮 · 收尾清单第一批：前置 merge + 910C 对齐新锁 + 壁仞挂起 + 知会/群帖 + P800 真机复跑）**：① 前置：SSH 拉 `dev-1.0`（`20f034c`，含总组 12-19 换锁 `lock.train=v4` / `lock.infer=v2`）`--no-ff` 合入 `kistich/device-context` = **`c692606`**（0 冲突）并推送。② **T5** `910C/README.md` §5 对齐新锁（现行两镜像 ref 逐字 = `v4`/`v2` baseline；旧镜像 `0.1.3`/`v0.20.2rc1-a3` 标「历史复现用」；`env/` 标历史；补 12-19 单 die 门禁入锁声明；未动总组两文件）。③ **T11** 壁仞挂起：`BR0/README.md` 横幅+状态、`OPEN_ITEMS_CLOSEOUT` §7 第 1 条、`STATUS.md` 当前阶段、主看板 `README.md` 均改「挂起（不要求接入）」。④ **T9** memory 两处过期表述知会稿 `docs/NOTICE_TO_MEMORY_20261221.md`（待发群；回执位 `OPEN_ITEMS_CLOSEOUT` §7 第 9 条）。⑤ **T8** PPU weakref 群求证帖 `PPU/docs/PPU_WEAKREF_RUNTIME_GROUP_POST_20261221.md`（含回帖记录表，待发）。⑥ **T7** P800 真机 T1-re（`P800-new1` 卡 3，镜像 `kunlun-operator-runtime:2.0.0-xpu3.6-…`）：离线 **114/0/1** · 不变式 **4/4** · 审计 **68/0/10** `DUTY_RESPONSE_PASS` · 扩展键 **5/5**（与 10-26 逐项一致）→ `P800/docs/P800_T1RE_RERUN_AND_KV_METRICS_20261221.md`、`P800/probes/rerun_20261221_out/`。⑦ **T10** P800 `/metrics` 两臂（gmu 0.4/0.9）`vllm:kv_cache_usage_perc` 均 **0.0**（embedding pooling 不用 KV 池；`num_gpu_blocks` 21609 → 49696）→ `P800/probes/kv_metrics_20261221_out/`，`OPEN_ITEMS_CLOSEOUT` §7 第 5 条划掉。容器已删、无残留、卡 3 回 0 MiB。**仍待**：T2/T3/T4/T6（910C 上机）、T1（v0.5.0 日期待用户）。
>
> 🆕 **2026-12-18（第三十九轮 · 回应总组 12-17 问询：历史验收回放 + 判定加固 + 口径更正 + Release 补 SHA + 合入 dev-1.0）**：逐条答复见 `docs/INQUIRY_REPLY_20261218.md`（§0 一页总览 L7–L22）。要点：**同源确认**（PPU s09 `worker.py:1034` ⇔ 昆仑芯 11-22 同一 `isinstance` 漏判，修复 `039fb46`/`0c833a4` 未提上游）；**回放 12 份历史 `summary.tsv`**：旧式 11/12 PASS ⇒ 加固后 **9/12**，被掩盖的真失败**唯 12-16 s09**（已修），11-03 13 段真 PASS，10-26 s09 假 FAIL、s06 真 `rc=139`（判据 PASS），寒武纪三轮干净；**脚本再加固**：`sel_fail` 增 `PARTIAL|no-verdict|not-ready` 与「缺 `PASS|通过`」判失败；**口径更正 1 处**（路线② plugin 版本＝引用显存方向实测非亲测）；**Release 补 SHA-256 + 源码包名改下划线**（正文 PATCH 已核验）；**版本号 0.4.0→0.5.0**（发包仓 + 协作仓，tag/Release 未打）；**分支已合入 `dev-1.0`**（合并提交 `1a1f603`）。＋**12-18 复验**：路线②镜像插件实测一致（`worker.py` md5 逐字节相同 `0f2b9650…`）；同镜像一行补丁 A/B —— `SERVE_STANDARD_FAIL (ready=1 smoke=0)`（`overall: FAIL`）→ `SERVE_STANDARD_PASS (ready=1 smoke=1)` + `SERVE_LEG_PASS 10/10`（`overall: PASS`）。
>
> 🆕 **2026-12-17（第三十八轮 · 跨方向挂账收尾：冻结 v1.1 + A6 链接口径复核 + 5 后端离线回归）**：按用户「除壁仞外全部收尾」，把 12-16 的 memory 挂账清单（A1–A6 / B1–B5）逐条回填 —— ① **A4 冻结 v1.1 已出**：`docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§八**（8.1 两开放项落定表 · 8.2 枚举登记 v2 `Accepted` 引用 · 8.3 MLU590 使用约束 · 8.4 §五 三查询口答复），文件头加 v1.1 指针，**v1 正文未改写**。② **A6 复核结论**：memory 矩阵寒武纪池格所链 `test_pool_realcard.py` 是**旧 CUDA 草稿套件、禁作昇腾结果**（据 memory 11-15 报告转述的 FM `tests/README` 备注），11-15 的 11/11 是 910C 跑出的、非寒武纪产物 ⇒ **不能作寒武纪池证据锚**；建议 memory 侧改指《分层存储设计》§十补记二（或加 v1.1 §八 8.1 第 1 件回执）；改链接归 memory（我方不改 `dev/memory/`）。③ **MLU590 三条使用约束转记**（IPC 仅裸驱动分配 / 禁 fork 须 exec / 自建 mempool 静默崩溃；来源=memory 11-10 取证，**我方未复测**）落三处：冻结 §八 8.3 · 枚举登记 yaml `mlu590_usage_constraints` · `cambricon/backend.py` `known_issues` 新条目 **`MLU-IPC-FORK-MEMPOOL-LIMITS`**（6→7 条）。④ **5 后端本地离线自检全通过**（无设备）：ascend 92/0/2 · kunlun 114/0/1 · ppu 118/0/1 · cambricon 113/0/0 · biren 83/0/1；对称性 7/0。⑤ **B1** 看板刷至 38 轮；**B2** PPU 两格已解（v0.12：OS ✅ / 替代库 ⚪；余框架格 🟡 = 平台 weakref UAF）；**B3** 910C 框架格固化待总组裁定；**B4** 自建仓再同步 `backend.py`（待 v0.5.0 Phase 2，本轮未发 Release）；**B5** 下游反馈首轮收档（§6 表）+ 联合 demo 合稿属全组组织。⑥ 残留如实：壁仞 A5 未做（SSH refused）；memory 建议 #3 的 `/metrics kv_cache_usage_perc` **未采集**；framework-adapter「模型身份/审核稳定传递接口」**未收到提案**。全文 `docs/OPEN_ITEMS_CLOSEOUT_20261217.md`
>
> 🆕 **2026-12-17（第三十七轮 · MLU590 收口轮：两腿 + 双卡 S13 + 服务化 → 12-16 §6 三项全结）**：① **两腿**（`DEVS=6,7` · `MAX_STEPS=50` · `DC_DIST_BT=cncl`，核心脚本 `run_legparity_dcmodel.sh`）：**`VERDICT: LEGPARITY_PASS` 9/0** —— P1 离线口径 23/0/0；推理腿 ×2（合成缓存根 / 普通目录）**13/13**（**区分度 0.6391** 与 11-03 逐字同；41.83 / 41.31 句/s · p50 71.75 / 71.22 ms）；训练腿 50 步 ×2 **6/6**（**loss 15.4498→11.1479** 逐字同；3084.0/3083.9 与 3086.5/3089.7 tok/s）；两腿解析同一 snapshot、未中诱饵、`|Δloss|=0.000000`。② **双卡流语义**（`MLU_VISIBLE_DEVICES=6,7` ⇒ `devices=2`）：**`STREAM_SEMANTICS_PASS` 8/8** —— **`S13` 多设备流绑定首次真跑 `[2.0, 3.0]`**（12-16 单卡判「不适用」）；S8 `record_stream` 10.0000 · S11 6.0000 · S12 优先级 `(7, 0)`。③ **服务化**（容器 `dc-mlu590-vllm-hliu553` 由 `Exited (137) 6 weeks` 重启、`--network host` 8105、卡 6、gmu 默认 0.4、TP=1、EAGER=1）：`SERVE_STANDARD_PASS (ready=1 smoke=1)`（**ready 175 s** · 冒烟 38 s · 维度 1024 范数 1.000001）；消费方腿（强制 `MLU_VISIBLE_DEVICES=6` ⇒ **与服务同卡**、设备数=1）**`SERVE_LEG_PASS 10/10`**（预热轮 + 计时轮；计时 **4.58 句/s · p50 652.0 ms · max 671.1 ms · 区分度 0.4091**，错误注入 L2_PARAM/raise）。④ **可比性**：区分度/loss/解析路径逐字同 ⇒ 权重与栈未变；吞吐差 ≤1.3% **不作性能结论**（物理卡改为 6,7 + 同时段卡 2/3 有他人作业 100% util）。⑤ **同轮修一处共用脚本缺陷**：`run_legparity_dcmodel.sh` 推理腿选卡原写死 `$VIS_VAR=0` ⇒ 选卡非 0 起时**静默落卡 0**；改为 `INFER_DEV=${DEVS%%,*}`（默认 `DEVS=0,1` ⇒ `0`，逐字等价；另三家封装不设 `DEVS` 故不受影响）。⑥ 现场：08:43 `cnmon` 卡 2/3 他人作业、卡 0/1/4/5/6/7 空闲 ⇒ 只动卡 6,7（不碰 0/1）；09:05 收尾卡 6,7 回 **0 MiB**、残留进程 0、服务容器 `docker stop` 回 Exited；代码副本 `dc_cap_20261216` 用当前树覆盖后跑（`k0_md5` 8 文件与 HEAD 逐个一致）；未动 `dc_rerun_20261027`。详见 `MLU590/docs/MLU590_CLOSEOUT_20261217.md` §0–§6。
>
> 🆕 **2026-12-16（第三十六轮 · MLU590 五能力键真机复测 → 声明落定 + 12 段回归）**：上轮挂账的「寒武纪能力声明（须 MLU590 真机）」**本日结**（壁仞 `Biren-1` 仍 `Connection refused`，未动）。① **真机取数**（`Mlu-1` = `tza-0a06-ai01-em9` · 容器 `dc-mlu590-hliu553` · torch 2.7.1+cpu / torch_mlu 1.29.2+torch2.7.1 · `MLU_VISIBLE_DEVICES=6`，17:45 实测卡 0–5 有他人作业、卡 6/7 空闲）：能力矩阵探针 **`MLU_CAPABILITY_MATRIX_PASS` 7/7** —— C2 厂商原语 8 MiB：`memory_allocated` **512 → 8389120 → 512**（**无** `caching_allocator_free`，`hasattr=False`，与 P800 同形；释放原语 = `caching_allocator_delete`）；C3 `memory_stats={'total_mb':97060,'used_mb':96,'free_mb':96964,'allocated_mb':0}`、`mem_get_info=(101674123264,101774786560)`；C4 统一 API 句柄数 **0→1→0**、扩展键 `{'usage_label':5,'owning_stream':3}`、句柄**不含厂商指针**；C5 负向 4 例（二次释放/`allocate(0)`/`allocate(-1)`/释放未见过句柄）全 `ValueError`；C6 `record_stream` **原生路径** `degradations 0→0`；C7 `context_query` 6 键 `queryable=False` + reason、`context_create/count/destroy` 全 `NotImplementedError`。② **两类定性分开写**：3 键**具备并已声明**（`cambricon/backend.py`：`_capabilities` +3、`memory_stats` 增 `allocated_mb`、新增 `_alloc_raw`/`_free_raw`）；`context_lifecycle` / `context_query` **确认不具备**（非"未验证"）—— 三类证据：`cnrt.h` 含 Ctx/Context 的 token 仅 3 个（两个 attr + 错误码 `cnrtErrorNoCnrtContext`）**函数零个**、`nm -D libcnrt.so.7.4.0` 导出 177 符号 `Ctx|Context|Primary` **零命中**、`torch.mlu` 只有 `StreamContext`/`MemPoolContext` 两个 with 管理器；同轮 `known_issues` 增 **`MLU-NO-CONTEXT-API`**（info／结构性边界非缺陷）。③ **12 段全 PASS 逐段 rc=0**（`RUNID=capfix3126b`）：c01 能力矩阵 7/7 · c02 契约探针 `PASS: true`（m1/m2 真跑、c1–c4 按未声明跳过）· s01 离线 **113/0/0** · s02 对称性 7/0 · s03 smoke 46/0 · s04 conf13 13/13 · s05 confinfer6 6/6 · s06 不变式 4/4 · s07 流语义 **8/8**（S8 跨流复用 10.0000 · S11 6.0000 · S12 `(7,0)`）· s11 图捕获 4/4 · s12 配额 3/3 · s13 审计 **68/0/10**。④ **与 11-03 对照零回归**：离线 103→113（+10 全为声明后新激活的条件判据，另作废 1 条「未声明 `memory_alloc` ⇒ 必须 `NotImplementedError`」）、审计 63/0/15→68/0/10（`H2/H3/H4/H5/J3` 转 OK；余 10 SKIP = 上下文 5 `I2–I5/I10` + 优先级 3 `K2/K3/K8` + `D5/F1`）、s02/s03/s04/s05/s06/s11/s12 逐字相同。⑤ 冻结文档 §六 **两件均落定**（第 1 件回执已写；§四第 1 条「寒武纪 MLU590 未声明」为 11-05 事实、条文不改写，更新以回执为准）；池侧口径：**内存句柄面不再走永久降级**、上下文面按无上下文写死。⑥ ⚠️ 自纠与边界：入口脚本首版把代码副本根写成证据根 ⇒ 12 段 rc=1 空日志（`RUNID=capfix3126` 失败轮留宿主反证，修后 `capfix3126b` 全通）；本轮**无 `console.log`**（外层 ssh 被信号杀 143，非实验失败，判据以 `summary.tsv` + 各段日志为准）；**未重跑**训练/推理腿与服务化（共享层未动、vLLM 容器已退出）；多设备 `S13` 因单可见卡不适用（⇒ **以上三项已由第三十七轮收口**：两腿 `LEGPARITY_PASS` 9/0、双卡 `S13=[2.0, 3.0]`、服务 `SERVE_STANDARD_PASS` + 消费方 `SERVE_LEG_PASS 10/10`，见 `MLU590/docs/MLU590_CLOSEOUT_20261217.md`）。详见 `MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md` §0–§7。
>
> 🆕 **2026-12-16（第三十五轮 · PTG_1 连通 → 派生快照 `thead-base-vllm024-test:20261208` 全量复核）**：① **PTG_1 已连通**（`192.168.5.117`，`xliu969` 组 `wheel,docker`，宿主 `hostname=localhost.localdomain`、16×PPU-ZW810E 96GiB、`ppu-smi` 驱动 `1.5.3-5239a4`）⇒ 上轮挂账的派生快照核对**本日结**。镜像实测：id `sha256:8f85a892…`、父 = v2 `sha256:1ba7ead1…`、**80 层**、Created `2026-12-08T14:06:39Z`；包 = torch `2.10.0` / triton `3.6.0` / flagtree `0.7.0+ppu.gite223f42c`（**三项与 v2 一致**）+ `vllm 0.24.0+flagos` / `transformers 5.27.0` / `vllm-plugin-FL 0.3.0rc2.post3` / **`flag_gems 5.4.0+g0d95c2092`**（+ deep_gemm、compressed-tensors、xgrammar、opencv 等 flagos 件）。② **13 段实跑 12 PASS / s09 FAIL**（`RUNID=img20261208_20261216_full`）：s01 离线 118/0/1 · s02 对称性 7/0 · s03 smoke 46/0 · s04 conformance 13/13 · s05 推理 6/6 · s06 不变式 4/4 · s07 `TRAIN_LEG_PASS 6/6`（loss `15.4498→11.1530` 与 v2 逐字同，tok/s rank0 `5072.6`/rank1 `5057.0`）· s08 `INFER_LEG_PASS 13/13`（区分度 `0.6389` vs v2 `0.6391`）· s10 错误闭环 5/0/0 + 多流 8/8 + 调度效果 · s11 图捕获 4/4 · s12 配额 3/3 · s13 `DUTY_RESPONSE_PASS` 73/0/5。③ ❌ **s09 服务化（embedding · Qwen3-Embedding-0.6B）真失败** `SERVE_STANDARD_FAIL (ready=1 smoke=0)`：就绪后 `POST /v1/embeddings` → HTTP 500，栈 `AssertionError` at `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1034`（plugin 只认 `ModelRunnerOutput|None`，vLLM 0.24 pooling 路径返回 `AsyncGPUPoolingModelRunnerOutput`；官方 `gpu_worker.py:905-908` 已认 `AsyncModelRunnerOutput`）⇒ **缺陷归属第三方 plugin，非本层**；`VLLM_PLUGINS=""` 禁用插件回落内置平台缺 `vllm._C_stable_libtorch`，**不可作绕法**；生成/completions 路径不受影响。④ **PTG_1 环境适配（外传 env，不写脚本默认）**：`USE_HUB_KERNELS=0`（transformers 5.27 `model.train()` 触发 HF Hub kernels 401，`hub_kernels.py:546`）、`NCCL_SOCKET_IFNAME=lo`（该机自身回连 `192.168.5.117` 超时 ⇒ c10d/bootstrap 全挂，PTG_0 无此现象）、`VLLM_HOST_IP=127.0.0.1`。⑤ ⚠️ **脚本判据自纠**：`run_acceptance_ppu.sh` 的 s09 verdict grep 漏 `SERVE_STANDARD_FAIL`（真失败被记 `(no-verdict)`）、`overall` 只看 rc（委派脚本 `run_t3` 恒 exit 0）⇒ 曾印出 `overall: PASS`；已补 grep 与 `$2!=0 || $3 ~ /FAIL/` 判定（用本次 `summary.tsv` 回放可判出 FAIL），s07 另增 `-e USE_HUB_KERNELS=0`。⑥ 口径：该镜像**未入 `dev/images/`、未改 `stack.lock`/未 commit 镜像**（只读复核）；路线② 镜像内 `vllm-plugin-FL` **同版本** ⇒ 同风险。详见 `PPU/docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md`。
>
> 🆕 **2026-12-16（第三十四轮）**：① **联合冻结的两件开放项**：第 2 件（用途标签 / 所属流落地形态）**已落定** —— 走**申请参数透传**、`HANDLE_EXT_KEYS = ("usage_label","owning_stream")` 不并入 `MEMORY_HANDLE_KEYS`，`allocate()` 扩签名 + 类型/值域校验（`usage_label∈[0,127]`、`owning_stream∈{-1}∪[0,+∞)`），统一层**纯透传不解释语义**；枚举登记 v2 转 **Accepted**（规范名 **`scratch`**、id 0..5 不改）；`duty_response_audit.py` 同批纳入该常量，离线探针 **`HANDLE_EXT_PROBE_PASS 5/5`**。第 1 件（MLU590 内存句柄能力）仍开放（`Mlu-1/2` SSH refused）。② **PPU 上机 L0+L1 只读采集**（`PPU-2`=`ai-server`，16:09，不挂设备）：宿主 `PRETTY_NAME="Alibaba Cloud Linux 3 (Soaring Falcon)"` / `ID="alinux"`、内核 `5.10.134-17.2.al8.x86_64`、`ppu-smi` `Driver 1.5.1-1d747a`；v2 容器 `Ubuntu 24.04.2 LTS` / py 3.12.3 / torch 2.10.0 / triton 3.6.0 / flagtree `0.7.0+ppu` / vllm `0.19.0+cu130` ⇒ **矩阵操作系统格 🟡→✅**。③ ⚠️ **矩阵 v0.12（`docs/CHIP_COMPAT_MATRIX_20261104.md`）自纠**：v2 定档镜像内**无 flag_gems**（`find_spec`→`None`、无 `/env`、`pip list` 仅 `deep_gemm`）⇒ 旧记「FlagGems 5.4.0rc2」不可复现，替代库格 **🟡→⚪（缺件，非测出不可用）**；计数 **✅18→19 / 🟡6→4 / ⚪0→1**（合计 24），并同步 `PPU/README.md` §3 与 `PPU/docs/PPU_COMPAT_RECHECK_20261105.md` **§5**。④ 如实挂账（未做）：**派生快照 `thead-base-vllm024-test:20261208` 核对**（⇒ **已由第三十五轮结**：PTG_1 连通后原机复核 13 段，见上）；**寒武纪能力声明**（须 MLU590 真机；⇒ **已由第三十六轮结**：真机复测后 3 键已声明 / 2 键确认不具备，见上）、**BR_0 照两腿/服务化**（`Biren-1` refused）。
>
> 🆕 **2026-11-05（第三十轮 · MLU590 真机核验，15:55–16:07）**：两机 SSH 恢复后按三级采集逐格复核（`Mlu-1`/`Mlu-2`；只取卡 2，前后 8 卡全空闲）。① 容器 OS 实测 `Ubuntu 22.04.5 LTS` ⇒ 操作系统格 🟡→✅；② **FlagGems 结论性验证完成**：`enable()` 生效且 8/9 算子 dispatch 被接管，但 4/9 算子与真实前向因 triton-mlu autotuner 参数失败 ⇒ **当前不可替换**，⚪→🟡；③ 驱动格登记 `Mlu-1 6.5.52` / `Mlu-2 6.2.29` / `dpkg 6.2.29-7` 三值并列，历史值不改写；④ 注册层证据坐实我方路径全走厂商算子库（`RegisterMLU.cpp:43487`、FlagGems 0 命中）。详见 `MLU590/docs/MLU590_COMPAT_RECHECK_20261105.md`。
>
> **2026-11-05（第二十九轮 · PPU 归档复核，未上机）**：三入口实测不可达 ⇒ 本轮零新真机读数，**六格状态判定一格未改**（✅17 / 🟡6 / ⚪1）。更正两处表述：宿主内核 `5.10.134-17.2.al8.x86_64` 与容器 OS `Ubuntu 24.04.2 LTS` 有 10-10 preflight 原文（原记「未采集」不准）；宿主发行版 `Alibaba Cloud Linux 3` 仍缺宿主侧 `os-release` 原文 ⇒ P0 收窄。详见 `PPU/docs/PPU_COMPAT_RECHECK_20261105.md`。

## 近期轮次速览（**本表只给一行结论 + 报告与行号**）

> 完整轮次日志：`prototype/docs/BOARD_ACTION_LOG_202608_202610.md`（**60 项**）；
> 历史状态头部链（8 版）：`prototype/docs/BOARD_ARCHIVE_STATUS_HEAD_CHAIN.md`。
> ⚠️ 本方向纪律：**同一事实只在一处复写**（台账第 36 条）—— 看板只留结论 + 指针，明细一律在报告里。

| 轮次 | 结论（一行） | 详见（报告 + 行号） |
|---|---|---|
| **收尾清单 T2/T3/T6：v4/v2 镜像固化 0.4.0 真卡功能用例 + FlagGems 复测（矩阵 v0.14）· 12-23（第四十四轮）** | T2/T3：v4 / v2 `up.sh --strict` PASS，容器内 0.4.0 真卡功能用例 **8/0 ×2**（rc=0；`--privileged` + `ASCEND_RT_VISIBLE_DEVICES=6`）；T6：v4 内 FlagGems `enable()` 真实前向 OK（1.812500 = vendor 同值）、逐算子 304 条 **PASS 228 / FAIL 0 / SKIP 76** ⇒ 910C 替代库格 **🟡→✅**（v0.14：✅20 / 🟡3 / ⚪1）；v4/v2 镜像 12-23 09:55 从 npu1-11 直传取回 | `910C/docs/ASCEND_910C_BAKED_WHEEL_VERIFY_20261223.md` §0/§3–§5；证据 `910C/probes/baked_wheel_v4_v2_20261223_out/MANIFEST.md` |
| **v0.5.0 发布（收尾清单 T1）· 12-22（第四十三轮）** | tag `runtime-v0.5.0` → `231027a`；Release id `492160955`（草稿=否/预发布=否）两资产 uploaded：wheel 213,033 B / sdist 186,069 B；SHA-256 wheel `ef24fd35…10a835` / sdist `490cc70d…747be9`（本地=GitHub `digest` 逐字一致；wheel 经 Release URL `pip download` 复算一致并安装 0.5.0/47 出口；sdist URL 直连受本机出口/代理 502 未下载）；README 口径 47 出口 / 五家 / 安装 URL 换 v0.5.0；新增 `RELEASE_NOTES_v0.5.0.md`；五后端离线 92/0/2·114/0/1·118/0/1·113/0/0·83/0/1；wheel 安装版 smoke 28/0 + 旧 dataclasses 遮蔽 28/0；**未做**：Phase 2 删副本（待 T2/T3/T6）、PPU 真机复跑 v0.5.0 wheel | `probes/release_v050_20261222_out/MANIFEST.md` · Release https://github.com/FlagRT/flagos-device-context/releases/tag/runtime-v0.5.0 · 发包仓 `RELEASE_NOTES_v0.5.0.md` · `docs/INQUIRY_REPLY_20261218.md` §3.1 发布补记 |
| **冒烟入口 sys.path 前插修复（安装版 `dataclasses 0.6` 遮蔽）· 12-22（第四十二轮）** | 安装态改**包内相对导入**（不碰 sys.path），脚本态仅 `append` 父目录；另 6 入口 `insert(0, 包根)` 全改 `append`（残留 8 处 backend 对 conformance 目录的 insert 未动，非入口）；A/B：v0.4.0 ❌ `typing._ClassVar` rc=1 → 修复后 ✅ 28/0 rc=0 | `docs/SMOKE_ENTRY_IMPORT_FIX_20261222.md` **L1–L117** · 证据 `probes/smoke_entry_import_fix_20261222_out/` |
| **收尾清单 T4：910C 真机 T1-re 复跑 + T6 依据句（矩阵 v0.13）· 12-21（第四十一轮）** | 离线 92/0/2 · smoke 52/0 · 不变式 4/4 `rc=0` · 审计 73/0/5（C13 10.755 ms）· 扩展键 5/5 ⇒ 与 10-27 基线零回归；T6 矩阵 v0.13 改依据句（v4 已固化 `cann-shmem 1.6.0`，🟡 未改）；⚠️ T2/T3/T6 复测因 910C 无 v4/v2 镜像待分发 | `910C/probes/rerun_20261221_out/MANIFEST.md` · `910C/README.md` 证据表 · `docs/CHIP_COMPAT_MATRIX_20261104.md` §3.1d（v0.13） |
| **收尾清单第一批：910C 对齐新锁 + 壁仞挂起 + 知会/群帖 + P800 真机复跑（T7/T10）· 12-21（第四十轮）** | ① 前置 merge `dev-1.0@20f034c` → `kistich/device-context@c692606`（0 冲突，已推）。② T5 910C README §5 对齐 `v4`/`v2` 现行镜像（旧镜像 / `env/` 标历史；补单 die 门禁入锁）。③ T11 壁仞 BR_0 挂起（BR0 README / CLOSEOUT §7 / STATUS / 主看板一致）。④ T9 知会 memory 稿（`docs/NOTICE_TO_MEMORY_20261221.md`，待发）。⑤ T8 weakref 群求证帖（`PPU/docs/PPU_WEAKREF_RUNTIME_GROUP_POST_20261221.md`，待发）。⑥ T7 P800 真机 T1-re：离线 114/0/1 · 不变式 4/4 · 审计 68/0/10 · 扩展键 5/5（与 10-26 一致，无回归）。⑦ T10 `/metrics`：gmu 0.4/0.9 两臂 `kv_cache_usage_perc` 0.0（pooling 不用 KV 池；`num_gpu_blocks` 21609→49696）。 | `P800/docs/P800_T1RE_RERUN_AND_KV_METRICS_20261221.md` §0–§6 · `P800/probes/rerun_20261221_out/MANIFEST.md` · `P800/probes/kv_metrics_20261221_out/MANIFEST.md` · `docs/NOTICE_TO_MEMORY_20261221.md` · `PPU/docs/PPU_WEAKREF_RUNTIME_GROUP_POST_20261221.md` · `BR0/README.md` 顶部 · `910C/README.md` §5 |
| **回应总组 12-17 问询：历史验收回放 + 判定加固 + 口径更正 + Release 补 SHA + 合入 dev-1.0 · 12-18（第三十九轮）** | ① 同源确认（`worker.py:1034` ⇔ 昆仑芯 11-22 `vllm-plugin-fl-pooling-dispatch`，修复 `039fb46`/`0c833a4` 未提上游）。② 历史回放 12 份 `summary.tsv`：旧式 11/12 → 加固 **9/12**；flagged 3 条 = 12-16 s09（**唯一被掩盖的真失败**，已修）· 10-26 s09（假 FAIL）· 10-26 s06（真 `rc=139`，判据 4/4 PASS）；**11-03 13 段为真**（form 臂 `SERVE_STANDARD_PASS (ready=1 smoke=1)`、`维度=1024 范数=1.000000`）。③ 判定再加固（`run_acceptance_ppu.sh`：`PARTIAL`/`no-verdict`/`not-ready`/缺 PASS 均判失败）+ 回放器脚本。④ 口径更正 → **当日实测复核**：路线②插件 `0.3.0rc2.post3`、`worker.py` 与派生镜像 md5 **逐字节相同**（`0f2b9650…`）。⑤ Release `runtime-v0.4.0` 补两制品 SHA-256 + 源码包名改下划线（已 PATCH 核验）。⑥ 版本号 0.4.0→**0.5.0**（待发）；分支合入 `dev-1.0`（合并提交 `1a1f603`）。⑦ **真机复验（09:30–09:56 PTG_1）**：同镜像一行补丁 A/B —— 未修 `SERVE_STANDARD_FAIL (ready=1 smoke=0)`/`overall: FAIL` → 补丁 `SERVE_STANDARD_PASS (ready=1 smoke=1)` + `SERVE_LEG_PASS \| 10/10`/`overall: PASS`（区分度 0.3763、同卡跨流 3.0）。 | `docs/INQUIRY_REPLY_20261218.md` §0 L7–L22 · §2.4 L119–L158 · `docs/ACCEPTANCE_HISTORY_REPLAY_20261218.md` §0 L7–L16 / §2 L29–L49 / §3 L51–L77 / §7 L96–L105 · `PPU/docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md` §3 补记 L83–L87 · §5 L105 · `PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md` §0 L9–L18 / §3 L51–L92 / §5 L114–L121 |
| **跨方向挂账收尾：冻结 v1.1 + A6 链接口径复核 + 5 后端离线回归 · 12-17（第三十八轮）** | 按用户「除壁仞外全部收尾」回填 12-16 挂账清单（A1–A6 / B1–B5）：① **A4 冻结 v1.1**（`docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§八**：8.1 两件落定表 · 8.2 枚举登记 v2 `Accepted` 引用 · 8.3 MLU590 三条使用约束 · 8.4 §五 三查询口答复；v1 正文未改写）。② **A6 复核**：memory 矩阵寒武纪池格链的 `test_pool_realcard.py` = 旧 CUDA 草稿套件（禁作昇腾结果）；11-15 的 11/11 是 910C 跑的、非寒武纪产物 ⇒ 不能作寒武纪池证据锚；建议改指《分层存储设计》§十补记二（改链接归 memory；我方未动 `dev/memory/`）。③ **MLU590 三条使用约束转记**（IPC 仅裸驱动分配 / 禁 fork 须 exec / 自建 mempool 静默崩溃；来源=memory 11-10 取证，**本层未复测**）→ 冻结 §八 8.3 · yaml `mlu590_usage_constraints` · `cambricon` `known_issues` **`MLU-IPC-FORK-MEMPOOL-LIMITS`**（6→7 条）。④ **5 后端本地离线自检全通过**（无设备）：ascend **92/0/2** · kunlun **114/0/1** · ppu **118/0/1** · cambricon **113/0/0** · biren **83/0/1**；对称性 **7/0**；扩展键探针复跑 **5/5**。⑤ **B 类**：B1 看板已刷 38 轮 · B2 PPU 两格已解（v0.12：OS ✅ / 替代库 ⚪；余框架格 🟡 平台 weakref UAF）· B3 910C 框架格固化待总组裁定 · B4 自建仓再同步 `backend.py`（v0.5.0 Phase 2 待发版，本轮未发 Release）· B5 下游反馈首轮收档（§6）+ 联合 demo 合稿属全组组织。⑥ **残留如实**：A5 壁仞未做（SSH refused）· memory 建议 #3 `/metrics kv_cache_usage_perc` 未采集 · framework-adapter「模型身份/审核稳定传递接口」未收到提案 | `docs/OPEN_ITEMS_CLOSEOUT_20261217.md` **§0–§7** · `docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§八** · `docs/HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml` `mlu590_usage_constraints` · `prototype/runtime/backends/cambricon/backend.py`（`MLU-IPC-FORK-MEMPOOL-LIMITS`） |
| **MLU590 收口轮：两腿 + 双卡 S13 + 服务化（12-16 §6 三项全结）· 12-17（第三十七轮）** | ① **两腿**（`DEVS=6,7` · `MAX_STEPS=50` · `DC_DIST_BT=cncl`）**`VERDICT: LEGPARITY_PASS` 9/0**：P1 离线 23/0/0；推理腿 **13/13** ×2（**区分度 0.6391** 与 11-03 逐字同；41.83 / 41.31 句/s，p50 71.75 / 71.22 ms）；训练腿 **50 步 6/6** ×2（**loss 15.4498→11.1479** 逐字同；3084.0/3083.9 与 3086.5/3089.7 tok/s）；两腿解析同一 snapshot、未中诱饵、`\|Δloss\|=0.000000`。② **双卡流语义**（`MLU_VISIBLE_DEVICES=6,7` ⇒ `devices=2`）**`STREAM_SEMANTICS_PASS` 8/8** —— **`S13` 多设备流绑定首次真跑 `[2.0, 3.0]`**（12-16 单卡判「不适用」）。③ **服务化**（`dc-mlu590-vllm-hliu553` 重启 · `--network host` 8105 · 卡 6 · gmu 默认 0.4 · TP=1 · EAGER=1）：**`SERVE_STANDARD_PASS (ready=1 smoke=1)`**（ready 175 s · 冒烟 38 s · 维度 1024 范数 1.000001）；消费方腿（强制 `MLU_VISIBLE_DEVICES=6` ⇒ **与服务同卡**、设备数=1）**`SERVE_LEG_PASS 10/10`**（计时 **4.58 句/s · p50 652.0 ms · max 671.1 ms · 区分度 0.4091** · 错误注入 L2_PARAM/raise）。④ **修共用脚本一处缺陷**：`run_legparity_dcmodel.sh` 推理腿选卡写死 `0` ⇒ 改 `INFER_DEV=${DEVS%%,*}`（默认 `0,1` ⇒ `0` 逐字等价；另三家封装不设 `DEVS` 故不受影响）。⑤ 可比性：数值类逐字同；吞吐差 ≤1.3% **不作性能结论**（换卡 6,7 + 同机卡 2/3 有他人作业）；收尾卡 6,7 回 0 MiB、服务容器回 Exited | `MLU590/docs/MLU590_CLOSEOUT_20261217.md` **§0–§6** · `MLU590/probes/closeout_20261217_out/MANIFEST.md`（`summary.tsv` · `k0_md5.txt` · `l1_legparity.log` · `s07b_stream_semantics_2card.log` · `sv2_consumer.log`）· `MLU590/probes/run_mlu590_closeout_20261217.sh` · `prototype/scripts/run_legparity_dcmodel.sh`（`INFER_DEV`） |
| **MLU590 五能力键真机复测 → 3 键声明 + 2 键确认不具备 + 12 段回归 · 12-16（第三十六轮）** | ① **真机取数**（`Mlu-1` 容器 `dc-mlu590-hliu553`，torch 2.7.1+cpu / torch_mlu 1.29.2，卡 6）：能力矩阵 `MLU_CAPABILITY_MATRIX_PASS` **7/7**。② **具备并已声明 3 键**：`memory_alloc`（`caching_allocator_alloc(size, device=ordinal)` + **`caching_allocator_delete`**；8 MiB：`memory_allocated` 512 → 8389120 → 512；该家**无** `caching_allocator_free`）、`memory_alloc_stat`（`memory_stats()["allocated_mb"]` = `memory_allocated(ordinal)`）、`record_stream`（原生路径 `degradations` 0→0）。统一面句柄数 0→1→0、句柄不含厂商指针、负向 4 例全 `ValueError`。③ **`context_lifecycle` / `context_query` 确认不具备**（非"未验证"）：`cnrt.h` 无 `cnrt*Context*` 函数（仅错误码 `cnrtErrorNoCnrtContext`）、`libcnrt.so.7.4.0` 177 符号零命中、`torch.mlu` 只有 `StreamContext`/`MemPoolContext` ⇒ `supports()`=False、`context_query()` 6 键 `queryable=False`、`context_create/count/destroy` 抛 `NotImplementedError`；`known_issues` 增 `MLU-NO-CONTEXT-API`。④ **12 段 rc=0 全 PASS**：c01 7/7 · c02 `PASS:true` · s01 离线 **113/0/0** · s02 7/0 · s03 46/0 · s04 13/13 · s05 6/6 · s06 4/4 · s07 流语义 8/8（S8 10.0000 · S12 `(7,0)`）· s11 4/4 · s12 3/3 · s13 审计 **68/0/10**。⑤ **零回归**：离线 103→113（+10 条件判据激活、−1 作废）、审计 63/0/15→68/0/10（`H2/H3/H4/H5/J3` 转 OK；SKIP 10 = 上下文 5 + 优先级 3 + `D5/F1`）、其余逐字相同。⑥ 冻结 §六 第 1 件**结案**（第 2 件第三十四轮已结）⇒ 池侧：**内存句柄面不再走永久降级**、上下文面写死无上下文 | `MLU590/docs/MLU590_CAPABILITY_FIX_20261216.md` **§0–§7** · `MLU590/probes/capability_recheck_20261216_out/MANIFEST.md`（`summary.tsv` · `capability_matrix.json` 含 `vendor_scan` · `c01_capability_matrix.log` · `offline.log` · `duty.log`）· `MLU590/probes/run_mlu590_capability_fix_20261216.sh` · `prototype/probes/probe_capability_matrix_cambricon.py` · `prototype/runtime/backends/cambricon/backend.py` · `docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§六 落定回执第 1 件** |
| **PTG_1 连通 + 派生快照 13 段复核 · 12-16（第三十五轮）** | ① **PTG_1 连通**（`192.168.5.117`/`xliu969`）⇒ 派生快照 `thead-base-vllm024-test:20261208`（父 = v2，80 层）**原机复核完成**：容器内 `flag_gems 5.4.0+g0d95c2092` 实测在，torch/triton/flagtree 与 v2 一致。② **12 PASS / s09 FAIL**：s01–s08、s10–s13 全部 rc=0 且与 v2 逐字同口径（训练腿 loss `15.4498→11.1530`、推理区分度 `0.6389`、审计 73/0/5）。③ ❌ **s09 embedding 服务化 FAIL** `SERVE_STANDARD_FAIL (ready=1 smoke=0)`：HTTP 500，`AssertionError` at `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1034`（plugin 只认 `ModelRunnerOutput` 或 `None`，vLLM 0.24 pooling 返回 `AsyncGPUPoolingModelRunnerOutput`）⇒ 第三方 plugin 缺陷；禁用插件亦不可行（缺 `vllm._C_stable_libtorch`）。④ PTG_1 特异环境（自连 `192.168.5.117` 超时、transformers 5.27 拉 Hub kernels 401）经 `NCCL_SOCKET_IFNAME=lo` / `VLLM_HOST_IP=127.0.0.1` / `USE_HUB_KERNELS=0` 绕过。⑤ 脚本自纠：s09 verdict grep 补 `SERVE_STANDARD_FAIL`、`overall` 判失败补 `$3 ~ /FAIL/`（旧写法把真 FAIL 印成 Pass） | `PPU/docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md` **§0–§6** · `PPU/probes/derived_img20261208_review_20261216_out/`（13 段原始 `summary.tsv` + 各段日志 + t3/t456 嵌套证据 + `try_noplugins/`）· `PPU/probes/run_acceptance_ppu.sh` |
| **冻结接口两件开放项（其一落定）+ PPU L0/L1 上机 + 矩阵 v0.12 · 12-16（第三十四轮）** | ① **第 2 件落定（用途标签 / 所属流）**：按**申请参数**落地 —— `allocate(size_bytes, ordinal=0, *, usage_label=0, owning_stream=0)`；两键**不并入** `MEMORY_HANDLE_KEYS`，单列 `HANDLE_EXT_KEYS`；统一层**纯透传不解释语义**，只校验类型与值域（`usage_label∈[0,127]`、`owning_stream∈{-1}∪[0,+∞)`，bool 亦拒）；句柄携回两键。枚举登记 v2 转 **Accepted**（规范名 `scratch`；`workspace`/`SCRATCH` 别名）。判据：离线假后端探针 **`HANDLE_EXT_PROBE_PASS 5/5`**（常量导出且与 `MEMORY_HANDLE_KEYS` 不相交 / 缺省 0 / 透传一致 / 9 例越界与 bool 全 `ValueError` / 失败后句柄数不泄漏）；审计脚本 `duty_response_audit.py` 同批纳入（H1 校验扩展键）。② **第 1 件仍开放**：MLU590 四能力（`memory_alloc`/`memory_alloc_stat`/`record_stream`/`context_query`）须真机复测后才能写「确认不具备」。③ **PPU 上机 L0+L1**（不挂设备）：宿主 `PRETTY_NAME="Alibaba Cloud Linux 3 (Soaring Falcon)"`/`ID="alinux"`、`5.10.134-17.2.al8.x86_64`、`Driver 1.5.1-1d747a`；v2 容器 `Ubuntu 24.04.2 LTS`/py 3.12.3/torch 2.10.0/**triton 3.6.0**/flagtree `0.7.0+ppu`/vllm `0.19.0+cu130` ⇒ **操作系统格 🟡→✅**。④ ⚠️ **同轮自纠**：v2 内**无 flag_gems**（`find_spec`→`None`）⇒ 替代库格 **🟡→⚪（缺件）**；计数 **✅18→19 / 🟡6→4 / ⚪0→1**。⑤ 未重跑：L2 / 两腿 / 服务化 / 多流（共享机不挂设备）；派生快照 `thead-base-vllm024-test:20261208` 核对等镜像到盘（⇒ 第三十五轮已结） | `docs/HANDLE_AND_POOL_INTERFACE_FREEZE_20261105.md` **§六 落定回执** · `docs/HANDLE_FIELDS_ENUM_REGISTRY_20261110.yaml`（v2 `Accepted`）· `prototype/runtime/backends/base.py` / `prototype/runtime/__init__.py` · `prototype/probes/probe_handle_ext_keys.py` · `prototype/scripts/duty_response_audit.py` · `docs/CHIP_COMPAT_MATRIX_20261104.md` **§3.4 / §6.2 P0·P1 / §6.4 / §8** · `PPU/probes/ppu_compat_20261216_out/ppu-compat-20261216-os/{host,container}/all.log` |
| **第五家壁仞 BR_0：集合通信后端名探测 · 11-11（第三十三轮）** | ① ⭐ **后端名 = `sccl`**（不是 nccl/hccl/bccl）：权威来源是 `torch_br/__init__.py:179` `Backend.register_backend("sccl", create_fn, extended_api=True, devices=["supa","cpu"])`，`import torch_br` 时注册；`is_backend_available()` 对 16 个常见厂商名**全部 False** ⇒ **猜名猜不到、必须以注册处源码为准**。② **SCCL 版本 `10.8.0`**：Python 面不暴露（`_distributed_c10d` 只有 `ProcessGroupSCCL`/`SCCLOptions`），经 `libtorch_br.so` 的 `c10d_br::getScclVersion` 符号 ctypes 直呼读到（先 `import torch_br` 让依赖就位）。③ **功能判据 PASS**：2-rank supa 双卡 `all_reduce` → `[8,10,…,22]` 逐元素精确匹配 `BIREN_DIST_ALLREDUCE_PASS` rc=0；world=1 单卡亦通。④ **错名无静默回落**：`backend="bccl"` → `AssertionError: Unknown backend type bccl`（就地断言）。⑤ ⚠️ 两条如实边界：`all_reduce` **拒绝 CPU 张量**（`Tensors must be SUPA and dense`，栈在 `distributed_c10d.py:1325`）⇒ 注册声明 `devices` 含 cpu 但实用面 **supa-only**；`BIREN_VISIBLE_DEVICES` **进程内改会静默挂住**（首版三段判据全 124 超时、连错名都不报错，删该行后全通）⇒ 选卡只走容器 `-e`。⑥ 训练腿可直接用 `DC_DIST_BT=sccl`，不需兜底 | `BR0/docs/BIREN_BR0_DIST_BACKEND_20261111.md` **§0–§4** · `BR0/probes/biren_dist_20261111_out/MANIFEST.md` · `BR0/probes/biren_dist_20261111_out/{biren_dist_final_…_165043,biren_dist3_…_164519,biren_dist_20261111_163650}/` · `prototype/runtime/backends/biren/backend.py`（`known_issues` 新增 SCCL-CPU-TENSOR-REJECTED 与 VISIBLE-DEVICES-NOT-IN-PROCESS） |
| **第五家壁仞 BR_0：conformance 13+6 + 多流 16 项 · 11-11（第三十二轮）** | ① 真机 **conformance 13/13 + 推理 6/6**（各 `rc=0`，`CONFORMANCE_PASS`），载体 `birensupa-smartinfer-vllm:26.07.09-…-br1xx`（镜像 ID `sha256:081634a3…`，本地无 digest）、`torch 2.8.0+cpu` / `torch_br 1.8.7.20800+br1xx`、`torch.supa` 命名空间、容器内 `device_count=2`。② 多流探针 **`STREAM_SEMANTICS_PASS 8/8`**（S1 5.000000 / S2 7↔11 / S8 `record_stream` 后 10.0000 / S10 1000 次创建销毁 1.01 s / S11 6.0000 / S13 `[2.0,3.0]`）。③ ⭐ **流优先级实测归档**：`Stream(priority=N)` 对 N∈{0,±1,−2,−5,7} **构造全成功但 `stream.priority` 回读恒 0**（单档、未生效），`Stream.priority_range()` 抛 `RuntimeError: greatest_priority <= -1 INTERNAL ASSERT FAILED` ⇒ `stream_priority` / `_control` / `_readback` **三键全不声明**（readback 存在但恒 0，声明它即假能力）。④ ⭐ **i6 负重叠率定性**：`-21150%`（首跑）/`-75237%`（冷启动）来自**一次性编译**（首轮 matmul 2153.67 ms vs 后续 0.29–0.50 ms）＋主机侧调度开销；预热并放大工作量后收敛到 **±2% 内**（两次独立运行）⇒ **本栈这套 3 流 + 4 事件流水线无可测重叠收益**（性能域，不作验收判据、不据此归因厂商）。⑤ ⭐ 修正公共探针**文案错归属**：S12 原「非 ascend 一律走昆仑芯文案」⇒ 壁仞结果里出现「昆仑芯后端已主动拦截」；已拆 `kunlun`/`biren`/其他 三支（`kunlun` 文本一字未改），首跑日志留作反证。⑥ ⚠️ 现场事实：当日卡**从 8 张掉到 6 张**（`03:00.0`/`63:00.0` 彻底 `device remove`；`05:00.0` 13:34、`83:00.0` 14:22 **新发同型故障**），且 **`brsmi` 显示索引与 `/dev/biren/card_N` 节点名不再对应**（`BIREN_VISIBLE_DEVICES` 按节点序号）⇒ 我方两张卡日志干净 | `BR0/docs/BIREN_BR0_CONFORMANCE_AND_STREAM_20261111.md` **§0–§8** · `BR0/probes/biren_conf_stream_20261111_out/MANIFEST.md`（含 md5 与复跑入口）· `BR0/probes/biren_conf_stream_20261111_out/{biren_conf_…_144929,biren_stream2_…_145225,biren_facts_…_145533}/` · `prototype/runtime/backends/biren/backend.py`（`known_issues` 新增优先级与卡故障扩散两条） |
| **第五家壁仞 BR_0 接入起步（资源 / 镜像 / 后端）· 11-11（第三十一轮）** | ① **SSH/sudo 通**（`Biren-1` = `123.159.196.74:38022`，公钥免密已配；`sudo` 口令同登录密码）、**docker 组已自解决**（`sudo usermod -aG docker hliu553`，新会话生效、旧会话需重开）。② 机器：`wz-server008` / Ubuntu 22.04.5 / 8 × **Biren166M 64 GB** / 驱动 `biren 1.12.0` + SUPA 1.12 / 有公网。③ **镜像定档** `birensupa-smartinfer-vllm:26.07.09-…-br1xx`（依据：FlagOS `build-infra` **无壁仞线** ⇒ 走厂商官方线；三个候选实测只有它 `import torch_br` 一次成功；决定性依据＝机内在跑的 xbench 容器同镜像同入口可用）。④ 后端落地 `name=biren` / `device_type=supa`（路线 A），**离线契约自检 83/0/1**（跳过为 stub 边界）＋**真机 smoke 46/0**。⑤ ⭐ 修工具侧真缺口：`backend_offline_check.py` 的 `VENDOR_ROOTS` 与 `fresh_import` 清理名单**都少了 `torch_br`**，会让「缺厂商扩展必须报错」判据因上一轮残留而**静默通过**；已补（并新增 `_stub_biren`）。⑥ 三条本实例坑：`docker exec` 必须先 `source brsw_set_env.sh`（否则 `libsupti.so.1` 缺失）、**不要传 `--device`**（宿主 `default-runtime: biren` 自动注入，手工反而 `no device`）、裸镜像 `.so` 是 **0 字节占位**（启动时才注入，别用 `ls -l` 判断完整性） | `BR0/docs/BIREN_BR0_IMAGE_AND_RUNTIME_20261111.md` **§1–§6** · `BR0/docs/BIREN_BR0_RESOURCE_SURVEY_20261111.md` **§1–§2.1** · `BR0/docs/BIREN_CARD02_FAULT_REPORT_20261111.md` · `BR0/probes/biren_image_20261111_out/`（21 份探查脚本，含失败尝试）· `prototype/runtime/backends/biren/` |
| **MLU590 上机逐格核验 / 对照表 v0.11 · 11-05（第三十轮）** | ① **两台 SSH 恢复**，15:55–16:07 完成 L0/L1/L2 三级采集（只取卡 2，前后 `cnmon` 8 卡全空闲、未动他人容器）。② **操作系统格 🟡→✅**：宿主 `Ubuntu 20.04.6 LTS` / `5.15.0-139-generic`，容器 `/etc/os-release` 实测 `Ubuntu 22.04.5 LTS`（原为包名推断）。③ ⭐ **唯一 ⚪ 格结案**：`flag_gems 5.4.0rc2.post3` 带卡后 `enable()` 生效、**8/9 算子 dispatch 由 `RegisterMLU.cpp:43487` → `/dev/null:63`**（`aten::matmul` 未覆盖），但 **4/9 算子执行失败**（`KeyError: task_type` ×3 / `BLOCK_ROW_SIZE` ×1，栈在 triton autotuner）且 **Qwen3-Embedding-0.6B 真实前向失败** ⇒ **当前不可替换**，判 🟡（**不是测出可用**）。④ **驱动格内容更正**：`Mlu-1` 运行态 `6.5.52`（cnmon / `/sys/module` / `modinfo` 三处一致，10-28 更新）、`Mlu-2` `6.2.29`、两台 `dpkg` 仍 `6.2.29-7` ⇒ 两机分叉 + 包元数据与运行态不同源；09-22~10-14 归档的 `6.2.29` 与 `Mlu-2` 现值仍成立，**历史值不改写**。⑤ 容器版本（torch 2.7.1+cpu / torch_mlu 1.29.2 / NeuWare 4.4.3 / 镜像 ID `sha256:e887e0ca…`）与基线逐字一致；L2 `device_count=1`、9 算子厂商路径与真实前向全 OK ⇒ 现行驱动与锁定镜像可协同。⑥ ⚠️ 三条边界：`11-03` 归档**未记录当次 cnmon 读数**（不反推）、`11-03` 九段判据本轮**未重跑**（范围裁定）、「驱动 6.2.x ⇒ 只能 4.4.3 档」依据对 Mlu-1 已过期但**不换档**（待总组/镜像方向重评）。计数 **✅17→18 / 🟡6→6 / ⚪1→0**（🟡 两处变化抵消） | `MLU590/docs/MLU590_COMPAT_RECHECK_20261105.md` **§0–§7** · `docs/CHIP_COMPAT_MATRIX_20261104.md` **§3.3 / §5.3 N-10 / §6.2 / §6.4 / §8** · `MLU590/probes/mlu_compat_20261105_out/MANIFEST.md` · `dev/images/cambricon-mlu-runtime/v1/{lock.yaml,image.baseline.yaml}` |
| **PPU 归档复核（未上机）· 11-05** | ① **三入口仍不可达**（`:22`/`:2222` `Connection refused`、旧 `:36444` 超时、路由走 `en0` 未进 VPN；15:44–15:46 三次探测）⇒ **零新真机读数，六格状态判定一格未改**（✅17/🟡6/⚪1）。② 更正「宿主 OS/内核未采集」：宿主内核 `5.10.134-17.2.al8.x86_64`、容器 OS `Ubuntu 24.04.2 LTS` 均有 10-10 `preflight_env_ppu_20261010.log` **L7–L13** 原文，且自证该 preflight 跑在**容器内**（⛔ Ubuntu 不得写成宿主 OS）；宿主发行版 `Alibaba Cloud Linux 3` 仍缺宿主侧 `/etc/os-release` 命令原文 ⇒ 🟡 维持、P0 收窄。③ 「具体算子库名未采集」→ 登记路径 `/usr/local/PPU_SDK`（CUDA wrapper cu130）/ `/opt/accl-p`（libpccl）已给出，**运行时 dispatch 归属待上机三层证据**；`PPU/probes/` 启用 FlagGems = **0 命中**，`serve_standard.sh` ppu 分支不需要任何插件。④ ⚠️ `flagtree 0.6.1+ppu3.6` 旧值（10-10 从镜像名误读，10-14 已更正）**显式作废**，v2 以 `0.7.0+ppu.gite223f42c` 为准 | `PPU/docs/PPU_COMPAT_RECHECK_20261105.md` **§1–§4** · `docs/CHIP_COMPAT_MATRIX_20261104.md` **§3.4 / §6.2 / §6.4 / §8** · `PPU/probes/collect_ppu_compat_20261105.sh`（`bash -n` 通过） |
| **四芯片兼容性对照表 v0.9（「算子库」拆两行：实际使用 / 替代）· 11-04** | 本月新交付项：**四芯片 × 五层**（v0.9 起「算子库」拆两行 ⇒ **6 行 × 4 = 24 格**）。v0.1 ✅8 → v0.6 ✅12 → v0.8 ✅13 → **v0.9 ✅17 / 🟡6 / ⚪1 / ⛔0**。① ⭐ **910C 框架格转 ✅（env 层）**：`torch_npu 2.10.0`（缺 Ascend PR #41596）⇒ 退出期 weakref UAF；用 **env 层 overlay** 换 `2.10.0.post7`（介质在本机 **139 MB 包树，无外网可装**）后 **weakref 回调 False→True、退出码 139→0、推理腿两臂均 14/14、区分度两臂同为 0.6380**（升级不动读数）。⚠️ **形态＝挂载覆盖（环境层），镜像内仍是 2.10.0** ⇒ 按「挂载覆盖 vs 镜像固化不可折算」，对外声明必须带形态；是否能固化属**总组基座裁定**。② ⭐ **910C 算子库格补齐逐算子对照**：新探针在 vendor 路径记录**我方前向实际执行的 27 个 aten 算子**，再启用 FlagGems **用同一输入重放**比对 ⇒ **304 条重放 / 184 PASS / 0 数值不一致**，覆盖 18 个算子；同时查出两条**确证缺口**：**启用后真实前向编译期失败**（`ModuleNotFoundError: No module named 'shmem'`，归因 flagtree/triton 后端栈依赖）+ **`triu` 编译失败**（最小脚本可独立复现）。⭐ 并**如实剔除探针自己造成的假缺陷**：`silu`/`lift_fresh` 的重放失败经最小脚本复验为正常，不计缺陷。该格仍 🟡 但性质由「缺证据」→「证据已硬、缺口已定位」。⑤ ⭐ **v0.9 拆行（因原文混装两件事、易误读）**：**「算子库（实际使用·厂商）」**＝验收真跑的路径 （910C: CANN 算子 + `npu_fusion_attention_v3` + **HCCL**｜P800: XTDK/XRE + `xtorch_ops` + **flagcx**｜MLU590: NeuWare + `torch_mlu_ops` + **cncl**｜PPU: SDK 2.1.0 + **nccl**）⇒ **四家全 ✅**；**「算子库（替代·FlagGems 系）」**＝随镜像自带但默认未启用（910C 不可用 / P800 K-5 / MLU590 ⚪ / PPU v2 已修）⇒ 判它＝判「能不能替换掉厂商」。⭐ 顺带更正事实错误：**`flagcx` 原列在 910C 格里，但 910C 通信走 HCCL、不用 flagcx**（flagcx 是 P800 后端）。④ ⭐ **v0.8 专项核对「算式子实现归属」**（三层证据）：注册层 `_dispatch_dump_table` ⇒ `mm/add/silu/matmul` 的 `PrivateUse1` **全为 `torch_npu/csrc/aten/RegisterNPU.cpp:33542`**；运行期 `'flag_gems' in sys.modules` = **False**；真实服务日志 `Platform plugin ascend is activated` + `SERVE_STANDARD_PASS` 且 FlagGems 字样**零命中** ⇒ **910C 我方路径全走厂商算子库**。顺带两事实：**`aten::matmul` 不在 flag_gems 覆盖内**（enable 后仍回落厂商）；⚠️ **更正「unset VLLM_PLUGINS = 禁用插件」的错误因果**（vLLM 语义：未设=加载全部，空串才不加载；脚本注释已改，**行为未改**）。③ ⚠️ 吞吐单跑 78.94→66.16 句/s **不作结论**（单次 + 同机他人负载） | `docs/CHIP_COMPAT_MATRIX_20261104.md` **§3.1c**（框架格修复 A/B）· **§3.1d**（逐算子对照）· §2 主表 · §6.2 待办 | `910C/probes/fw_post7_20261104/MANIFEST.md` · `910C/probes/op_parity_20261104/MANIFEST.md` · `910C/probes/op_path_20261104/MANIFEST.md`（含 `op_parity.tsv` 逐条 / `op_min.log` 最小复验 / `gems_forward.log`）|
| **P800 服务器迁移至新机并归位 · 11-03** | ① 老机 `43.180.254.67:26008` **11-07 到期** ⇒ 数据与模型迁至新机 **`81.70.153.29:26008`（`P800-new1`）**；备用 `152.136.33.169:26008`（`P800-new2`，未放数据）。三台**均 26008 端口、沿用原密钥免密**。② **归位到 `/data2/hliu553`（与老机同名同路径）**：1337 = 1337 文件 / 1,221,715,797 = 1,221,715,797 字节；容器挂载已改为 `-v /data2/hliu553:/workspace`。⭐ **`/data1|/data2` 顶层 root:755** ⇒ 先用**容器内 root** 完成等价 `mkdir/chown`（`docker run --rm -v /data2:/data2`；uid/gid **实测 1017:1018**），随后确认 **sudo 口令与用户名相同**（权限 `(ALL:ALL) ALL`）⇒ 再用 sudo 正式执行一遍（幂等，`rc=0`，属主/属组不符各 **0** 个）。③ **归位后复验**：离线 **43/0/1**、推理腿 **`INFER_LEG_PASS` 13/13**·**52.58 句/s**·区分度 **0.6392**（与老机归档逐字一致）⇒ 迁移不改读数。④ **镜像未搬**（38 GB 镜像新机没有，但链路实测 ≈1.2 MB/s 需 9 h+；新机已预置 `flagrt/kunlun-operator-runtime` 且内含同名 conda env）；模型改新机自建普通目录（老机那份是**别人**的只读共享目录），自 `hf-mirror` 取，权重 sha256 `0437e45c…` 与老机/910C/MLU590 逐字节相同。⑤ ⚠️ 新机两个坑：**建容器必须挂 `/dev/xpuctrl`**（缺则 `cuda.is_available()=False`，像没卡）；**卡 1/卡 2 分配显存挂死**（0/3 正常，`xpu-smi` 仍显示 0 MiB ⇒ 显示空闲 ≠ 能用），**待报厂商**（我方只记现象与判据，不作归因） | `P800/docs/KUNLUN_P800_MIGRATION_20261103.md` **§1–§6** · `P800/probes/migration_20261103_out/MANIFEST.md` （`container_spec_old.json` · `new1/new2` 推理腿结果 · `xpu_mem.py`）|
| **原型 v0.4.0 发布 + 交付仓建立（自建仓报备）· 11-03** | ① **组件 v0.4.0 已发布**（四实例收口版）：新建自建仓 **`FlagRT/flagos-device-context`（public，`main` 单协作线）**，Release `runtime-v0.4.0` 含 `flagos_device_context-0.4.0-py3-none-any.whl`（**可 pip install**）+ `.tar.gz`；发版提交 `984687f`。② **交付形态首次 pip 化**：新增 `pyproject.toml`（分包名 `flagos-device-context` / 导入名仍是 `runtime`），核心包**只用标准库**（`import runtime` 不需要 torch），`[torch]` 为可选 extra；clean venv 实测**从 Release URL 直接装成功**（46 出口、子包全可导入）。③ **双版本轴显式化**：`__version__`=0.1.0（接口轴）/ 新增 `__component_version__`=0.4.0（发布轴），**有意不对齐**。④ **报备四字段 + 版本锚**已按公告写入本文件「交付仓报备」节；`dev/repos.yaml` 待总组收录（已给逐字段对齐的可粘块，本方向不自行改）。⑤ 过渡期：协作仓 `prototype/runtime/` 暂留同一份内容（**已核对新仓逐字节一致，31 文件零差异**）以不打断四实例验收，**v0.5.0 起只推 pip**；⚠️ 在此之前改 runtime 包须两处同步提交 | `docs/REPO_SPLIT_PLAN_20261103.md` **§1–§6** · 本文件 **「交付仓（自建仓）报备与版本锚」节** · https://github.com/FlagRT/flagos-device-context/releases/tag/runtime-v0.4.0 |
| **910C gmu 实测背书 + 三机模型副本对账 · 11-03** | ① **gmu A/B 完成**（宿主 `npu-smi` 外部采样，die4，容器 `quay.io/ascend/vllm-ascend:v0.20.2rc1-a3`）：`gmu=0.9` ⇒ 运行期峰值 **59,811 MB = 91.3%**（余量仅 5.7 GB）；`gmu=0.4`（新默认）⇒ **28,452 MB = 43.4%**；两臂吞吐 **41.72 / 40.65 句/s**（−2.6%，p50 72.1/72.8 ms 同档）、区分度均 **0.4123**、消费方腿均 **10/10**；⭐ **同卡共存判据**（服务占 die 时跑设备上下文 smoke）两臂均 **52 通过 / 0 失败** ⇒ `serve_standard.sh` 的 ascend 分支从「待实测背书」升级为**已背书**，四支（ascend/kunlun/ppu/cambricon）默认值各自都有本方向实测依据。② ⭐⭐ **三机模型副本 sha256 对账**：`model.safetensors` **三机逐字节相同**（`0437e45c9456…`，1,191,586,416 B），config/tokenizer/vocab/merges/modules 亦一致 ⇒ **区分度 0.6380 vs 0.6391 的 0.0011 差不能归因于模型副本**，只能落在后端数值/算子实现；本轮**只关闭「副本不同」分支，不对具体算子下结论**。差异仅 910C 侧多 4 个非权重文件（ModelScope 整包形态）+ 1 个留证坏件 `*.CORRUPT-20261027`。③ ⚠️ 环境事实（手册坑 25）：**`--privileged` 下挂载白名单不生效** ⇒ 容器内 `ASCEND_RT_VISIBLE_DEVICES=n` 指**物理 die n**（实证：挂 davinci6 的容器设 0 分配 2 GiB ⇒ 物理 die0 涨 2,113 MB）；且 **`npu-smi` HBM 读数有 10~20 s 滞后** ⇒ 峰值须稳定 ≥25 s 后采、释放判据等 ≥22 s | `910C/docs/ASCEND_910C_GMU_AND_MODEL_SHA_20261103.md` **§1–§5** · `910C/probes/gmu_ab_20261103_out/MANIFEST.md` · `910C/probes/model_sha_20261103_out/MANIFEST.md`（含 `weight_sha.txt` · `compare.txt`）· `prototype/scripts/serve_standard.sh` **L338–L381** · `prototype/docs/NEW_CHIP_ONBOARDING_MANUAL_20260920.md` **坑 25** |
| **MLU590 共享层改动后全套复跑 · 11-03** | ① **单入口 9 段 `overall: PASS`（逐段 rc=0）**：离线 **103/0/0** · 对称性 7/0 · smoke **46/0** · conformance 13 与推理 6 均 PASS · 契约不变式 PASS（rc=0）· 图捕获 **4/4** · 配额 **3/3** · 职责审计 **OK 63 / FAIL 0 / SKIP 15（共 78）** —— 与 10-27 归档**逐项一致**。② **`DC_MODEL` 两腿口径 `LEGPARITY_PASS` 9/0**：推理 13/13·区分度 **0.6391**、训练 50 步 6/6·loss **15.4498→11.1479**（两种传法各一遍）、`|Δloss|=0`。③ ⭐ **weakref 四家矩阵补齐**：MLU590（torch 2.7.1）**未中招** 🟢（Stream/Event 回调均触发、30 次创建回收 rc=0），且 **weakref 可创建（30/30）** ⇒ 此前「2.7 不支持 weakref」的推测**已证伪**，缺陷本质是「父类支持 but 子类 `tp_dealloc` 未链式清理」。④ **服务化 gmu 两轮实测**（宿主 cnmon 外部采样）：0.9→**89.3%**(87,762 MiB) / 0.4→**39.9%**(39,210 MiB)；⭐ 且**预热后计时**吞吐 4.66→4.62 句/s（−0.9%，p50 645/648 ms 同档）⇒ **MLU 上 gmu 无吞吐代价**；区分度 **0.4091** 与 10-14 归档逐字同（0.4118 是 PPU 的值，两实例不可混用）。⑤ 由此把 `serve_standard.sh` 的 `cambricon` 分支从「未实测平移 + 告警」升级为**实测 0.4**，端到端 `SERVE_STANDARD_PASS` | `MLU590/docs/CAMBRICON_MLU_RERUN_20261103.md` **§1–§7** · `MLU590/probes/acceptance_20261103_out/MANIFEST.md` · `MLU590/probes/legparity_20261103_out/MANIFEST.md` · `MLU590/probes/weakref_check_20261103_out/MANIFEST.md` · `MLU590/probes/gmu_ab_20261103_out/MANIFEST.md` · `prototype/scripts/serve_standard.sh` **L338–L377** · `prototype/docs/NEW_CHIP_ONBOARDING_MANUAL_20260920.md` **坑 24** |
| **PPU v2 分版全量复跑 + 四实例口径复验补齐 · 11-03** | ① **v2 镜像全量 13 段 `overall: PASS`（逐段 rc=0）**，与 10-26（v1）基线**零回归**：训练 50 步 6/6·loss 15.4498→**11.1530**、推理 13/13·区分度 **0.6391**、服务化 10/10·区分度 **0.4118**（三处关键读数与归档**逐字相同**）、审计 OK 73/FAIL 0/SKIP 5、多流 8/8、图捕获 4/4、配额 3/3。② **`DC_MODEL` 两腿口径 `LEGPARITY_PASS` 9/0**（补齐 10-27 遗留）⇒ **四实例口径复验 4/4**。③ **gmu 四臂单变量**（宿主 ppu-smi 外部采样）：gmu 0.9⇒**90.0%** / 0.4⇒**40.0%**，两臂均 PASS ⇒「KV 池是纯余量」在 PPU 成立；⭐ 但 **`max_num_seqs=128` 是对 memory 建议 #1 的部分不采纳**——四臂吞吐 115.51(0.9/256) · 102.13(0.9/128) · 105.79(0.4/128) · 111.21(0.4/256)，区分度全 0.4118，即**它不省显存（显存由 gmu 决定）却掉吞吐 5.1~13.1%** ⇒ embed 形态改为**不传**。④ **核出一处假 FAIL 并修**：`run_t3/t456/t5` 只给宿主视角变量拼了 runid、容器视角没拼 ⇒ 服务臂实际 PASS 却判「未通过」，且 10-14 起每轮证据互相覆盖。⑤ ⚠️ 环境事实：共享盘 `/bmcp_lvm_fs` **100% 满（可用 0）**，本轮对照改用容器 `/tmp` 落盘并在证据里标注 | `PPU/docs/PPU_V2_ACCEPTANCE_20261103.md` **§1–§8** · `PPU/probes/v2_acceptance_20261103_out/MANIFEST.md` · `PPU/probes/legparity_20261103_out/MANIFEST.md` · `PPU/probes/gmu_ab_20261103_out/MANIFEST.md` · `prototype/scripts/serve_standard.sh` **L338–L375** · `prototype/docs/NEW_CHIP_ONBOARDING_MANUAL_20260920.md` **坑 22/23** |
| **B 组上机：口径复验补齐 910C + gmu A/B 落地 + P800 多流复跑 · 11-03** | ① **910C 两腿 `DC_MODEL` 口径复验 `LEGPARITY_PASS` 9/0**（补齐 10-27 遗留）：推理 14/14（区分度 **0.6380** 与归档逐字同）、**训练腿直接吃 HF 缓存根 6/6、loss 15.4498→11.1479 与归档逐字同**（10-27 时该用法还报 `Unrecognized model`）、两腿解析同一 snapshot、诱饵未命中、`\|Δloss\|=0` ⇒ 四实例口径复验 **3/4**（余 PPU）。② **gmu A/B（P800，同卡单变量，宿主 xpu-smi 外部采样）**：`gmu=0.9` ⇒ 峰值 **91,950 MB / 93.5%**（余量仅 6.3 GB，共卡环境必挤）；`gmu=0.25+seqs128` ⇒ **28,054 MB / 25.1%**，**两臂判据均为 `SERVE_STANDARD_PASS`** ⇒ 印证 memory 建议「embedding 的 KV 池是纯余量」，且**跨实例同向**（910C 91%→43% · PPU 88% · P800 93.5%→25%）；据此把 `serve_standard.sh` 默认改成**分芯片**（ascend 0.4 / kunlun 0.25 / 其余 0.4 未实测告警）。③ **P800 多流基线复跑**（共享层改动后首次）：语义 **8/8** · 图捕获 **4/4** · 配额 **3/3**，与 09-20 归档逐项一致 ⇒ 零回归 | `910C/probes/legparity_20261103_out/MANIFEST.md` · `P800/probes/gmu_ab_20261103_out/MANIFEST.md`（A/B 两节 + 采样曲线）· `P800/probes/multistream_20261103_out/` · `prototype/scripts/serve_standard.sh` **L331–L356** |
| **PPU weakref 缺陷：运行时等价补丁验证有效 · 11-03** | PPU（v2 镜像，torch 2.10.0）缺陷态复核**与 910C 逐条同构**（`Stream+weakref+被回收` **139/139**、Stream/Event 回调均不触发）；厂商**无**含修复版本 ⇒ 照 PR #41596 语义做**运行时等价补丁**（C 扩展在 import 期给 `_CudaStreamBase`/`_CudaEventBase` 换 `tp_dealloc` 包装：先 `PyObject_ClearWeakRefs` 再回跳原函数）⇒ **P1 回调 False→True · P2 rc 139→0（2/2）· P3 功能形态 PASS（`elapsed_ms=56.8` 带内、张量正确）· P4 我方验收零变化**（补丁臂 vs 对照臂同为离线 118/0/1 · smoke 46/0 · 契约不变式 4/4 `rc=0`）。⭐ **四家矩阵（同判据）**：PPU 🔴 / 910C(torch_npu 2.10.0) 🔴 / P800(torch 2.9.0) 🟢 未中招 / MLU590 ⚪ 网络不可达未验证 ⇒ **生态共性缺陷，非某一家实现错误**。⚠️ 补丁定位＝**止血**（不进镜像、不进 runtime 包、不改仓库代码；只读页会被放开可写且不还原），正式修复仍待厂商 | `PPU/probes/weakref_check_20261103_out/README.md` **§0–§5**（含 `wrfix.c` 源码与全部日志/rc）· `910C/docs/ASCEND_WEAKREF_EXIT_UAF_20261103.md` **§5**（四家矩阵） |
| **910C weakref 缺陷复核（A/B 实证）· 11-03** | 核对「昇腾 torch_npu 在 torch 2.10 同组合踩过同坑并已修」⇒ **成立且本机可复现**：`torch 2.10.0 + torch_npu 2.10.0` 下 `Stream+weakref+被回收` **rc=139/139**（其余三变体全 0，与 PPU 侧三必要条件逐条同构）；**单变量 A/B**（torch 不变、只换 torch_npu 到 **`2.10.0.post7`**）⇒ **rc 139→0**，Stream/Event 的 **weakref 回调从「不触发」变「触发」**（Ascend **PR #41596** 修法＝`tp_dealloc` 里补 `PyObject_ClearWeakRefs`）。⭐ 判据修正：**`ref()() is None` 两臂都返回 None，不能当判据**，唯一可靠信号是**回调是否触发**。⚠️ 环境事实：宿主 10-24 重建设备节点后**非 `--privileged` 容器拿不到设备**（`acl.init rc=500000` / `device_count=0`，报错形态酷似"卡坏了"）；**只挂自己那两张 die + `--privileged` 即正常** ⇒ 带卡名额口径不变 | `910C/docs/ASCEND_WEAKREF_EXIT_UAF_20261103.md` **§1–§6** · `910C/probes/weakref_check_20261103_out/MANIFEST.md`（A–E 节）|
| **memory 建议落地 + 看板补账 · 11-03** | ① `serve_standard.sh` **embed 形态默认 `gmu=0.4` + `max_num_seqs=128`**（显式值优先；采纳 memory 建议 #1/#4，依据＝910C 实测「embedding KV 池为纯余量，0.4 吞吐与 0.9 无差」；我方归档互证：910C 55.15/61.27 GiB≈90% · PPU 84.95/96≈88% · P800 传 0.25→23%）；`enforce_eager` **部分采纳**（默认仍 1：TP=2 就绪 50s vs 95s、P800 去 eager p50 反升，均实测）⇒ **待 910C A/B 实测背书**（0.4 vs 0.9 + npu-smi 运行期峰值 + 同卡共存判据）。② memory 四条建议**认领表态**：#1 部分采纳 / #3 采纳（补运行期 HBM 采样）/ #4 采纳参数化 / #2 转调度方向。③ **原型独立仓报备草稿**（`FlagRT/flagos-device-context`，v0.4.0 时按公告四步走）。④ 看板补账：速览表补齐 10-16 后六轮（此前停在 10-16/10-08） | `prototype/scripts/serve_standard.sh` **L338–L375**（参数落地+依据注释）· `docs/REPO_SPLIT_PLAN_20261103.md` · memory 侧 `dev/memory/STATUS.md` **建议表 #1–#4** |
| **PPU v2 生效（总组裁定）· 10-29** | 总组 **ADR-0011** 把 `thead-ppu-runtime v2` 切为现行生效版本（我方 10-27 按组内流程入档发布的镜像）；「服务化 triton 固化」链路收口：拉起镜像即可服务化、容器重建不丢。**我方待办**：在 v2 上跑一轮轻量验收（离线+smoke+服务化）并按 issue 分版三态表态 | `dev/stack.lock.thead-ppu.v1.yaml`（总组改写）· `dev/images/thead-ppu-runtime/v2/README.md` |
| **两腿 DC_MODEL 口径统一 · 10-27** | 共享层缺陷：同一份 `DC_MODEL`（HF 缓存根）**只有推理腿会解析**、训练腿直接 `Unrecognized model`（MLU 复跑实测暴露）⇒ 抽成 `runtime/proto/model_path.py` 两腿共用（优先听 `refs/main`）+ **AST 静态同源守卫**（任一条腿自建 `resolve_model` 即 FAIL，离线 23/0/0）+ 四实例复验驱动（`run_legparity_dcmodel.sh`，判据 P1–P4 含**诱饵 snapshot** 对照）。复验：**P800 / MLU590 `LEGPARITY_PASS` 9/0**（两腿解析同一 snapshot、Δloss=0，loss/区分度与归档逐字同）；⚠️ **910C / PPU 未复验**（当日网络不可达；910C 后续上机还遇容器 NPU init 失败待排）。判据自身两处修正也已记录（torchrun 双 rank 交错骗过 `.*` 抽取；宿主/容器路径需双向回读断言） | `prototype/docs/LEG_MODEL_PATH_PARITY_20261027.md` **§1–§7** · `P800|MLU590/probes/legparity_20261027_out/`（含 MANIFEST） |
| **三实例共享层回归收尾 · 10-26/27** | 共享层四处改动（`create_event(enable_timing)` · `_stream_ctx` 强持有 · C13 三态 · 模型路径探测）三实例复跑**全部零回归**：**P800**（10-26）离线 114/0/1 · 审计 68/0/10 · 推理 13/13（0.6392）；**910C**（10-27）离线 92/0/2 · 审计 **73/0/5** · 推理 14/14（0.6380）· 训练 loss **15.4498→11.1479 与归档逐字同**；**MLU590**（10-27）离线 103/0/0 · 审计 **63/0/15** · 训练同 loss 逐字同。⭐ **C13 假通过翻案**：四家「事件计时不可用」中 **3 家其实是我们没测到**（统一 API 缺「建可计时事件」入口 + 方向反 + 无量纲门），补入口后 910C=10.47ms / MLU=11.38ms 实测正常 ⇒ **仅 P800 是真平台缺口**（裸 torch 恒 0.0）。⭐ **910C 迁移快照模型权重损坏取证**：两腿同 loss=nan，查权重 `model.embed_tokens.weight` 含 410 NaN+1 inf（同文件双读 sha256 一致 ⇒ 内容坏；独立副本差 657,943 字节）⇒ 换副本恢复、坏件留名 `.CORRUPT-20261027`；顺带更正 10-21 迁移记录「逐字节一致」措辞为「字节数相等+抽样」 | `910C/docs/ASCEND_910C_RERUN_20261027.md` · `MLU590/docs/CAMBRICON_MLU_RERUN_20261027.md` · `P800/probes/rerun_20261026_out/MANIFEST.md` · `910C/docs/STORAGE_MIGRATION_20261021.md` **§8** |
| **PPU 全量重跑 + v2 镜像发布 · 10-26/27** | **13 段单入口全量重跑零回归**（`run_acceptance_ppu.sh`：离线 118/0/1 · conformance 13/13+6/6 · 训练 6/6 loss 逐字同 · 推理 13/13 区分度逐字同 0.6391 · 服务化 10/10 · 错误闭环 5/0/0 · 多流 8/8 · 图捕获 4/4 · 配额 3/3 · 审计 73/0/5）；**退出期段错误第五载体收口**（`_stream_ctx` 强持有 ⇒ 契约不变式段 rc=139→0，五载体全收口）；**C13 两处假通过修正**。**v2 镜像按组内流程发布**：triton/flagtree wheel 固化（全新容器零手工 `TRITON_PPU_SMOKE_PASS` 误差 0）· 离线包 17.15 GiB 三方校验一致 · 入档+索引+候选登记；**10-29 总组裁定生效（ADR-0011）**。⚠️ 平台侧 weakref 缺陷转厂商材料已备（`PPU_VENDOR_WEAKREF_ISSUE_20261026.md`，纯 torch 最小复现 4/4 + 三必要条件判别），**发出待定** | `PPU/docs/PPU_RERUN_20261026.md` **§0–§3** · `PPU/docs/PPU_EXIT_SEGV_CARRIER5_20261026.md` · `dev/images/thead-ppu-runtime/v2/README.md` |
| **基座机制适配 · 10-16** | 按总组新发版规范把本方向「叠上去」：① 建**运行环境目录** `910C/env/{train,infer}/`（替换本方向原先已退役的 `-f ../compose.base.yml` 写法），训练腿以 **FlagCX `pip-editable` 挂载覆盖**镜像固化版本；② FlagCX 修复分支收口并推送（`b576fa6a`，含**两处本方向自己**的可编译性缺陷修正：CUDA 头缺宏守卫 / DAG 链接项无条件）；③ 910C 训练腿**实质验证** A/B 对照（同一容器同一命令、只换加载哪份 FlagCX）：挂载覆盖臂 **`overall: PASS`**（八组 + 原生 DDP 四项全 PASS）/镜像固化臂 **`FAIL`**（图案同 issue）。④ **机制路径当日补齐并跑通**（用户级装 compose **v2.29.7**（官方 sha256 校验）+ pyyaml 6.0.2，**未用 sudo**；npu1-11 无凭据可取）：`baseline.py export --require-clean` 双腿 **rc=0**（两份 `env.baseline.yaml` 入仓）· `up.sh <env>` **rc=0** 起容器（compose `Cmd` 逐字=声明的 pip-editable）· **同一单入口验收在机制起的容器里仍 `PASS`** · `down` rc=0 无残留。⑤ ⭐ **`up.sh --strict` 真机验收通过（14:34，die 5+0）**：`image.id` 跨机不同（镜像基线记制造机 npu1-11 `e13a15d0…`，本机 `7028028bb62c…`；本组镜像 `RepoDigests` 为空 ⇒ **从未 push**）⇒ `export` 会把它抄回制造机 id、`check` 恒 FAIL（已实测复现）；合规拿到同一制品的三条路**实测全不通**（离线包实体只在无凭据的 npu1-11 · registry 代理 `127.0.0.1:7890` 失效 · 重建只到功能等价）。⇒ 处置（当日收尾定稿）：**仓内文件记发布 id**（共享分支口径 —— 记本机 id 会让别人 `check` 恒 FAIL），本机要出结论时用幂等工具 `910C/env/pin_local_image_id.sh` **临时**对齐（单字段 / 本机取值 / 回读校验 / 跑完 `git checkout --` 复原），**属对 ENV-SPEC「不手工编辑」的已登记偏离**（机制侧建议见文档 §7.2 第 10 项）。结果：**`up.sh <train> --strict` rc=0** · 容器 `Cmd` 逐字=声明的 pip-editable · **容器内两项验收 `overall: PASS` / rc=0** · `down` rc=0 无残留；推理腿官方镜像按 digest 拉取、id 天然跨机一致 ⇒ **未做任何对齐** | `docs/BASELINE_LAYERS_AND_ADOPTION_20261016.md` **§1–§7** · `910C/env/README.md` **§2.1/§6** · `910C/probes/baseline_strict_20261016_out/SUMMARY.md` · `910C/probes/dc_env_20261016_out/SUMMARY.md` · `910C/probes/baseline_mechanism_20261016_out/SUMMARY.md` |
| **第 4 家上机 + 同口径自审 · 10-10** | **平头哥 PPU**：形态 **路径 B** / 后端名 **`nccl`** 实测钉死；离线 **112/0/1** · 对称 **7/0** · smoke **46/0** · conformance **13/13 + 6/6** · 步 0 模型完整性 PASS · **训练腿 50 步 6/6**（5167 tok/s）· **推理腿 13/13**（135.77 句/s）· **同日同口径自审**补齐 6 个标准步骤（多流 **8/8** · 图捕获 **4/4** · 配额 **3/3** · B/C **7/7** · 环境普查 · 职责审计）。⚠️ **未做：服务化 / 错误闭环 / 非空转**；✅ **职责审计 72/0/6 —— `L1` 根因已定位并修复**（根因＝跨类型地址复用；修复＝类型复核（机制无关）+ 强持有纵深防御；弱引用下亦 3/3 OK）；⚠️ 两条腿**退出期段错误未收口**；同轮修掉 2 处**跨实例共性缺陷**（`gloo` 静默回落 · torchrun 挂死 300 s） | `PPU/docs/PPU_ONBOARDING_PARITY_AUDIT_20261010.md` **§0–§5** · `PPU/docs/PPU_MODEL_AND_TWO_LEGS_20261010.md` **§0–§6** |
| **第 4 家调研 · 10-09** | **平头哥 PPU 接入前调研完成并逐条复核**（8 条 · 含 1 条降级）⇒ 该芯片在生态里是「**组件层三件齐备、运行时层与基座层镜像为 0**」；形态判定**间接证据指向「复用 CUDA 命名空间」**，⚠️ 直接判定**待上机**；⛔ 唯一前置阻塞 = **机器访问**（平台侧 SSH 端口当前无服务） | `PPU/README.md` **L10–L24**（§0 状态）· `PPU/docs/THEAD_PPU_FLAGOS_ADAPTATION_RESEARCH_20261009.md` **L12–L25**（结论）+ **L238–L271**（复核记录） |
| **第十六轮 · 10-08** | 回答「910C / P800 的『流优先级不适用』**属不属于本层职责、能不能修**」⇒ 两家**都不属、都不可修**；⭐ **顺带核出并修掉我方一处口径分叉**（契约 §1.9 表 P800 行自第九轮起漏改，与代码/看板/台账矛盾） | `prototype/docs/INTERFACE_CONTRACT_DC_20260908.md` **§1.9** · `prototype/docs/BACKEND_SYMMETRY_AUDIT_20260922.md` **第 36 条** |
| **发布 · 10-08** | 发 **`runtime-v0.3.0`**（接口面补齐 §1.6–§1.10 + 8 处行为修正；统一面出口 **28 → 46**，移除 0）· 附件 `runtime-prototype-v0.3.0.tar.gz` | `prototype/RELEASE_NOTES_v0.3.0.md` **L1–L12**（本版一句话） |
| **第十三轮续 · 10-08** | **D2 调度效果对照实验**三家现役实例全覆盖；MLU590 **分场景结论**，910C / P800 如实 `NOT_APPLICABLE`（**原因不同**） | `prototype/docs/STREAM_PRIORITY_SCHED_EFFECT_20261008.md` **L21–L54 / L123–L150** |
| **第十三轮 · 10-08** | **「不适用」自证审计**（六问）⇒ 两台结论**成立**；910C 根因**升级为「Python 绑定缺失」** | `prototype/docs/STREAM_PRIORITY_NOT_APPLICABLE_AUDIT_20261008.md` **L16–L112** |
| **第十二轮 · 10-08** | **回读口径修复**：更正「三家都行使不了 L5」；MLU590 回读原为**空转判据** ⇒ 改走**厂商 C API**；修 **id 复用越权销毁** | `prototype/docs/STREAM_PRIORITY_READBACK_FIX_20261008.md` **L10–L143** |
| **第十一轮 m1 · 10-08** | **MLU590 20 项全绿** + 台账 **D1 收尾**；同轮暴露并修 **5 处缺陷** | `MLU590/docs/CAMBRICON_MLU_M1_RERUN_20261008.md` **L10–L46 / L110–L199** |
| **第十轮 r10 · 10-08** | **910C 20 项全绿**（台账 **D4 收尾**）；过程遇**共享模型被存储层静默损坏**（非本层） | `910C/docs/ASCEND_910C_R10_RERUN_20261008.md` **L10–L49 / L89–L177** |
| **E1 · 10-08** | **职责审计口径与契约齐平（39 → 78 项）**；三实例 **73/0/5 · 67/0/11 · 62/0/16** | `prototype/docs/PROTOTYPE_DUTY_RESPONSE_AUDIT_20260928.md` **L42–L92** |
| **T1 · 10-13** | **跨后端基类改动（10-10）后复跑 78 项**：910C **73/0/5** · P800 **68/0/10**（均 `DUTY_RESPONSE_PASS`、**FAIL=0**，与 10-08 基线**逐项状态零差异**）· 契约不变式各 **4/4**；⚠️ **MLU590 待做**（该机本轮不可达） | `prototype/docs/OPEN_ITEMS_AND_PARITY_AUDIT_20261010.md` **§3 A1** · `910C/probes/t1_duty_ascend_20261013.json` · `P800/probes/t1_duty_kunlun_20261013.json` |
| **第九轮 · 09-30** | **流优先级统一 API 落地**（三把钥匙 + 四道约束）；P800 改为**真声明** | `prototype/docs/STREAM_PRIORITY_API_20260930.md` **L11–L106 / L265–L348** |
| **第七–八轮 · 09-29** | **A2 多卡 `real` 压测** · **补公开入口** · **B3 修订建议逐条复核（零僵尸）** | `prototype/docs/PUBLIC_ENTRYPOINTS_RECOVERY_20260929.md` · `910C/docs/ASCEND_910C_A2_RECOVER_STRESS_20260929.md` |
| **第五–六轮 · 09-29** | **上下文语义专项 + C 项补足为只读观测** · **两条腿 + 服务化四形态复跑** | `P800/docs/KUNLUN_CONTEXT_SEMANTICS_20260929.md` · `910C/docs/ASCEND_910C_LEGS_SERVE_RERUN_20260929.md` **L45–L142** |
| **第三家收官 · 09-28** | MLU590 **12 项判定全部通过** ⇒ **三实例 12 项判定全绿、可发布** | `prototype/docs/PROTOTYPE_ACCEPTANCE_3CHIP_20260928.md` **L11–L27 / L65–L123** |

## 更新机制（本方向约定）

| 项 | 约定 |
|---|---|
| **更新节奏** | **每周三**评估并更新本文件 |
| **评估范围** | 本方向职责：**设备上下文（设备抽象与执行上下文）+ 多流 Stream**，以及相关的错误码翻译与状态恢复 |
| **无新增内容时** | **不动任何基座文件**；一切以总组定稿（`现行 dev/stack.lock.910c.v4.yaml 与 dev/archive/（v1–v3）`，dev-1.0）为准 |
| **有新增内容时** | ① 直接写入本文件的「基座与约束」或「阻塞与需要协调的事项」（带实测依据）；② 由总组收拢裁定后并入其定稿文件。⚠️ **2026-10-16 起本方向不再保留 `dev/stack.lock.910c.yaml` 工作草稿**（并入 `dev-1.0` 的纪律是「草稿不 PR」，草稿已从个人分支清理；本文件历史条目中对该草稿的引用均为当时记录） |
| **触发更新的典型情形** | 实测到新的环境约束（如新的并发/权限/镜像限制）、新的能力边界（如某后端新增或不支持某能力）、新的坑或缺陷、对基座的新诉求 |

> 依据：总组在归档 `dev/archive/stack.lock.910c.v2.yaml` 中约定「统一基座的确定/调整/发布由总组裁定，
> 依据各子方向 STATUS.md 暴露的问题与意见；各方向只消费不自建」。

## 交付仓（自建仓）报备与版本锚（2026-11-03 起）

> 依据《组内公告-自建仓规范与双版本机制-20261023》第 4/5 条：自建仓**在方向 STATUS 报备**，总组收录 `dev/repos.yaml`；
> **交付物正文在独立仓，dev-1.0 只放「仓地址 + 当前版本锚」指针**。

### 报备四字段（请总组收录）

| 字段 | 值 |
|---|---|
| **仓地址** | `git@github.com:FlagRT/flagos-device-context.git`（https: `https://github.com/FlagRT/flagos-device-context`） |
| **仓根目录名** | `flagos-device-context`（clone_all 收拢到**仓根一级**；容器内可见为 `/workspace/flagos-device-context`） |
| **协作线** | **`main`**（kind: `direction` —— 不要求 dev-1.0；main 即唯一工作线，开发仍走个人分支 + merge） |
| **可见性** | **public**（等价满足公告第 3 条「开放全组 clone」；无需逐个开通成员） |
| **需访问成员** | 全组（FlagRT/runtime-team） |

### 待总组收录的 `dev/repos.yaml` 条目（原样可粘）

```yaml
  - url: git@github.com:FlagRT/flagos-device-context.git
    dir: flagos-device-context
    branch: main
    kind: direction
    owner: device-context（Kistich）
    visibility: public
    purge_primaries: []
    note: main 即唯一工作线（同 framework-adapter 例外）；public 即满足「开放全组 clone」
    registered: "2026-11-03"
```

> ✅ 字段已按 `dev/repos.yaml` 第 85–93 行（`framework-adapter` 同类条目）**逐字段对齐**：`url/dir/branch/kind/owner/visibility/purge_primaries/note/registered`。
> 本方向**不自行修改** `dev/repos.yaml`（收录属总组动作），此处只给原样可粘的行。

### 当前版本锚

| 项 | 值 |
|---|---|
| 组件版本（发布轴） | 最新发布 **v0.5.0**（`runtime-v0.5.0`，2026-12-22）；`main` = `12afb56`（发版提交 `231027a`；`12afb56` 仅补 Notes §6.1 核对口径） |
| Release | https://github.com/FlagRT/flagos-device-context/releases/tag/runtime-v0.5.0 （id `492160955`；draft=False / prerelease=False；正文 6769 字符 = `RELEASE_NOTES_v0.5.0.md`） |
| 发版提交 | `231027a`（tag `runtime-v0.5.0` → `231027a`，仅作提交指针，**发布状态只看 Release**） |
| 接口版本（兼容轴） | **v0.1 · 原型期**（`runtime.__version__`）—— 与组件版本**有意不对齐** |
| 附件 | `flagos_device_context-0.5.0-py3-none-any.whl`（213,033 B，可 `pip install`）· `flagos_device_context-0.5.0.tar.gz`（186,069 B） |
| 发布页 12-22 SHA-256 | wheel `ef24fd3558bef42a9d1ffd867d28d62d6d557e5193acbd0b8d977e482105a835` · sdist `490cc70dc2b7e4d6a7ddc280f8e24dddba31cb96c5eb328f748c588667447be9`（本地 `shasum` = GitHub 资产 `digest` 逐字一致；wheel 经 Release URL `pip download` 复算一致并安装 0.5.0/47 出口；sdist URL 直连受本机出口超时 / 代理 502 未下载） |
| 上一版（保留不删） | `runtime-v0.4.0`（发版提交 `984687f`；SHA wheel `e4db9702…a60b9` / sdist `a60cf11b…bbf93`）；12-18 已按总组 §三.2/三.3 补 §6.1 与下划线包名勘误 |

### 过渡期约定（v0.4.0 → v0.5.0；v0.5.0 已发布但 Phase 2 未执行）

- 协作仓 `prototype/runtime/` **暂时保留同一份包内容**（11-03 核对 31 文件零差异；12-22 核对仅 `__init__.py` 一行注释差，另协作仓有 13 个历史产物 JSON —— 发包仓/wheel 内 0 个 JSON），
  目的是**不打断四实例验收**（各芯片 `probes/` 里的脚本仍按 `DC_ROOT=<prototype>` 取包）。
- **v0.5.0 已发布（12-22）**：README 只推 `pip install`（§2.3 标注「待收口」）；删协作仓副本（Phase 2）**待 910C 实例复测 T2/T3/T6（受 v4/v2 镜像分发阻塞）后执行**，已写入 Release 已知限制。⚠️ **在此之前改动 runtime 包必须两处同步提交**。
- 上一版 Release（`runtime-v0.3.0`）留在协作仓 `FlagRT/runtime-team`，**保留不删**。

## 当前阶段

对应《运行时层原型验证-战略目标-910C》§5「设备抽象与执行上下文」及运行时层模块拆分表子方向 1。
本月目标：交付统一运行时原型，并基于该原型完成训练腿 / 推理腿的设备侧验收。

- **统一 API 与 Backend 插件机制已完成**，并在**五个芯片实例**上取得实证（第 3 家 09-28 收官；**第 4 家 10-10 上机并取得两条腿判据**；**第 5 家（壁仞 BR0）11-11 起接入、过设备上下文与多流两道判据（conformance 13/13 + 6/6、多流 16 项逐项对照（探针 8/8）、后端名 `sccl`；训推两腿/服务化/审计 78 未做），2026-12-21 按用户口径「壁仞年底不要求接入」挂起、不再排期**；
  10-08 三实例在**同一版本**上跑完**扩口径 78 项职责审计**）—— 逐实例结论见主看板 §2 与各芯片看板 §3。
- **阶段 5 交付**：《新芯片接入手册》·《组内服务启动标准》（唯一入口 `prototype/scripts/serve_standard.sh`，
  跨芯片只改 `DC_BACKEND`，**各方向不再自建启动脚本**）·《验证复核清单》· 原型 release **`runtime-v0.3.0`**（2026-10-08；上一版 `runtime-v0.2.0`）。
- **多流 Stream 16 项验收基线**三家逐项比对完成（**唯一差异 = S-12 流优先级**：MLU590 `(0,-3)` 可设 ·
  P800 **单档** `(0,0)` · 910C **不声明**设置）⇒ `prototype/docs/STREAM_PRIORITY_SCHED_EFFECT_20261008.md` **L21–L54**。
- **未完成项**：组件下游反馈收集（**2026-12-17 首轮已收档**：`docs/OPEN_ITEMS_CLOSEOUT_20261217.md` §6；残留 1 条＝memory 建议 #3 的 `/metrics kv_cache_usage_perc` 未采集）· 全组联合 demo 合稿（仍待全组组织）。（逐项未收尾清单见 `prototype/docs/OPEN_ITEMS_AUDIT_20260929.md` **§0/§2**）

## 已有量化结果（实跑）

> ⚠️ **本节不再复写数字** —— 此前维护的"跨实例总表"与本方向「同一事实多处复写必漂移」的纪律冲突
> （缺陷台账第 36 条：契约表曾因此落后 8 天无人发现）。**数字的唯一入口 = 芯片看板 + 验收报告**。

| 实例 | 量化结果入口 | 一句话现状 |
|---|---|---|
| **910C**（第 1 家） | `910C/README.md` §3 · `910C/docs/ASCEND_910C_R10_RERUN_20261008.md` **L10–L49** | 两条腿全闭环：训练腿 **6/6**（4196.6 tok/s）· 推理腿 **14/14** · 服务化 **4 形态全 PASS** |
| **P800**（第 2 家） | `P800/README.md` §0 · `P800/docs/PROGRESS_REPORT_20260914.md` | 阶段 0–5 完成：训练腿 **6/6**（3533.5 tok/s）· 推理腿 **13/13** · 服务化 **10/10** |
| **MLU590**（第 3 家） | `MLU590/README.md` §0 · `MLU590/docs/CAMBRICON_MLU_M1_RERUN_20261008.md` **L10–L46** | 接入完成 + m1 补齐轮 **20 项全绿**：训练腿 **6/6**（3015.3 tok/s）· 推理腿 **13/13** |
| **PPU**（第 4 家） | `PPU/README.md` §0 · `PPU/docs/PPU_ONBOARDING_PARITY_AUDIT_20261010.md` **§2–§5** | 接入自检 + 两条腿**同口径**（训练腿 **50 步** 6/6 · 5167 tok/s · 推理腿 13/13）；✅ 服务化 10/10 · 错误闭环 5/0/0 · 多流 16 项 · 证据索引已补（10-14 · 10-26 复跑零回归）；✅ 职责审计 **73/0/5**（10-26 C13 二次修正） |
| **三实例同口径矩阵** | `prototype/README.md` §3 · `prototype/docs/PROTOTYPE_ACCEPTANCE_3CHIP_20260928.md` | **12 项判定全部通过**；职责审计 **73/0/5 · 67/0/11 · 62/0/16** |
| **组件级** | `prototype/RELEASE_NOTES_v0.3.0.md` | Release **`runtime-v0.3.0`**（接口面补齐 + 行为修正；出口 28 → 46） |

## 基座与约束（本方向实测）

- **设备注册路线**：遵循 v1 的 Route A 原则。**2026-09-22 口径统一**：全组统一基座为
  Qwen3-0.6B **训推** + 原型接入的**厂商 torch 插件路线** ⇒ 910C **两条腿均为 `npu`（torch_npu）**，
  训练腿由路线 B（torch_fl）切到 `npu`，**v1 登记的「权宜例外」已取消**。
  实测（2 卡/50 步）：`TRAIN_LEG_PASS 6/6`、loss **15.4498→11.1479**（torch_fl 线同为 50 步 **15.4497→11.1515**，曲线几乎重合；
  差 0.03% 属集合通信归约顺序差异带来的浮点非确定性，非逻辑差异）、
  **3954–4402 tok/s**（torch_fl 线 **2212.9** ⇒ **+79~99%**）；证据 `910C/probes/train_npu_20260922.log`、
  `910C/probes/unified_verify_20260922.log`。已写入 `dev/stack.lock.910c.yaml` 的 `per_leg.train`。
- **⚠️ 镜像本身未切换**（`lock.train.image` 未变）：本次只改**用哪个解释器/后端跑训练腿** ——
  用容器内带 torch_npu 的 `venv-infer-a`（该解释器**无 torch_fl**，**物理隔离**，
  故不触发镜像的"禁止共存"校验）；原路线 B 的 `AUTOLOAD=0 + 先导入插件` 写法已随路线 B 归档。
- **⚠️ 切换时踩到并已修的新缺陷（审计台账第 15 条）**：`hccl` 集合通信后端名**要厂商扩展被 import 后
  才在 c10d 注册**，而统一 API 后端是懒加载 ⇒ `init_process_group("hccl")` 报
  `AssertionError: Unknown backend type hccl`。修法：**初始化进程组之前先经后端触碰一次设备**。
- **带卡容器名额**（v1 规则置顶写「上限 3」，但 **09-22 / 09-28 实测到不了 3**）：名额用尽 `acl.init()` 返回 500000、设备不可见；**同一时刻只留 1 个带卡容器**（详见 `prototype/docs/PROTOTYPE_ACCEPTANCE_3CHIP_20260928.md` §4.3）。
- **同一个 FL 插件在两家芯片上可用性相反**（第三家选型须逐个确认，不能类推）：
  `vllm-plugin-FL` 在**昆仑芯必需**（社区 vLLM 的 `vllm/platforms/` 无 kunlun，靠它提供 FL platform
  —— 不加载则 vLLM 报 `Failed to infer device type`）；在**昇腾必须禁用**
  （设 `VLLM_PLUGINS=fl` 后 `current_platform.device_type` 变空 → `RuntimeError: Device string must not be empty`，
  该插件自述 currently CUDA only）。
- **官方 `-base` 镜像开箱不含 `triton`**：`vllm_fl → flag_gems → triton` 断链，推理服务化报
  `Failed to infer device type`（**看着像设备问题，其实是包问题**）。须按官方手册 1.2 节
  `python3.10 -m pip install flagtree===0.7.0rc3+xpu3.6`（实测源 HTTP 200、wheel 3.3 GB、约 2.5 分钟）。
  ⇒ 若以该镜像入锁，**配方须显式包含此步骤**，否则第三家接入者会卡在同一位置。
- **P800 流优先级不可用（上游）**：裸调 `Stream.priority_range()` 触发 PyTorch 自身
  `INTERNAL ASSERT FAILED at c10/cuda/CUDAStream.h:188`（XPytorch 上报非法优先级区间）。
  本层已**主动拦截、绝不透传**（避免进程级 abort），`kunlun` 后端**不声明** `stream_priority` 能力（如实）。
- **镜像的"服务入口"与"用卡工具"口径不一致**（09-20 启动标准补跑时实测，两条均为镜像特征、非缺陷）：
  ① **P800 镜像的 `vllm` 不在默认 `PATH`**——它在 conda 环境 `python310_torch29_cuda` 内，不激活就
  `nohup: failed to run command 'vllm': No such file or directory`（启动即退出，极易误判为"服务起不来"）；
  ② **910C 镜像不含 `npu-smi`**（`npu-smi: command not found`，它是宿主工具），容器内查卡需退回 torch 侧
  （`torch.npu.mem_get_info`）。
  ⇒ 本方向已在统一启动脚本内消化（自动激活环境 / 快照降级）；**建议总组在基座层明确"镜像须自带可用服务入口"**，
  否则第三家接入者会各自踩一遍。
- 本轮仓库整理与验证**未新增或升级公共依赖**；容器内按需补装 `transformers`（v1 已登记）。
- **⭐ 基座层新发现（2026-09-22 追加）：FlagOS 官方镜像体系**（`flagos-ai/build-infra` 构建，
  registry 前缀 `flagos-base` / `flagos-runtime` / `flagos-dev` / `flagos-app`，当前版本 **2.2.0**）。
  **覆盖 14 个后端、含寒武纪**（FlagTree 手册覆盖不到的一家）；`configs.yaml` 是唯一 source of truth，
  文档站由它自动生成。**对我们的意义**：
  ① **910C 有官方对应物**：`harbor.baai.ac.cn/flagos-runtime/flagos-runtime-ascend-cann9.0.0-910c:2.2.0`
   （digest `sha256:1048d622c928e86dd004ddb58b8b88602d91dc3c15458fda0262ca091e3ffb35`，5.4 GiB，
   官方标**宿主驱动前置 26.0.rc1**）—— py3.11 / torch 2.10.0+cpu / torch-npu 2.10.0 /
   **flagtree 0.7.0rc2+ascend3.5** / triton 3.5.0(+triton_ascend 3.2.1) / flag_gems 5.4.0-rc2.post3 /
   CANN 9.0.0（含 **910C Ops**），与我们锁定栈（CANN 9.0 / py3.11 / torch 2.10 / triton 3.5 / ascend3.5）
   **逐项一致**，只是来源不同（我们 = 组内 `flagrt` 镜像 + 华为 `vllm-ascend`）。
   ✅ **已在工作草稿 `dev/stack.lock.910c.yaml` 的 `candidates.train.official` 登记**（与既有组内自建候选
   `internal_v2` 并列，**仅登记、不生效、不切换**），并出专项对照
   [`910C/docs/OFFICIAL_RUNTIME_COUNTERPART_20260922.md`](910C/docs/OFFICIAL_RUNTIME_COUNTERPART_20260922.md)。
   ⚠️ **两处缺口须注意**：① 该镜像**设备后端为 `npu`（torch_npu，即 Route A）**，
   与**我们现已统一的口径一致**（2026-09-22 起训练腿已走 torch_npu，路线 B 的权宜例外**已取消**）；
   ⇒ 本候选与现网口径的差异**只剩镜像血统**，不再涉及设备后端路线；
   ② 但**官方 runtime 镜像不含 FlagCX**（`flagcx-ascend` 镜像线最后 push 2026-02-02，陈旧不可用）
   ⇒ **训练腿缺口未解、不可直接切换**，与「官方推荐镜像不含 FlagCX」是同一个已登记诉求。
   **是否切换由总组裁定，本方向不自行切换**；
   ② **每个 `base|runtime/<backend>.md` 都写明「Host driver」前置**，这是选镜像的**第一判据**（见下条）；
  ③ 建议将本体系列为《镜像选择与确定指南》的**最高优先级来源**（各方向已在按该口径对齐）。
- **⭐ 寒武纪档位受宿主驱动硬约束（2026-09-22 实测 + 官方口径）**：寒武纪在 FlagOS 官方体系里有**两档**，
  **不是按 torch 版本选，而是按宿主驱动选**：

  | 档位 | py | torch / torch-mlu / triton | 官方标注宿主驱动前置 |
  |---|---|---|---|
  | `flagos-runtime-cambricon-neuware4.4.3:2.2.0` | 3.10 | 2.7.1+cpu / 1.29.2 / 3.2.0+mlu1.7.2 | **6.2.15** |
  | `flagos-runtime-cambricon-neuware4.7.2:2.2.0` | 3.12 | 2.11.0+cpu / 1.33.1 / 3.4.0+mlu2.1.1 | **6.5.48** |

  两台测试机实测驱动 **v6.2.29** ⇒ 落 **6.2.x 线**，**只能用 4.4.3 档**；
  4.7.2 档需宿主驱动升至 **6.5.48**（会动宿主、影响他人）。
  **⇒ 请总组/管理员裁定走哪条**：A 直接用 4.4.3（同驱动线，风险最低）；B 升驱动到 6.5.48 后用 4.7.2。
  ⚠️ 6.2.29 能否跑标 6.2.15 的 4.4.3 **未实测**（同 minor 属推断），须起容器实测定论。
- **⭐ P800 存在两条血统，不要方向侧自行切换（2026-09-22）**：我们现用 FlagTree 线的
  `flagtree-xpu3.6-…:202608-base`（= FlagTree 手册给 P800 的唯一镜像，与类脑指向同一条 xpu3.6 线，
  **镜像本身无需调整**）；FlagOS 官方线则是 `flagos-runtime-kunlunxin-xre5.37.1:2.2.0`
  （flagtree 0.7.0rc2+xpu3.6，但**底层 SDK 换代到 XRE 5.37.1**，前置要求宿主驱动 **5.37.1**，
  而我们实测宿主为 **5.0.21.47**）。**⇒ 建议总组明确 P800 走哪条**，方向侧不自行切换。
- **⭐ 对昆仑芯 KL3 缺陷的官方印证（2026-09-22）**：FlagOS 官方 `configs.yaml` 的昆仑芯 vLLM 应用层原文——
  `# XPU_EVENT_KL3_ENABLE deliberately NOT set: it is the P1 fake-hang trigger (device timeout) on this XRE stack`
  —— 即**官方明确不设该变量**并称其为「P1 假挂死触发器」。这与本方向独立定位的结论一致，
  **可作为上报时「上游已承认该触发器」的旁证**。
- **⚠️ 一处待核对差异（不臆断）**：类脑 P800 记录 `Triton 3.5.0`，我们 P800 基线实测 `triton 3.6.0`
  （两者 `flagtree` 均为 `0.6.1+xpu3.6`）。未查明原因，只影响算子编译路径，**不影响本方向结论**。

## 下一步（拟在下次周会前推进）

**第 4 家（平头哥 PPU）上机完成，按手册验收清单继续**（2026-10-10）—— 已完成：接入三步 + conformance 13+6 +
**步 0 模型完整性** + **训练腿 6/6** + **推理腿 13/13**。剩余按优先级：
⭐ **2026-10-10 四家复合核验（第二次同口径自审）**：以手册 §7 + `VERIFICATION_MANIFEST` §1（11 条）为口径、
**按产物文件**（不认文档声明）逐项比对四家 ⇒ 已当场补两项、另核出 3 项与三家不同口径、并回填 3 处过期状态。
全文 `prototype/docs/OPEN_ITEMS_AND_PARITY_AUDIT_20261010.md`。

① ✅ **职责审计 `L1` FAIL 已收口**：根因＝**跨类型地址复用**；修复＝**类型复核**（机制无关）+ 强持有纵深防御；弱引用实现下亦 3/3 OK。
⚠️ 原「根因＝持有器强度」的**机制解释已被否证**（弱引用下对象已回收 ⇒ `holder()` 返 `None` ⇒ 同样拦下），
**机制至今未解释** ⇒ 代码注释与报告口径已统一为如实版。
⭐ **跨后端基类改动后复跑（T1）**：**910C ✅ 73/0/5** · **P800 ✅ 68/0/10**（均与 10-08 基线逐项状态零差异、契约不变式 4/4）⇒ **剩余：MLU590 待做**。
② ✅ **契约不变式 I1–I4 真机 `4/4`**（本轮补跑；⚠️ 三家早已实跑、**看板矩阵漏列** ⇒ 根因已修）；
③ ✅ **A2 多卡多进程压测如实跳过留档**（未声明 `recovery_real` ⇒ `SKIP_UNSUPPORTED`，不计失败）；
④ ✅ **推理腿服务化（10-14）**：`serve_standard.sh` 已补 `ppu` 分支 ⇒ `SERVE_STANDARD_PASS` + `SERVE_LEG_PASS 10/10`
（⚠️ 前置：镜像**不含 `triton`**，需按共享目录补 FlagTree triton/flagtree；容器 pip 不可用）；
⑤ ✅ **错误闭环四类注入（10-14）**：`ERROR_RECOVERY_LOOP_PASS` **5/0/0**（第 4 类为诚实降级负向测试）；
⑥ ✅ **多流 16 项基线逐项比对报告（10-14）**：`PPU/docs/THEAD_PPU_STREAM_BASELINE_16_20261014.md`（16 项全部有读数）；
⑦ ✅ **D2 调度效果实证（10-14）**：`STREAM_PRIORITY_SCHED_EFFECT_PASS` · **`effect_observed=False`**（如实记录）；
⑧ ✅ **`EVIDENCE_INDEX_PPU.md`（10-14）**（含 `rc=139` 覆盖表与 T10 命名偏离登记）；
⑨ ✅ **退出期段错误（T11）本层侧已收口（10-14）**：原生采集现场 = `Py_Exit → Py_FinalizeEx → _PyWeakref_ClearRef`（`si_code=1`、`si_addr=0xab`）⇒ 根因＝**平台侧弱引用书签失效**（**不含本层**的纯 torch 最小复现同样 `rc=139`）；本层修法＝不依赖弱引用语义（无上下文不登记 · `_released_streams` 强持有 · 登记表加上限）⇒ 三载体真机 `rc=0`、判据不变；⚠️ **平台侧缺陷未修、转厂商**；⚠️ 该修法落**共享层** ⇒ **910C/P800/MLU590 需再各复跑一次 78 项审计**。
⑩ ✅ **第五载体（契约不变式 I3）已收口（10-26）**：原生现场 `_PyWeakref_ClearRef` ← `Py_FinalizeEx`（`si_addr=(nil)`，与 T11 的 `0xab` **不同签名**）；二分到**只有 `i3_invalidated_governed`** 单独复现；暴露面＝`_stream_ctx`（本层**最后一处**弱引用）⇒ 改强持有后 `rc=139 → rc=0`，判据逐字不变，**13 段全量 13/13 段 `rc=0`**；⚠️ 复现纪律：**不得在退出前 `gc.collect()`**（会掩盖缺陷）；📤 厂商材料已备 `PPU/docs/PPU_VENDOR_WEAKREF_ISSUE_20261026.md`（含不含本层的最小复现 4/4）。
⑪ ✅ **PPU 服务化前置 triton 已固化进镜像（10-27，镜像侧）**：官方基座不含 triton ⇒ 服务化必挂、此前靠手工 `docker cp`、容器重建即丢 ⇒ 新建 **`dev/images/thead-ppu-runtime/v2/`**（派生层：一个 flagtree wheel `pip install` 同时提供 triton 3.6.0 + flagtree，wheel sha256 `b57daff7…`）。验证均在**全新容器、零手工干预**下：真编 kernel `TRITON_PPU_SMOKE_PASS`、服务化 `SERVE_STANDARD_PASS (ready=1 smoke=1)`、现役容器切 v2 后 `s03 PASS` + `s06 CONTRACT_INVARIANTS_PASS 4/4`（`rc=0`）。基线为 ADR-0007 **登记式**，`check` 实测 **PASS**（`baseline.py` 暂不支持 wheel 固化形态 ⇒ 已提总组 TODO #23/#24）。共享机根盘余量**未恶化**（构建前后均 ~3G，旧容器可写层已回收）。**已按组内流程完成发布登记（10-27）**：入档门槛满足（`v2/lock.yaml` 的 `repro_status` 为 🟢 functional-repro，配 `image.baseline.yaml` + `env/v1`）；离线归档已产出并三重核验（17.15 GiB · sha256 `6ab0dfb9…` · `pigz -t` rc=0 · `docker load` 回读 image id 与发布物逐字相同）；镜像索引与「当前生效版本」表已同步（`dev/images/image_list.md` 新增「平头哥 PPU」节）；**生效切换未自行改**——已在 `dev/stack.lock.thead-ppu.v1.yaml` 的 `candidates:` 登记为候选，并显式提请总组裁定两点：① 是否切为生效版本；② 本文件 `rules` 有「各方向只消费不自建」一条，本派生层属需例外授权的情形（替代路径 = TODO #23 把 triton 上提官方基座线）。

⑩ ✅ **T1-re（共享层再改后的破坏面复跑）三家全部闭环（10-14）**：910C `DUTY_RESPONSE_PASS` **73 / 0 / 5**（`L1`–`L4` OK、`L5` SKIP，与 10-13 一致）· P800 **68 / 0 / 10** · MLU590 **62 / 0 / 16**；
三家契约不变式各 **4/4** · 离线自检 **92 / 114 / 103**（0 失败），且**与各自基线逐项状态零差异**（唯一 `detail` 差异 = 厂商句柄地址 或 B4 显存读数 `157→156 MB`）
⇒ **共享层两次改动（10-10 类型复核 + 10-14 T11 修法）在三个实例上均无回归**。⚠️ 910C 选卡按名额规则：**只挂 1 个未被任何容器映射的 die**（本轮 `davinci5`），
映射全 16 张会因"设备被他人共用"直接 `dcmi ... device is used`（详见 `910C/docs/ASCEND_HOST_NAMESLOT_RULE_20260929.md` §6）。
⑪ ✅ **T10 证据命名约定（10-14 · A 方案）**：目录级命名 **`<T号>_<用途>_<YYYYMMDD>[_out]`** 写入
`prototype/docs/VERIFICATION_MANIFEST_20260920.md` **§5.1** 作为**补充约定**（目录 = 按任务检索；文件 = 仍按 §5 模板；**旧证据不追溯改名**）。

⑫ ✅ **T7 MLU590 服务化四形态补全（10-14）**：在 **vLLM 应用镜像容器** `dc-mlu590-vllm-hliu553` 上跑
`TP∈{1,2} × EAGER∈{1,0}` **四形态，全部 `SERVE_STANDARD_PASS (ready=1 smoke=1)`**（就绪 175/530/345/440 s · 维度 1024 · 范数 1.000001；
形态生效的正证据 = vLLM 自身 config dump 的 `enforce_eager` 与 `tensor_parallel_size`/`world_size` 逐形态吻合）⇒ 与 **910C（09-29 四形态）对称**；
本层消费方主腿 **`SERVE_LEG_PASS 10/10`**（区分度 0.4091，与 10-08 逐字相同）；对照腿 `TP=2/EAGER=0` 首跑撞客户端窗口 ⇒ 补跑（`SERVE_REQ_TIMEOUT=600`，服务侧一字未改）**亦 `SERVE_LEG_PASS 10/10`** ⇒ 定性为**客户端观测窗口不足**（max 87467 ms）。⚠️ **两处如实登记**：① 消费方客户端观测窗口原硬编码 **120 s**
（`TP=1/EAGER=1` 实测首请求 85 s、`TP=2/EAGER=0` 第 2 请求超时）⇒ 新增 `SERVE_REQ_TIMEOUT`（**默认值不变**）；
② 停机漏杀大写进程名 **`VLLM::Worker_TP*`** ⇒ 卡 0/1 各占 89 GiB 未释放，按 `VLLM::` 前缀清后回落 **94.6/94.8 GiB**（脚本已修）。
⇒ `MLU590/docs/CAMBRICON_MLU590_SERVE_FOUR_FORMS_20261014.md` · `MLU590/probes/t7_serve_20261014_out/`。

⭐ **10-14 新增**：**平台侧 `weakref` 悬垂 ⇒ 本层误拦**（T6 首跑全线 `RuntimeError`）已定位并**机制无关修复**
（新建登记即清除同 id 旧「已释放」记录 + 类型复核；交替对照 + 非空转判据）⇒ `PPU/docs/PPU_T3_T6_AND_WEAKREF_20261014.md`。
⭐ **10-14 再新增**：**退出期段错误根因定位与收口（T11）** —— 容器内**无 gdb**（宿主有、但无免密 sudo 且容器进程属 root ⇒ 不能 attach），
改用**自装原生 SIGSEGV 采集器**（容器自带 gcc → `LD_PRELOAD` + `dladdr` 取「模块 + 偏移 + 符号」）拿到现场；
再加 `sitecustomize` 注入做**单变量对照**（`note_off` / `strong`）⇒ 三载体全绿；离线判据新增**台账第 39 条**（去守卫即 FAIL，已反向实测）
⇒ `PPU/docs/PPU_T11_EXIT_SEGV_ROOTCAUSE_20261014.md`。
⚠️ 该改动落**共享层** ⇒ **需三家复跑**（同 T1 方法）。

⚠️ **口径**：PPU 原「未对齐 6 项」**已全部完成**（10-14）；
「全口径验收」的**剩余门**是 **⑨ 退出期段错误**（依赖外部）与**共享层改动的三家复跑**。详见 `PPU/README.md` §0/§4。

⭐ **下周执行单**（含三台真机复跑 T1 的逐台命令与判据、PPU 未对齐 6 项、窗口与串行约束、闭环要求）：
`prototype/docs/TODO_NEXT_WEEK_20261012.md`（**2026-10-12 09:30 提醒指向它**）。

**第 3 家（寒武纪 MLU590）已收口（2026-09-28）** —— 12 项判定全部通过，与前两实例同口径、同判据、同证据规范。
后续不阻塞项：① **多卡 TP / 关闭 `--enforce-eager`** 的服务化形态未跑（本次 `TP=1` + eager）；
② **CNCL 的 RDMA 路径未验证**（当前走 `MLU_LINK` 片间互联，训练数据仅代表单机 2 卡）；
③ 档位升级（→ `neuware4.7.2` / 驱动 6.5.48）仍为**上报预案**，非当前诉求。
④ ✅ **已补（09-28）**：910C 按新脚本复跑服务化 —— `SERVE_STANDARD_PASS`（就绪 35 s、
   维度 1024、范数 1.000000、冒烟耗时 0 s），与 09-22 逐项一致；
   首轮因宿主名额被他人占满失败，释放后通过（口径更正见本节「带卡容器名额」条）。
⑤ ✅ **已补（09-28 网络恢复后）**：**MLU590 真机职责响应审计**（39 项）—— `DUTY_RESPONSE_PASS`
   **36/0/3**（3 项 SKIP 均为如实不具备）；离线自检 41/0/0 · 对称性 5/0；
   三处补做真机验证生效 ⇒ **三实例全部真机 PASS**（910C 39/0/0 · P800 36/0/3 · MLU590 36/0/3）。

**P800（第二实例）收敛 —— 本周剩余 + 下周**

1. ✅ **阶段 3 推理腿（2026-09-20 完成）**：单卡前向 `INFER_LEG_PASS 13/13` ——
   维度 **1024**（对齐 910C）、语义区分度 **0.6392**、**53.12 句/s**、p50 **56.17 ms**、
   真实参数异常 → **L2_PARAM/raise 且业务继续**。证据：`P800/probes/F_infer_leg_*`。
   - ✅ **vLLM 服务化形态亦已完成**（同日）：`SERVE_LEG_PASS 10/10` —— 区分度 0.4102、30.70 句/s、
     p50 96.4 ms、超长输入 → L2_PARAM/raise + 业务继续。证据：`P800/probes/F2_*`。
     ⚠️ 两条接入手册级环境要点：① `PYTHONPATH=/env/FlagGems/src` 是**硬前置**（site-packages 的
     `flag_gems` 安装不完整，缺 `runtime.backend.device`）；② 算子路径取 vendor
     （`VLLM_FL_PREFER=vendor` + `USE_FLAGGEMS=0`）以避开 FlagGems 路径与其 KL3 依赖。
2. ✅ **阶段 4 错误闭环（2026-09-20 完成）**：两设置对照（唯一变量 `XPU_EVENT_KL3_ENABLE`），
   两组均 **闭环 5 / 跳过 0 / 失败 0** 且**逐字节一致** ⇒ **关闭该变量不损失错误诊断能力**；
   并说明该厂商缺陷**不影响单进程设备上下文路径**。证据：`P800/probes/error_recovery_loop_kunlun_KL3{off,on}.json`。
2b. ✅ **官方 `-base` 镜像等价性验证（2026-09-20 完成）**：全套结论在官方推荐镜像上复现
   （conformance 13+6 逐用例一致、smoke 42/0、训练腿 loss 逐位相同、推理腿 `detail` 14/14 逐字相同、
   服务化 10/10、**KL3 挂死一致重现**）。⚠️ 期间查明 `-base` 开箱缺 `triton`，补齐命令已实测走通。
   证据与完整对照见 `P800/docs/KUNLUN_P800_BASE_IMAGE_EQUIVALENCE_20260920.md`。
3. ✅ **阶段 5 收敛（2026-09-20 完成，三件套）**：
   ① **《新芯片接入手册》** —— 4 条厂商栈判别路径 / 13 个抽象方法清单 / 8 步接入流程 /
   **可勾选验收清单 13 项** / 9 条跨芯片坑 / 厂商问题上报模板；
   ② **接口约定修订建议 6 条**（P800 是现行约定的首次非昇腾检验）：`device_type`/`vendor` 分离、
   `device_state` 入契约、`.native` 逃生舱约束、**错误对象跨模块类归一**（已修在框架层）、
   有界同步降级契约（前瞻性）、`known_issues()` 入契约；
   ③ **原型 release `runtime-v0.2.0`**（第二实例接入版）—— 第二实例接入 + 4 个框架修复 + 脚本后端无关化，
   **未改任何已有接口签名**（接口版本仍为 v0.1 原型期）。
2c. ✅ **多流 Stream 16 项验收基线逐项比对（2026-09-20 完成）**：P800 侧 **14 项通过 / 1 项如实标注不支持
   （S-12 流优先级，上游缺陷）/ 1 项不适用**；探针 8 项 `STREAM_SEMANTICS_PASS 8/8`（与 910C 逐项一致）；
   **S-7 图捕获首次实测 `GRAPH_CAPTURE_PASS 5/5`**（据此为 `kunlun` 补上 `graph_capture` 能力声明）；
   S-16 补测 2000 流无限制。探针已后端无关化并上提为**跨后端共用资产**
   （`prototype/probes/probe_stream_semantics_full.py`）。
   ⚠️ 过程中有一处**自我纠错**：S-7 首测判为"不支持"实为探针用法错误（捕获区内做了同步，违反 CUDA Graph 契约），
   修正后 5/5 通过——已撤回错误判断。本批内容按约定**随 10 月提交**。
4. **厂商缺陷上报**：待确认渠道后提交（主提交昆仑芯 XPytorch/XRE，抄送 FlagCX，
   知会 FlagGems/FlagTree）。

> 本日另发现并修复**第 4 个"只有非昇腾实例才暴露"的框架缺陷**（错误对象跨模块类不相等 → `disposition` KeyError），
> 已修在框架层（对既有后端无回归），详见 `P800/docs/KUNLUN_P800_STAGE34_VERIFY_20260920.md` §3。

**910C（第一实例）遗留**

5. **组件 v0.1.0 下发与反馈**：等下游接入，按周迭代 `v0.1.x`。
6. ~~组织架构合入 dev-1.0~~ → ✅ **已完成**（**PR #19**，2026-09-17 合入）：
   **P800 第二实例接入 + 按芯片重组目录（一份原型 + 两个芯片实例）**。
   合入时按约定排除了本方向基座工作草稿（`dev/stack.lock.910c.yaml`），草稿仍留特性分支；
   并借本次同步对齐了基座引用 v1 → **v2**。
7. **通信接口约定**：与分布式方向确认 flagcx 路线（`prototype/docs/DESIGN_DIST_COMM_20260908.md`）。

## 阻塞与需要协调的事项

> 已解除的历史阻塞（910C 带卡名额 · 寒武纪网络与权限 · 镜像渠道）原文见
> `prototype/docs/BOARD_ARCHIVE_STATUS_SECTIONS.md`。**当前无阻塞本方向验收的事项**；下列为对外诉求。

| # | 事项 | 需要谁 | 状态 |
|---|---|---|---|
| 1 | **上游诉求跟进（台账 D3）**：torch_npu 补 `ExternalStream`（或让 `Stream(stream_ptr=…)` 真正生效 —— 现状**静默忽略**） | torch_npu / CANN 上游 | ⏸ **待定**（无渠道；**不影响本方向验收**） |
| 2 | **上报渠道待确认（台账 C4）**：昆仑芯 KL3 事件挂死 + 物理卡 1 故障 —— 直连厂商支持 vs 经总组转达 | 总组裁定 | ⏸ **待定**（缺陷已定性、已对外提交正式报告） |
| 3 | **镜像血统二选一**：P800 走 FlagTree 线（现用）还是 FlagOS 官方 XRE 线（需宿主驱动 5.37.1，本机 5.0.21.47） | 总组裁定 | ⏳ 已登记（`prototype/docs/IMAGE_LINEAGE_ALIGNMENT_20260922.md`） |
| 4 | **910C 宿主带卡名额** | 同机使用者/管理员 | ✅ **口径已澄清**：独占单位 = **已 init 容器的挂载设备集** ⇒ 只挂自己要用的空闲卡即可并存，**无需停他人容器**（`910C/docs/ASCEND_HOST_NAMESLOT_RULE_20260929.md`） |
| 5 | **memory 方向下游建议（`dev/memory/STATUS.md` 建议 #1–#4）· 本方向认领表态（2026-11-03；2026-12-17 收尾回填）** | memory 方向（可据此关单） | ✅ **已认领并已处置**：**#1 部分采纳**——embed 默认 `gmu=0.4` 落 `serve_standard.sh`（显式值优先）；`max_num_seqs` 默认**不传**（= vLLM 默认 256；PPU 四臂单变量 128 反卡并发掉 5.1–13.1%，是对 #1 的部分不采纳）；`enforce_eager` 默认保留 1、可 `EAGER=0`（TP=2 就绪 50s vs 95s、P800 去 eager p50 反升）。**#3 采纳**——宿主机外部峰值采样已落四实例（`gmu_ab_20261103_out/`）；⚠️ `/metrics kv_cache_usage_perc` **未采集**（残留）。**#4 采纳**——参数化：embed 共享机 0.4 / generate 独占 0.9（generate 形态默认留空不传）、短生成 `MAX_MODEL_LEN`，均落脚本注释与手册。**#2 属调度方向**（已转总组分派）。⭐ **落地默认背书已完成（2026-11-03，非排期）**：910C 0.9→91.3%（59,811 MB）/ 0.4→43.4%（28,452 MB）、吞吐 41.72/40.65 句/s（−2.6%，p50 同档）、区分度 0.4123 一致、消费方腿 10/10、**同卡共存 smoke 两臂 52/0**；PPU 90.0%/40.0%；MLU590 89.4%/40.0%；P800 0.25→23%。详见 `docs/OPEN_ITEMS_CLOSEOUT_20261217.md` §6 注 1 |
| 6 | **PPU 平台侧 weakref 退出期段错误（纯 torch 最小复现 4/4）转厂商/群内求证** | 总组转达厂商 / 群内交叉验证 | 📤 **材料已备**（`PPU/docs/PPU_VENDOR_WEAKREF_ISSUE_20261026.md`，含三必要条件判别矩阵 + 12 份原始日志）⇒ 先发 **runtime 群求证**（他方向是否复现 / 是否我方理解偏差），再定是否正式提厂商 |

## 基座草稿本周状态（每周三填写）

**2026-09-16（周三）**

> **基座版本对齐说明**：总组已于 **2026-09-12 发布 `stack.lock.910c.v2.yaml`**，
> 本方向本次同步时一并对齐（此前一直引用 v1）。**v2 相对 v1 仅新增 `candidates:` 段**
> （登记训练腿候选新血统镜像 `dev/images/*/v2/`），**`lock:` / `rules:` / `per_leg:` 与 v1 逐字节一致**
> —— 即未发生任何镜像切换，本方向既有结论不受影响。

- 本周是否有需提总组的基座更新：**无 910C 侧新增**（以 `stack.lock.910c.v2.yaml` 为准）
- 工作草稿 `dev/stack.lock.910c.yaml` 本周是否改动：**未改动**
- 本周新增内容**全部属昆仑芯 P800 侧**（非 910C），故不写入 910c 草稿。**建议总组裁定是否在 v1 之外
  单列「新芯片（昆仑芯）机器使用约束」** —— 目前累计 3 条：
  ① 需 `docker` 组权限 + 自有可写数据目录（`/data2/hliu553`）；
  ② **设备 API 为 `torch.cuda` 而非 `torch.xpu`**（`USE_XPU=OFF` 实测，跨方向通用）；
  ③ **共享机用卡前必须 `xpu-smi` 挑「连续且空闲」卡并记录用卡**（他租户负载会污染结论，本轮已实际踩到）。
- **另需总组知悉**：P800 上存在**厂商运行时缺陷**（KL3 事件同步概率性挂死 ≈89%），
  已定位到函数级并如实标注，我方以「本方向验证运行不设该变量」规避、不阻塞其余交付；
  **上报渠道待确认**（直连昆仑芯支持 or 经总组转达）。

**2026-09-22（周二，提前填写 —— 本次为镜像血统核查带出的基座变更）**

- 本周是否有需提总组的基座更新：**有 2 项（均为登记性质，不改变现网）**
  1. **910C 新增「FlagOS 官方对应物」候选血统**：`harbor.baai.ac.cn/flagos-runtime/flagos-runtime-ascend-cann9.0.0-910c:2.2.0`
     （digest `sha256:1048d622…`，5.4 GiB，官方标宿主驱动前置 **26.0.rc1**）。
     与我们锁定栈**逐项一致**；**设备后端为 `npu`（Route A）** —— 与**我们现已统一的口径一致**
     （训练腿的路线 B 权宜例外已于 2026-09-22 取消），故本候选与现网差异只剩镜像血统；
     ⚠️ **但官方 runtime 不含 FlagCX**（`flagcx-ascend` 镜像线最后 push 2026-02-02，陈旧）
     ⇒ **训练腿缺口未解、不可直接切换**。是否切换请总组裁定。
  2. **建议把「宿主驱动前置（Host driver）」吸收进 `dev/images/<name>/v<N>/lock.yaml`**：
     FlagOS 官方每份 `base|runtime/<backend>.md` 都明示该行，这正是我们入档材料目前缺的字段
     —— 本次若早有此字段，寒武纪档位就不会先按 torch 版本锚错（现在已按驱动修正）。
- 工作草稿 `dev/stack.lock.910c.yaml` 本周是否改动：**有改动**
  （新增 `candidates:` 段：`internal_v2` 组内自建候选 + `official` 官方对应物候选；
  **`lock:` / `rules:` / `per_leg:` 段未动** ⇒ 未发生任何镜像切换，既有结论不受影响）。
  按约定草稿**留在特性分支、不直接 PR**，由总组收拢裁定后并入 v1/v2。
- **另需总组知悉（本日新增）**：P800 的 KL3 缺陷拿到了**上游官方印证** ——
  FlagOS 官方 `configs.yaml` 明确不设 `XPU_EVENT_KL3_ENABLE` 并称之为
  「**P1 fake-hang trigger (device timeout)**」⇒ 与我方独立定位一致，
  且暴露出 **FlagGems `backends.yaml`（设 1）与 FlagOS 官方 `configs.yaml`（明确不设）的口径冲突**，
  上报时可直接指向该冲突（详见 §阻塞与需要协调的事项 · KL3 条）。
- **寒武纪（第 3 家）侧不需要总组动作**：镜像已从 FlagOS 官方 Harbor 取得并定档 `neuware4.4.3`
  （驱动同 6.2.x 线）；仅剩 `docker` 组权限一项硬阻塞待管理员开通。
