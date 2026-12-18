# 平头哥 PPU · 第四实例看板（**接入完成 · 13 段全量重跑零回归（10-26）· 职责审计 73/0/5（10-26 C13 二次修正）· 契约不变式载体 `rc=139` **已收口（10-26 第五载体）**；残留：平台侧弱引用缺陷**转厂商**（材料已备）**）

> 分支：`kistich/device-context` ｜ 更新：**2026-12-18** ｜ 负责人：Kistich（hliu553）
> 🆕 **s09 embedding 复验（2026-12-18 · PTG_1 原机 · 只读/临时容器，镜像未改未入档）**：回应总组 12-17 问询 —— ① **路线②镜像 `…vllm024_gems_540:1012` 实测**：`vllm-plugin-fl 0.3.0rc2.post3`，其 `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py` 与本派生镜像 **md5 逐字节相同 `0f2b9650…`**（59766 B · `Oct 12 16:37`），**同为未修**（L1031 `isinstance(output, (ModelRunnerOutput, NoneType)):`）⇒ 原「引用显存方向记录」升为实测；② **一行补丁 A/B**（同镜像、同机同日、同脚本，容器内 `sed` 只改 L1031 加 `AsyncModelRunnerOutput`，不改镜像）：**A（未修）`SERVE_STANDARD_FAIL (ready=1 smoke=0)` / `overall: FAIL`**（复现 12-16；`rc=0` 仍靠加固后 `sel_fail()` 判出 FAIL）→ **B（补丁）`SERVE_STANDARD_PASS (ready=1 smoke=1)` + `SERVE_LEG_PASS 10/10` / `overall: PASS`**（`维度=1024 范数=1.000000`、区分度 `0.3763`、同卡跨流 `=3.0`、超长 400→`L2_PARAM/raise`、吞吐 3.54 句/s·p50 146.1 ms **不作性能结论**）；③ 局限：只跑 s09（其余 12 段用 12-16 结论）、只验派生镜像、单卡 `DEV=0`/`EAGER=1`、路线②未跑 s09。报告 `docs/PPU_S09_PLUGIN_FIX_AB_20261218.md`（§0–§7），证据 `probes/retest_20261218_out/MANIFEST.md`。
> 🆕 **派生快照 `thead-base-vllm024-test:20261208` 复核（2026-12-16 · PTG_1 原机 · 只读，未入 `dev/images/`、未改 `stack.lock`）**：13 段 **12 PASS / s09 FAIL**。与 v2 同口径的 12 段逐字一致（s01 118/0/1 · s02 7/0 · s03 46/0 · s04 13/13 · s05 6/6 · s06 4/4 · s07 `TRAIN_LEG_PASS 6/6` loss `15.4498→11.1530` · s08 `13/13` 区分度 `0.6389` vs v2 `0.6391` · s10 5/0/0 + 多流 8/8 · s11 4/4 · s12 3/3 · s13 `73/0/5`）；容器内实测 **`flag_gems 5.4.0+g0d95c2092`** / `vllm 0.24.0+flagos` / `transformers 5.27.0` / `vllm-plugin-FL 0.3.0rc2.post3`（torch 2.10.0 / triton 3.6.0 / flagtree `0.7.0+ppu.gite223f42c` 与 v2 同）。❌ **s09 embedding 服务化真失败** `SERVE_STANDARD_FAIL (ready=1 smoke=0)`：`POST /v1/embeddings` → HTTP 500，栈 `AssertionError` at `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1034`（plugin 只认 `ModelRunnerOutput|None`；vLLM 0.24 pooling 返回 `AsyncGPUPoolingModelRunnerOutput`）⇒ **第三方 plugin 缺陷，非本层**；`VLLM_PLUGINS=""` 禁用插件回落内置平台缺 `vllm._C_stable_libtorch`，不可作绕法；生成路径不受影响。PTG_1 特异环境（本机回连 `192.168.5.117` 超时 ⇒ c10d/bootstrap 全挂；transformers 5.27 `model.train()` 触发 HF Hub kernels 401）经 `NCCL_SOCKET_IFNAME=lo` / `VLLM_HOST_IP=127.0.0.1` / `USE_HUB_KERNELS=0` 绕过。⚠️ 同轮自纠 `probes/run_acceptance_ppu.sh`：s09 verdict grep 补 `SERVE_STANDARD_FAIL`、`overall` 判失败补 `$3 ~ /FAIL/`（旧写法把真 FAIL 印成 `overall: PASS`）。报告 `docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md` **§0–§6**，证据 `probes/derived_img20261208_review_20261216_out/`。
> 🆕 **v2 镜像分版表态（2026-11-03）**：总组 ADR-0011 于 10-29 裁定 `thead-ppu-runtime v2` 生效；本轮在 v2 上做全量 13 段复跑 ⇒ **`overall: PASS`（逐段 rc=0）**，训练 loss **11.1530** / 推理区分度 **0.6391** / 服务化区分度 **0.4118** 与 v1（10-26）归档**逐字相同** ⇒ **零回归**；`DC_MODEL` 两腿口径 `LEGPARITY_PASS` 9/0（四实例复验 4/4）。⚠️ 平台侧 weakref 退出期 UAF 在 v2 **仍命中**（我方 runtime 已自保，止血补丁在 `probes/weakref_check_20261103_out/`）。报告 `docs/PPU_V2_ACCEPTANCE_20261103.md`，证据 `probes/v2_acceptance_20261103_out/MANIFEST.md`。
> **本目录 = 第四实例（平头哥 PPU）的芯片专属资产**；当前阶段 **后端接入 + 模型资产 + 训练/推理两条腿判据（50 步）已达三家同口径**；✅ **服务化 10/10 · 错误闭环 5/0/0 · 多流 16 项 · 调度效果（如实 `effect_observed=False`）· 证据索引均已补**（10-14 完成，10-26/10-27 复跑零回归），**职责响应审计 78 项 73/0/5**（10-26 C13 修正后；原 72/0/6 含一处**假 SKIP**）（审计路径 **18/18** 全绿；⚠️ 原「根因＝持有器强度」**已被复核否定**，但**改动本身有效** —— 探针序列弱引用 **5/5 FAIL** → 强持有 **5/5 OK**，交替对照）
> （⚠️ 两条腿均在判据通过后于**退出阶段段错误**，见 §4）。
> 芯片无关的规范与原型在 `../prototype/`；前三实例在 `../910C/`、`../P800/`、`../MLU590/`。
> 接入方法见 **《新芯片接入手册》** `../prototype/docs/NEW_CHIP_ONBOARDING_MANUAL_20260920.md`。

---

## 0a. 兼容性对照表 · 归档复核（2026-11-05，**未上机**）

> **本轮零新真机读数**：15:44–15:46 CST 三个 SSH 入口全部不可达（`:22` / `:2222` `Connection refused`、旧 `:36444` 超时、路由走 `en0` 未进 VPN）⇒ 兼容表六格**状态判定一格未改**。
> 更正两处表述：① 宿主内核 `5.10.134-17.2.al8.x86_64` 与容器 OS `Ubuntu 24.04.2 LTS` 有 `probes/std_steps_20261010_out/preflight_env_ppu_20261010.log` **L7–L13** 原文（原记「未采集」不准），宿主发行版 `Alibaba Cloud Linux 3` 仍缺宿主侧 `/etc/os-release` 原文 ⇒ 操作系统格仍 🟡 但 P0 收窄；② 「具体算子库名未采集」→ 登记路径 `/usr/local/PPU_SDK` / `/opt/accl-p` 已给出，运行时 dispatch 归属待上机。
> ⚠️ **视角纪律**：该 preflight 跑在**容器内**（`docker 不可用` / `sudo 不可用` / `python3=/usr/local/bin/python3` / 根 fs=`overlay`），`uname` 是宿主内核、`os-release` 是容器内发行版 ⇒ ⛔ 不得把 Ubuntu 写成宿主 OS。
> ⚠️ **旧值作废**：`docs/PPU_BACKEND_ONBOARDING_20261010.md` **L35** 的 `flagtree 0.6.1+ppu3.6 · triton 3.6.0` 是「从镜像名 `-3.6-base` 推断」的误读（本看板 §3 已于 10-14 更正）；v2 版本事实以 `dev/images/thead-ppu-runtime/v2/image.baseline.yaml` **L29** `0.7.0+ppu.gite223f42c` 为准。
> 报告：`docs/PPU_COMPAT_RECHECK_20261105.md` **§1–§4**；一键只读采集：`probes/collect_ppu_compat_20261105.sh`（`bash -n` 通过，按 RUNID 分目录、只追加、默认不占卡）。

---

## 0. 状态

> 🟢 **当前状态（最后更新 2026-10-27）**：**已上机、后端已落地、核心自检全绿、两条腿（50 步）与三家同口径**；
> **10-14 补齐原「未做」五项**（服务化 · 错误闭环 · 多流 16 项基线 · 调度效果实证 · 证据索引）⇒ **手册验收清单与三家同口径项已全部完成**；
> **10-26 再收两项遗留**：① **第五个退出期段错误载体**（契约不变式 `i3`）⇒ 该段 `rc=139 → rc=0`，
> 13 段全量 **13/13 段 `rc=0`**（`docs/PPU_EXIT_SEGV_CARRIER5_20261026.md`）；② **C13 事件计时的两处假通过**
> （统一 API 缺「可计时事件」入口 + 参数方向反）⇒ 审计 **`72/0/6 → 73/0/5`**。
> 剩余：**平台侧弱引用书签缺陷转厂商**（材料 `docs/PPU_VENDOR_WEAKREF_ISSUE_20261026.md` 已备、**尚未发出**）；
> **共享层改动他实例复跑** —— **P800 已 10-26 复跑零回归**，910C / MLU590 待机器恢复（10-26 12:0x 实测 SSH 不可达）。
> **10-27 上午复核**（`s02/s03/s06/s10/s13` 五段）**全部 `rc=0`、读数与 10-26 一致** ⇒ 证据 `probes/rerun_20261027_out/`。
> 全文见下方逐项表与 `docs/`。
> ⚠️ **同口径自审（同日）**：补齐 6 个芯片无关标准步骤，当场抓出 **职责审计 1 条 FAIL（`L1` 越权销毁）**（✅ **根因已定位并修复**：跨类型地址复用 ⇒ 加「类型复核」（机制无关）；详见复核报告），
> 并更正了首轮**训练腿只跑 20 步**的口径问题（手册规定 50 步）⇒ **`docs/PPU_ONBOARDING_PARITY_AUDIT_20261010.md`**。
>
> | 判定项 | 结果 |
> |---|---|
> | 离线契约自检（无设备） | **118 通过 / 0 失败 / 1 跳过**（10-26 复跑实测；跳过 = stub 能力边界；较 10-10 的 112 多 6 项 = 共享层新增检查，非通过率变化） |
> | 跨后端对称性自检（4 家） | **7 通过 / 0 失败** |
> | 真机 smoke | **46 通过 / 0 失败** |
> | **conformance 13 例** | **13/13 · `CONFORMANCE_PASS`** |
> | **conformance 推理 6 例** | **6/6 · `CONFORMANCE_PASS`** |
> | **步 0 模型完整性** | **PASS**（6 个关键文件 sha256 与 P800 逐字一致；CPU/PPU 前向均无 NaN） |
> | **训练腿（2 卡 · 50 步）** | **`TRAIN_LEG_PASS 6/6`** · loss 15.4498→**11.1530** · **5167 tok/s**（两卡合计） |
> | **推理腿（单卡）** | **`INFER_LEG_PASS 13/13`** · dim 1024 · 135.77 句/s · 区分度 0.6391 |
> | ⚠️ 进程退出码 | 两条腿均**在判据通过后 SIGSEGV**（训练腿 `-11`×2 rank；推理腿 `rc=139`）⇒ 见 §4 |
> | **多流语义基线 / 图捕获 / 流配额 / B-C 契约** | **8/8 · 4/4 · 3/3 · 7/7 全 PASS**（`*_PASS`）—— 与三家同名标准探针 |
> | ⭐ **10-14 抓出并修复（跨后端）** | **平台侧 `weakref` 悬垂 ⇒ 本层把新建流误判「已释放」**（T6 首跑 6 场景全线 `RuntimeError`）；**修法（机制无关）**：新建登记即清除同 id 旧「已释放」记录 + 类型复核；**修前/修后交替对照 + 非空转判据（台账第 38 条）**；⚠️ 该改动落**共享层** ⇒ 需三家复跑确认 ⇒ `docs/PPU_T3_T6_AND_WEAKREF_20261014.md` §4 |
> | ⚠️ **职责响应审计 78 项** | **72 / 0 / 6 ⇒ `DUTY_RESPONSE_PASS`**（审计路径 **18/18** 全绿）；⚠️ **探针路径**（忠实序列）**弱引用 5/5 FAIL · 强持有 5/5 OK**（交替对照）⇒ ✅ **根因＝跨类型地址复用**（登记的 `ExternalStream` 回收后，默认流 `Stream` 落在同一地址）；**已修复**：加「**类型复核**」（机制无关）⇒ 弱引用实现下亦 **3/3 `[OK]`**；强持有保留作纵深防御 ⇒ **`docs/PPU_L1_ROOTCAUSE_RECHECK_20261010.md`**。⭐ **10-14 追加**：该报告记为「机制未解释」的那一环（**悬垂弱引用**）**已被复现**（2×2 判据实验：不 gc 时 weakref 跟随新对象 8/8）⇒ **同一机制**在「已释放」表上造成新缺陷并已修复 ⇒ `docs/PPU_T3_T6_AND_WEAKREF_20261014.md` §4 |
> | ✅ **10-14 补齐（原「未做」五项全部完成）** | **推理腿服务化** `SERVE_STANDARD_PASS` + `SERVE_LEG_PASS 10/10` · **错误闭环** `ERROR_RECOVERY_LOOP_PASS 5/0/0` · **多流 16 项基线**（`docs/THEAD_PPU_STREAM_BASELINE_16_20261014.md`）· **调度效果实证**（`PASS` 但 `effect_observed=False`，如实）· **证据索引**（`docs/EVIDENCE_INDEX_PPU.md`） |
> | ✅ **本轮补做** | **契约不变式 I1–I4（真机 `CONTRACT_INVARIANTS_PASS 4/4`）** · **A2 压测如实跳过留档**；非空转验证随 `L1` 修复一并具备（台账第 37 条） |
> | ⭐ **10-26 全量调通重跑（13 段 · 单入口）** | **13 段全部 rc=0（收口后 run-id `20261026_final`，overall PASS）**：离线 **118/0/1** · 对称性 **7/0** · smoke **46/0** · conformance **13/13 + 6/6** · 契约不变式 **4/4 且 rc=0**（第五载体 10-26 收口，见 `docs/PPU_EXIT_SEGV_CARRIER5_20261026.md`）· 训练腿 **6/6**（loss 逐字同 15.4498→11.1530 · 5090 tok/s）· 推理腿 **13/13**（区分度逐字同 0.6391）· 服务化 **10/10**（区分度同 0.4118）· 错误闭环 **5/0/0** · 多流 **8/8** · 图捕获 **4/4** · 配额 **3/3** · 调度效果 `PASS`+`effect_observed=False` · 职责审计 **73/0/5**（C13 二次修正后）⇒ `docs/PPU_RERUN_20261026.md` §3.4 · 单入口 `probes/run_acceptance_ppu.sh` |
>
> ⭐ **接入形态 = 路径 B（复用 `torch.cuda`）—— 由间接证据升级为实测事实**
> （`cuda.is_available()=True` · `device_count=16` · `name=PPU-ZW810E` · 张量运算成功；
> 且 **`torch.xpu.device_count()==0`** ⇒ 不是 XPU 路线）。
>
> ⭐ **集合通信后端名 = `nccl`**（**2 卡真实 all_reduce 已通过**）；⚠️ **底层库才叫 PCCL** —— **库名 ≠ 后端名**。
>
> ⭐ **验收模型 = `Qwen/Qwen3-Embedding-0.6B`**（与前三实例同一 revision `97b0c614…`），
> 落盘 `/bmcp_lvm_fs/hliu553/models/Qwen3-Embedding-0.6B`（容器内 `/workspace/models/…`）。
>
> 全文：**`docs/PPU_BACKEND_ONBOARDING_20261010.md`**（接入报告 · 能力逐项实测表 · 未完成项）
> ｜ **`docs/PPU_MODEL_AND_TWO_LEGS_20261010.md`**（模型来源与校验 · 两条腿结果 · 段错误排查矩阵 · 容器级阻塞项）

---

## 1. 环境速查（**全部为实测读数**）

| 项 | 读数 |
|---|---|
| 机器 | `ai-server` · Alibaba Cloud Linux 3 · 192 线程 / 2015 GB |
| 加速卡 | **16 × `PPU-ZW810E`（真武 810E）· 96 GB/卡 · 400 W** |
| 设备节点 | `/dev/alixpu_ppu0..15`（**与官方 CI 配置逐字吻合**）+ `/dev/alixpu` + `/dev/alixpu_ctl` |
| 驱动 / SDK | KMD **`1.5.1-1d747a`** · PPU-SMI **1.17**（容器内 1.28）· **SDK `2.1.0-a5f865`** · HGGC **13.0** · PCCL **2.1.0** |
| 工具 | `ppu-smi` · `ppudbg` |
| 选卡变量 | **`CUDA_VISIBLE_DEVICES`**（实测 `=0`/`=1` 各 1 卡；⚠️ `=''` ⇒ **0 卡**） |
| 接入方式 | gmisp VPN（须先连）→ 内网 `192.168.5.112`；别名 `PPU-2`(hliu553) / `PPU-2-admin`(xliu969) |
| 工作区 | **`/bmcp_lvm_fs/hliu553`**（11 T 盘，与同事同盘分目录）；⚠️ `/data` 已 98% 满 |
| 出网能力 | `hf-mirror.com` ✅ / `huggingface.co` ❌（20 s 超时）/ `modelscope.cn` ✅ / 清华 PyPI ✅ |

---

## 2. 六个「实测才敢说」的结论

1. ⭐ **`NCCL_SOCKET_IFNAME` 被基座镜像写死为 `eth0`，而本机没有 `eth0`（真网卡 `bond0`）** ⇒
   不覆盖时 `init_process_group('nccl')` **能建组**、**第一次真实集合通信就失败**
   （`Bootstrap : no socket interface found`）。**同机他人容器也是 `eth0`**。
   ⇒ 我们启动容器时显式 `-e NCCL_SOCKET_IFNAME=bond0`（写进 `hliu553-dc-dev.run.sh`）。
2. ⭐ **`--network host` 下容器主机名 `ai-server` 不解析** ⇒ `torchrun --standalone` 的 rendezvous
   端点连不上，**静默挂 5 分钟**（300 s 超时）后才失败、且**无任何子进程输出**（很像"脚本卡住"）。
   ⇒ 启动脚本加 `--add-host=ai-server:127.0.0.1`（`getent hosts ai-server` 由空变为回环）。
   同一容器里 `mp.spawn` + `init_method=tcp://127.0.0.1:<port>` **不受影响**。
3. **集合通信后端名 = `nccl`**（不是 `pccl`）。`pccl`/`hccl`/`ucc` 均 `Unknown backend type`，
   `xccl` 未编译进本 torch；而底层库确实叫 **PCCL** ⇒ **引用必须区分「库名」与「后端名」**。
4. **上下文生命周期：本栈允许本层自建多个上下文并切换，且不影响 torch**（与 P800 相反）
   ⇒ 如实**声明** `context_lifecycle`（建 A/B → 切换 → 只销毁自己的 → torch 全程可用）。
5. **流优先级 4 档且可设可回读**（区间 `(0,-3)`）⇒ 是继第 3 家之后**第二个「多档」实例**；
   判据是 **C API 独立回读 == 请求**（不看构造参数回显）。
6. ⚠️ **两条腿在判据通过后、解释器退出阶段段错误** —— ✅ **10-14 已定位并收口（本层侧）**：
   崩溃点在 `Py_Exit → Py_FinalizeEx → … → _PyWeakref_ClearRef`（`si_code=1`、`si_addr=0xab`）；
   根因 = **平台侧弱引用书签失效**（**不含本层**的纯 torch 最小复现同样崩）；本层是**暴露面**。
   修后三个载体真机 `rc=0`、判据读数逐字不变 ⇒ `docs/PPU_T11_EXIT_SEGV_ROOTCAUSE_20261014.md`。

---

## 3. 档位与环境组合（**已定档**）

| 项 | 值 |
|---|---|
| 宿主驱动（**选档第一判据**） | **KMD `1.5.1-1d747a`** |
| PPU SDK / HGGC / PCCL | **`2.1.0` / `13.0` / `2.1.0`** |
| 定档容器基座 | **`flagtree-ppu-py312-torch2.10.0-sdk2.1.0-cu130-ubuntu24.04:202607-3.6-base`** |
| 选定依据 | **对齐本机事实标准**：该镜像是同机**「工作负载」容器**在用的那条（4 个），且带官方入口脚本；不用编译器组的 `-3.6-dev`（含 triton，非我们需要） |
| 容器内栈（⚠️ **2026-10-14 更正**） | py 3.12.3 · torch **2.10.0**（`torch.version.cuda==13.0`）· FlagGems 5.4.0rc2 · vLLM **0.19.0**。⚠️ **原记录「flagtree 0.6.1+ppu3.6 · triton 3.6.0」为误读** —— 实测 `import triton` **报 `ModuleNotFoundError`**、`site-packages` 下**无 `triton`/`flagtree`**（疑为从**镜像名** `…-3.6-base` 推断所致）|
| ⚠️ 栈内 FlagGems（**2026-12-16 更正**） | v2 定档镜像内**无 `flag_gems`**：`find_spec("flag_gems")` → `None`、无 `/env`、`pip list` 仅 `deep_gemm`；`triton 3.6.0` + `flagtree 0.7.0+ppu.gite223f42c` 确在镜像内。⇒ 上一行的「FlagGems 5.4.0rc2」**在 v2 不可复现**，不再作为 v2 版本事实（证据 `PPU/probes/ppu_compat_20261216_out/`；矩阵该格 🟡→⚪ 缺件）|
| **服务化前置（10-14 实测）** | 需**容器内补装** FlagTree 的 `triton`(3.6.0 · 带 `backends/ppu`) + `flagtree`：来源共享目录 **`/bmcp_lvm_fs/A/data/whl/`**（与同镜像的 `flagos-retrieval` 所装**逐字节相同**）；⚠️ 容器内 `pip` **不可用**（index 指向不可达内网）⇒ 只能 `docker cp` 复制 |
| 容器启动 | `/bmcp_lvm_fs/hliu553/hliu553-dc-dev.run.sh`（ppu0+ppu1 · host 网络 · shm 32g · 非 privileged · `NCCL_SOCKET_IFNAME=bond0` · `--add-host=ai-server:127.0.0.1`） |

> ⚠️ **纪律不变**：跨档不比、同档才可比；凡引用结论须连带「取得时的档位与环境条件」。
> ⚠️ 调研期那条「运行时层镜像为 0」**已不再是阻塞** —— 本机**已有 33 个 PPU 镜像**
> （含官方 CI 用过的厂商云基座），经用户裁定「**对齐他人、不自定**」。

---

## 4. 阻塞与需要协调的事项

| # | 事项 | 状态 |
|---|---|---|
| 1 | **机器访问** | ✅ **已解决**（gmisp VPN + 内网；`hliu553` 已建并免密） |
| 2 | 运行时层镜像来源 | ✅ **已定**（对齐同机事实标准基座，见 §3） |
| 3 | **模型资产** | ✅ **已解决**（hf-mirror 下载 + sha256 与 P800 交叉校验，见专项报告 §1/§2） |
| 4 | 服务化镜像 / 依赖 | ✅ **已验证可用**（10-14）：**社区 vLLM 路径直接可用**（`SERVE_STANDARD_PASS` + `SERVE_LEG_PASS 10/10`）；前置 = 补 `triton`/`flagtree`（见 §3 末行），⚠️ 该前置**不在镜像内**、需记入实例手册 |
| 5 | **退出期段错误** | ✅ **本层侧已收口（10-14）**：原生现场 `Py_Exit → Py_FinalizeEx → _PyWeakref_ClearRef`（`si_code=1`、`si_addr=0xab`）⇒ 根因＝**平台侧弱引用书签失效**（纯 torch 最小复现同样 `rc=139`）；本层修法＝①无上下文不登记 ②`_released_streams` 强持有 ③登记表上限 ⇒ 三载体真机 `rc=0`、判据不变；⚠️ **平台侧未修、转厂商**（`docs/PPU_T11_EXIT_SEGV_ROOTCAUSE_20261014.md`） |
| 6 | 跨厂商通信（统一通信库未覆盖该厂商） | ⚪ 未测（本方向后续按需） |

---

## 5. 目录内容

| 路径 | 内容 |
|---|---|
| `docs/PPU_BACKEND_ONBOARDING_20261010.md`（115 行） | ⭐ **接入报告**：路径判定 · 环境/栈读数 · **能力逐项实测表** · 三条实测发现 · **从既有工具挖出的 3 处缺陷** · 未完成项（**10-10 续报已标注状态**） |
| `docs/PPU_ONBOARDING_PARITY_AUDIT_20261010.md` | ⭐ **同口径自审**：四家逐项证据矩阵 · 本轮 3 类问题与处置 · 🔴 `L1` FAIL 的取证与未定论边界 · 仍未同口径的 3 项 |
| `docs/PPU_L1_ROOTCAUSE_RECHECK_20261010.md` | ⭐ **`L1` 根因复核（同日第二轮）**：✅ **根因＝跨类型地址复用**（现场：key == weakref 目标 == native）· **修复＝类型复核（机制无关）+ 强持有**；弱引用下亦 3/3 OK · 方法论教训（对照须交替 / 观测须同路径 / 证据别瘦身） |
| `docs/PPU_MODEL_AND_TWO_LEGS_20261010.md`（198 行） | ⭐ **模型与两条腿**：模型三条取法比较 · 步 0 完整性验证 · 训练/推理腿读数 · ⚠️ **§4 退出期段错误 16 组对照矩阵** · **§5 容器级阻塞项与修法** |
| `docs/PPU_T3_T6_AND_WEAKREF_20261014.md` | ⭐ **T3 服务化 / T4 错误闭环 / T6 调度效果 + 一处跨后端缺陷的定位与修复**：镜像缺 `triton` 的前置与补法 · 服务化判据 · 错误闭环 5/0/0 · ⭐ **平台侧 `weakref` 悬垂 ⇒ 本层误拦**（复现器 / 2×2 判据实验 / 机制无关修法 / 修前修后交替对照 / 非空转判据） |
| `docs/THEAD_PPU_STREAM_BASELINE_16_20261014.md` | ⭐ **多流 16 项基线逐项比对报告（T5）**：16 项全部有读数 · 与三家逐项对照 · S-12 调度效果**分实例差异**的如实说明 · 证据形态差异 · 复现命令 |
| `docs/EVIDENCE_INDEX_PPU.md` | ⭐ **证据索引（T9）**：按 T 号索引 · 判读纪律三条 · 已知 `rc=139` 覆盖表 · 命名现状（含 T10 偏离登记） |
| `docs/THEAD_PPU_FLAGOS_ADAPTATION_RESEARCH_20261009.md`（302 行） | **接入前调研（含复核）**：生态适配全景 · 形态判定与证据链 · 风险 9 条 · §8 复核记录 |
| `probes/probe_ppu_stack_survey.py`（+ `.log`） | 能力探测第一轮：72 项接口形态（**0 项 UNAVAILABLE**） |
| `probes/probe_ppu_capability_decisions*.py`（+ `.log`） | 第二/三轮：优先级真路径 · 上下文多实例 · 设备级重置可行性 · 错误码形态 |
| `probes/probe_ppu_stream_priority_20261010.py`（+ `.log`） | 第四轮：优先级**真实取值域**（flag 0/1 vs 2/4）与越界夹取行为 |
| `probes/onboard_20261010_out/` | 接入轮全部验证日志：离线自检 · 对称性 · 真机 smoke · conformance 13 · 推理 6 |
| `probes/model_and_legs_20261010_out/` | **本轮证据**：步 0 校验 · 模型清单与 sha256 · 两条腿结果 JSON 与日志 · **段错误对照矩阵** `segv/`（16 组）+ 复现用探针脚本 |
| `probes/t3_serve_20261014_out/` | **T3 服务化证据**（形态验证 `form/` + 消费方 `consumer/`；判据在 `probes/t3_serve_20261014_out/form/serve_standard.log` 内） |
| `probes/t456_20261014_out/` | **T4/T5/T6 证据**（错误闭环 · 多流语义 · 调度效果**修前/修后各一份**） |
| `probes/t5_20261014_out/` | **T5 补齐三项**（S-13 两卡流语义 · S-16 配额 · S-7 图捕获） |
| `probes/repro_release_recreate_20261014/` | ⭐ **缺陷复现与修前/修后对照**（复现器 4 个 · 2×2 判据实验 · `before/` `after/` 日志 · 固化脚本） |
| `probes/triton_smoke.py` | **triton 非空转验证**（真编 kernel 并在 PPU 执行；`TRITON_PPU_SMOKE_PASS`） |
| `probes/.gitignore` | 局部放开 `*.log`（根规则有 `*.log` 通用忽略） |

---

## 6. 已完成 / 后续

**已完成**：① 接入前调研 + **逐条复核**；② 环境打通（VPN/账号/工作区/容器，**非 privileged、只挂自己两张卡**）；
③ 形态与后端名**实测钉死**；④ **backend 落地**（13 抽象 + `build()` + 注册表登记 + 离线自检 stub）；
⑤ **离线自检 112/0/1** + **对称性 7/0**；⑥ **真机 smoke 46/0** + **conformance 13/13 + 6/6**；
⑦ **模型资产就位**（hf-mirror + sha256 交叉校验 + 步 0 PASS）；
⑧ **两条腿判据全通过**（训练腿 **50 步** 6/6 · 推理腿 13/13）；⑨ 证据归档；⑪ **同口径自审（同日两轮）**：首轮补齐 6 个芯片无关标准步骤（多流 8/8 · 图捕获 4/4 · 配额 3/3 · B/C 7/7 · 环境普查 · 职责审计），
抓出 **1 条 FAIL**（`L1` 越权销毁 ⇒ 根因＝**跨类型地址复用**；修复＝**类型复核（机制无关）+ 强持有纵深防御**，弱引用实现下亦 **3/3 OK**；
⚠️ 原「根因＝持有器强度」**已被复核否定**、**机制至今未解释** —— 但改动本身经交替对照证实有效）；
**二轮（四家复合核验）**补跑 **契约不变式（真机 4/4）** 与 **A2 如实跳过留档** —— 前者是**看板矩阵漏列、导致首轮对齐时被漏掉**的步骤；
⑩ 修掉两处**跨实例共性缺陷**（`_DIST_BT_DEFAULT` 静默回落 `gloo`；`--network host` 主机名不解析 ⇒ torchrun 挂死）。

**后续（按手册验收清单）**：

| # | 项 | 状态 / 前置 |
|---|---|---|
| 1 | **🔴 职责审计 `L1` FAIL 收口**（`release_stream` 越权销毁） | ✅ **已收口**（根因＝跨类型地址复用；修复＝类型复核 + 强持有纵深防御；非空转判据见台账第 37 条）⇒ 剩余动作：**补 P800 / 910C / MLU590 三台真机复跑**（跨后端基类改动） |
| 2 | **契约不变式 I1–I4（真机）** | ✅ **2026-10-10 已补**：`CONTRACT_INVARIANTS_PASS 4/4`（i1 入口存在性覆盖 **15/17**）⇒ `probes/parity_fill_20261010_out/`。⚠️ 三家早已有此步、**看板矩阵却漏列** ⇒ 见 §后续 说明 |
| 3 | **多卡多进程故障恢复压测（A2）** | ✅ **2026-10-10 已留档**：本后端**未声明 `recovery_real`** ⇒ `A2_BOUNDARY: SKIP_UNSUPPORTED`（**如实跳过、不计失败**） |
| 4 | **推理腿服务化**（`serve_standard.sh`） | ✅ **10-14 完成**（`serve_standard.sh` 已补 `ppu` 分支）：`SERVE_STANDARD_PASS` + 消费方 `SERVE_LEG_PASS 10/10`；**10-26 复跑同**（105.74 句/s · p50 28.0 ms · 区分度 0.4118）⇒ `docs/PPU_RERUN_20261026.md` §1 |
| 5 | **推理腿错误闭环四类注入** | ✅ **10-14 完成**：`ERROR_RECOVERY_LOOP_PASS` **5 闭环 / 0 跳过 / 0 失败**（本栈无数值错误码 ⇒ 注入面为 shape/oom/timeout/他厂码降级）；**10-26 复跑同** |
| 6 | **多流 Stream 16 项基线逐项比对报告** | ✅ **10-14 完成**：`docs/THEAD_PPU_STREAM_BASELINE_16_20261014.md`（S-1…S-16 逐项；其中语义 8 项探针 `STREAM_SEMANTICS_PASS 8/8`、图捕获 4/4、配额 3/3 均有独立产物）；**10-26 复跑同**（8/8 · 4/4 · 3/3） |
| 7 | **D2 流优先级「调度效果」实证** | ✅ **10-14 完成**：`STREAM_PRIORITY_SCHED_EFFECT_PASS`（`applicable=True` · `instrument_valid=True` · **`effect_observed=False` 如实**）；**10-26 复跑同**（分辨力 1.13 µs / 工作量 34.812 ms = 0.003%） |
| 8 | **退出期段错误收口** | ✅ **本层侧已收口（10-14）** —— 原生采集器自装（容器无 gdb，用 `LD_PRELOAD` + `dladdr`）+ 三载体真机 `rc=0`；⚠️ **平台侧缺陷转厂商**（最小复现见报告 §5.3） |
| 9 | **证据索引** `EVIDENCE_INDEX_PPU.md` | ✅ **10-14 完成**：`docs/EVIDENCE_INDEX_PPU.md`（`probes/` 全量清单）；10-26 全量重跑证据另立 `probes/rerun_20261026_out/` |

> ⚠️ 接入铁律不变：**是新实例，不是能力移植** —— 只迁规范 / 方法与框架代码，
> **不迁前三实例的实现与结论**（绑定方式 / 错误码表 / 镜像基座 / 选卡变量等）。
