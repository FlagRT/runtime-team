# 对总组 12-17《问询稿-设备上下文-PPU 向量模型问题与发版前事项》的逐条答复

> 时间：2026-12-18 ｜ 答复方：**device-context**（`FlagRT/runtime-team` 协作仓 `kistich/device-context`，本轮已合入公共 `dev-1.0`）
> 被答复件：总组 12-17 发的《问询稿-设备上下文-PPU向量模型问题与发版前事项-20261217.md》（§一 1 条 · §二 5 件 · §三 3 件）
> 约定：每条先给**结论**，再给**依据**。凡我方没实测过的一律写「未实测 / 未核实」，不替总组下结论。

## 0 总览（一页）

| 问询项 | 我方答复 | 本轮动作 / 证据 |
|---|---|---|
| **§一** s09 embedding 失败是否即昆仑芯 11 月同一缺陷同一行 | **确认同源、同一行语义**（插件 `worker.py` `execute_model()` 的 `isinstance` 漏 `AsyncModelRunnerOutput`）；修复 11-22 已在 `FlagRT/vllm-plugin-FL` `dev-1.0`（合并 `039fb46`，本体 `0c833a4`），未提上游、发版镜像未重打包 | `dev/issues/vllm-plugin-fl-pooling-dispatch/README.md`（在公共 `dev-1.0` 上，非我方分支）；本仓 PPU 报告 §3 补记①（12-18 追加） |
| **§二.1** 13 段测的是派生镜像不假；「两张镜像插件版本相同」是实测还是推断？ | 原报告那句原为**引用+推断**（路线① 我方亲测；路线② 版本号引自显存方向 12-08 记录）⇒ 已更正口径；**12-18 已补实测**：路线② 镜像内 `vllm-plugin-fl 0.3.0rc2.post3`、其 `worker.py` 与派生镜像 **md5 逐字节相同 `0f2b9650…`**（均未修，L1031）⇒ 「同版本同风险」**已由实测坐实** | `PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md` §0/§2；`PPU/probes/retest_20261218_out/route2_and_md5_probe_20261218.txt`；补记② 在 `PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md` §3 |
| **§二.2** 发版镜像带上修复后 s09 能否转绿？要不要配合复跑？ | **能转绿（12-18 真机 A/B 证得）**：同一派生镜像、同机同日、同脚本，容器内只给 `worker.py:1031` 一行 `isinstance` 补丁 ⇒ `SERVE_STANDARD_FAIL (ready=1 smoke=0)` → `SERVE_STANDARD_PASS (ready=1 smoke=1)` + `SERVE_LEG_PASS \| 10/10`（区分度 0.3763、同卡跨流 3.0、超长 400→L2_PARAM/raise），`overall: PASS`。仍**以新底座镜像自身实测为准**（我方不替总组判）；复跑命令见 §2.2 | `PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md` §3；`PPU/probes/retest_20261218_out/` |
| **§二.3** 12-16/17 提交还在个人分支，发版前先合公共开发线 | **已合入 `dev-1.0` 并推送**（合并提交 **`1a1f603`**；合入范围 134 文件 +10314/−48，`dryrun_merge_dev1.0.sh` 干跑 0 冲突） | 见 §2.3 |
| **§二.4** 验收脚本判定漏洞有没有掩盖过真实失败？拿历史结果回放核一遍 | **已回放全部 12 份历史 `summary.tsv`**：旧式（只看 rc）PASS 11/12 → 加固后 PASS **9/12**；被掩盖的真实失败**只有 1 条 = 12-16 的 s09**（当日已发现已修）。**11-03 平头哥 13 段全过是真的**（form 臂原始日志 `SERVE_STANDARD_PASS (ready=1 smoke=1)`）；10-26 的 s09 `(no-verdict)` 是路径 bug 造成的**假 FAIL**；10-26 的 `s06 rc=139` 是真非零退出（平台 weakref 第 5 载体，已修）但判据 4/4 PASS；寒武纪三轮干净 | `docs/ACCEPTANCE_HISTORY_REPLAY_20261218.md` + `docs/acceptance_history_replay_20261218.json` + 回放器 `prototype/scripts/replay_acceptance_history.py`；脚本判定同步加固 |
| **§二.5** s09 是否四家必须？能不能按芯片声明不适用？平头哥上谁真要用向量/池化服务 | **是四家同口径的验收判据之一，不是可声明不适用的项**（接入手册 §6.2 把「服务化」与「推理前向」并列，参考锚点三实例 910C / P800 / MLU590 都跑 embedding 服务）；PPU 上**四个方向有实际使用**（见 §2.5 表），不是纸面判据 | 见 §2.5（证据逐条带路径与行号） |
| **§三.1** 固化 v0.4.0；若要带壁仞/两新字段须给 v0.5.0 确切日期 | **固化 v0.4.0 我方无异议**（v0.4.0 确实不含壁仞、不含 `HANDLE_EXT_KEYS` 两字段）。**v0.5.0 已于 2026-12-22 发布**（Release `runtime-v0.5.0`，id `492160955`，tag `231027a`；12-18 原文「待我方确认后另报」，12-22 补记见 §3.1） | 自建仓 `main` 发版提交 `231027a`；Release `runtime-v0.5.0`；README 口径 47 出口 / 五家 / 安装 URL 换 v0.5.0；`RELEASE_NOTES_v0.5.0.md` |
| **§三.2** 发布页补两个制品 SHA-256 | **已补并已独立复算一致**（两个值逐字与总组给的一致） | GitHub Release `runtime-v0.4.0` 正文 §6.1；`RELEASE_NOTES_v0.4.0.md` §6.1 |
| **§三.3** 源码包文件名写成连字符，应为下划线 | **已更正**为 `flagos_device_context-0.4.0.tar.gz`，并在正文留勘误一行 | 同上（Release 正文 + Notes） |

---

## 1 §一：PPU s09 失败与昆仑芯 11 月缺陷是否同源

| 对比项 | 昆仑芯 11-22 登记 | PPU 12-16 实测 |
|---|---|---|
| 报错位置 | `vllm_fl/worker/worker.py` `execute_model()`，修复前约 **L849** | 同文件 **L1034**（`assert isinstance(output, IntermediateTensors)`），判断在 **L1031** |
| 代码 | `if isinstance(output, (ModelRunnerOutput, NoneType)): return output` | **逐字相同** |
| 触发条件 | `current_platform.is_cuda_alike()` 为真平台上的 pooling/embed 任务（`AsyncGPUPoolingModelRunnerOutput` 继承 `AsyncModelRunnerOutput`，**不是** `ModelRunnerOutput`） | `--runner pooling --convert embed`（Qwen3-Embedding-0.6B） |
| 行号差异原因 | 插件 0.2.0 / vLLM 0.13 | 插件 0.3.0rc2.post3 / vLLM 0.24（文件更长） |

⇒ **是同一缺陷、同一行语义**；版本号不同只解释行号位移。

修复状态（引用公共线登记，逐字）：

- 一行修复 `if isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, NoneType)):`，**已合入 `FlagRT/vllm-plugin-FL` 自己的 `dev-1.0`**：合并提交 `039fb46`，父提交含修复本体 `0c833a4`（2026-11-22）。
- **未提上游**：上游 `flagos-ai/vllm-plugin-FL` 的 `main` 同样命中该判断缺口，我方对上游无写权限（该 issue README 原文）。
- **现行发版镜像未重打包** ⇒ 任何按其构建的镜像（含 PPU 派生快照、路线②镜像）都不会自带修复。
- 昆仑芯侧补丁后实测：同容器内手工 `sed` 改该行、不重建镜像，最小复现 `overall: PASS`、`EMBED_OK, dim= 1024`（`dev/issues/vllm-plugin-fl-pooling-dispatch/assets/evidence/pooling-dispatch-20261122.txt`）。

## 2 §二 五件事

### 2.1 两张镜像的「插件版本相同」：实测还是推断？

**答：12-17 当时路线①实测、路线②引用（属推断，我方已更正口径）；12-18 已在 PTG_1 补实测：两张镜像内插件 `worker.py` 逐字节相同、同为未修版。**

| 镜像 | vllm-plugin-FL | 谁测的 | 依据 |
|---|---|---|---|
| 路线① 派生快照 `thead-base-vllm024-test:20261208`（父 = v2 锚定镜像，80 层） | **0.3.0rc2.post3**（`/opt/vllm-plugin-FL`，import 自 `vllm_fl`） | **我方亲测**（12-16，容器 `ppu1-dc-review` = 该镜像本身） | 本报告 §1 包版本表；同轮 `12-08 image-provenance.txt` 的 `candidate-freeze`：`[opt-vllm-plugin-FL.tar.gz]`、`git+…@f1052770…`、tag `v0.3.0-rc2.post3` |
| 路线② `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`（id `sha256:6cd05dcd…08527`） | 0.3.0rc2.post3 | **显存方向**（12-08 容器内实测，写入其 case 报告）＋ **我方 12-18 实测复核**（`importlib.metadata` 直读 `0.3.0rc2.post3`；`worker.py` md5 `0f2b9650be06f9a75bf0273449516197` 与路线① 逐字节相同） | 引用源：`dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1/REPORT.md` 第 31 行原文「服务容器实测 `vllm-plugin-FL 0.3.0rc2.post3`、Torch `2.11.0+v0.1.0.ppu2.1.0.oe`」；12-18 实测原文 `PPU/probes/retest_20261218_out/route2_and_md5_probe_20261218.txt` §2/§4 |

**12-17 当时**：我方**未**在路线②镜像里跑过包检查，也**未**在该镜像上测 embedding ⇒ 把「同版本 ⇒ 同风险」定性为**引用 + 推断**（原报告 §5 第 3 条已加⚠️、§3 补记②）。

**12-18 复验补齐（已实测）**：`docker run --rm` 只读进路线② 镜像 —— `vllm-plugin-fl 0.3.0rc2.post3`、`vllm 0.24.0+empty`、`torch 2.11.0+v0.1.0.ppu2.1.0.oe`、`transformers 5.19.0`、`flag_gems 5.4.0+g0d95c2092`（Python 3.12.3）；`/opt/vllm-plugin-FL/.git/HEAD` = `ref: refs/heads/0.3.0-rc2`；两镜像 `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py` **md5 同为 `0f2b9650be06f9a75bf0273449516197`**（59766 字节 / mtime `Oct 12 16:37`），**同为未修**（L1031 `isinstance(output, (ModelRunnerOutput, NoneType)):`，L1034 `assert isinstance(output, IntermediateTensors)`）。⇒ 「同版本同风险」**已由实测坐实**（且是逐字节相同，不只是版本号相同）。⚠️ 两镜像**其余包不同**：`torch 2.10.0` vs `2.11.0+…`、`transformers 5.27.0` vs `5.19.0`、`vllm 0.24.0+flagos` vs `0.24.0+empty`。全部原文见 `PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md` §2 与 `PPU/probes/retest_20261218_out/route2_and_md5_probe_20261218.txt`。

**给总组的对照实测**（新底座镜像上了照跑，各 1 分钟）：

```bash
# ① 认插件版本（新底座镜像内）
docker run --rm <新底座镜像> bash -lc 'python3 -c "import importlib.metadata as m; print(m.version(\"vllm-plugin-fl\"))" 2>/dev/null; grep -n "isinstance(output, (ModelRunnerOutput" /opt/vllm-plugin-FL/vllm_fl/worker/worker.py'
# ② 看那一行是否已带 AsyncModelRunnerOutput（带 = 修复已进镜像）
```

判据：② 输出行含 `AsyncModelRunnerOutput` ⇒ 修复在镜像里；否则仍在镜像外。

### 2.2 带修复后 s09 能否转绿？要不要配合复跑？

**答：已在派生镜像上按「只打那一行补丁 + 复跑 s09」实测 —— 转绿；新底座镜像上照样再跑一次即可。**

- 为什么预期转绿：本层 runtime 代码在该镜像上未改（`serve_standard.sh` / runtime 均未动，12-16 报告 §5），其余 12 段已 PASS；阻断点唯在第三方 plugin 的 `WorkerFL.execute_model`。同一补丁在昆仑芯（插件 0.2.0 / vLLM 0.13）实测 `overall: PASS` + `EMBED_OK, dim= 1024`。
- 12-16 时为什么仍要实测：s09 不只是「服务起来了」——判据是 `serve_standard.sh` 的**五项全套**（见下），派生镜像上只走到第 2 项就 500，后 4 项当时**未验证**；**12-18 已补齐**（见下表第三列）。

| s09 子判据（`prototype/scripts/serve_standard.sh`） | 12-16 派生镜像（未打补丁） | 12-18 一行补丁后实测（B 臂 `r1218_patch`） |
|---|---|---|
| 服务就绪 `ready=1` | ✅ `ready=1`（`t=70s` form / `45s` consumer） | ✅ `ready=1`（form `t=40s`；A 臂未修时 `t=80s`） |
| `POST /v1/embeddings` 冒烟 `smoke=1`（`维度=1024 范数=1.000000`） | ❌ HTTP 500 `AssertionError` L1034 | ✅ `维度=1024 范数=1.000000`；`[verdict] SERVE_STANDARD_PASS (ready=1 smoke=1)` |
| 语义区分度 / 吞吐 / p50（锚点：910C 0.4123·108 句/s、P800 0.4102·30.70 句/s） | 未跑到 | ✅ 区分度 **0.3763**（判据 ≥0.10）· 3.54 句/s · p50 146.1 ms · max 2037.8 ms（⚠️ **不作性能结论**，见 `PPU_S09_PLUGIN_FIX_AB_20261218.md` §5） |
| 超长输入 → HTTP 400 → 统一分级 `L2_PARAM/raise` 且业务继续 | 未跑到 | ✅ `HTTP 400`（`maximum context length is 4096 tokens…`）→ `L2_PARAM` / `disposition=raise`；`error_grading_consistency` ✅、`business_continues` ✅ |
| 服务与设备上下文**同卡共存** | 未跑到 | ✅ `stream_on_serving_device`：服务运行同卡上跨流计算 `= 3.0`；`device_context`：后端=ppu 设备数=2 已绑定 device 0 |
| 消费方腿 `SERVE_LEG_PASS n/n` | ❌ `Connection refused`（服务已挂） | ✅ `SERVE_LEG_PASS \| 10/10`（10 项 `detail` 逐字见 `retest_20261218_out/dc_t3_20261014/r1218_patch-t3/consumer/proto_infer_serve_result.json`） |

**复跑方式（我方给命令，谁执行都行；总组要自己跑就按 A，要我方跑就 B）** —— 12-18 我方已按此在 PTG_1 跑过两轮（A 臂未修 / B 臂一行补丁，见 `PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md` §3）

A. 在装好新镜像的机器上（容器名 / 路径按实际改）：

```bash
# 宿主上执行。env 需外传（不写进脚本默认）：
#   VLLM_HOST_IP=127.0.0.1（本机自连被防火墙阻断的机器，如 PTG_1 必需）
#   USE_HUB_KERNELS=0（transformers≥5 离线机；只影响 s07）
#   NCCL_SOCKET_IFNAME=lo（同上，只影响 s07/s09 的 c10d）
env VLLM_HOST_IP=127.0.0.1 RUNID=img<新镜像日期>_full \
  bash dev/device-context/PPU/probes/run_acceptance_ppu.sh --only s09
# 证据：/bmcp_lvm_fs/hliu553/probes_ppu/acceptance_ppu/<RUNID>/{summary.tsv,s09-serve.log}
#       /bmcp_lvm_fs/hliu553/probes_ppu/dc_t3_20261014/<RUNID>-t3/{form,consumer}/serve_standard.log
```

B. **12-16 在 PTG_1 上就是把脚本改成它那套容器/路径再跑的**（容器 `ppu1-dc-review` = 待测镜像本身，`--network host`，挂 `/tmp/ppu-review:/workspace`）：

```bash
sed -i '' -e 's#hliu553-dc-dev#ppu1-dc-review#g' \
         -e 's#/bmcp_lvm_fs/hliu553#/tmp/ppu-review#g' \
         dev/device-context/PPU/probes/run_acceptance_ppu.sh
env VLLM_HOST_IP=127.0.0.1 RUNID=<runid> bash dev/device-context/PPU/probes/run_acceptance_ppu.sh --only s09
```

只跑 s09 的原因：其余 12 段在派生镜像上已 PASS，且与固化 v0.4.0 无依赖；全量 13 段一轮约 20 分钟，若总组希望「新镜像 13 段一份完整 `summary.tsv`」，去掉 `--only s09` 即可。

⚠️ 判读纪律（本轮加固后的脚本已内置）：`run_t3` 委派脚本**恒 exit 0**，失败只体现在 verdict 文本 ⇒ 必须看 `summary.tsv` 的 verdict 列，不能只看 rc。

### 2.3 个人分支 → 公共开发线

| 项 | 事实 |
|---|---|
| 合入前 | 个人分支 `kistich/device-context` 领先/落后 `dev-1.0` = 7 / 160（共同祖先 `4e9c124`）；`dev-1.0` 上 device-context 最后更新 11-19（`e8c3274`）；`origin/dev-1.0` tip `88b9b3b` |
| 干跑 | `dev/device-context/scripts/dryrun_merge_dev1.0.sh`：**0 冲突**、merge rc=0；待合入 **134 文件 +10314/−48**（64 PPU · 54 MLU590 · 7 prototype · 4 docs · 2 summary · STATUS/README/BR_0）；干跑 D 14 项＝`dev-1.0` 自身删的 `dev/images/*/lock.yaml`，与本次合并无关 |
| 执行 | **已按 `dev/sync_to_dev.sh` 流程合入并推送**：`dev-1.0` 合并提交 **`1a1f603`**（`Merge kistich/device-context into dev-1.0`，`--no-ff`，第一父 `88b9b3b`、第二父 `6328e92`；`6328e92` = 个人分支把 `dev-1.0` 并入的合并提交，其第一父为本轮内容提交 `8f38c24`）。回填本合并提交号这一个小提交，经第二次合并 `7d3a404` 并入 `dev-1.0` |
| 共享层改动提醒 | 本轮对共享层的改动只有 `prototype/scripts/replay_acceptance_history.py`（新增，只读脚本）与 `PPU/probes/run_acceptance_ppu.sh` 的 `sel_fail()`；`runtime/` 只有一处版本号字符串由 `0.4.0` → `0.5.0`（见 §3.1），**无接口/签名改动** ⇒ 五后端离线回归不受影响（12-17 实测 ascend 92/0/2 · kunlun 114/0/1 · ppu 118/0/1 · cambricon 113/0/0 · biren 83/0/1） |

### 2.4 历史验收结果回放（「之前有没有掩盖过真实失败」）

**答：有且只有 1 条，是 12-16 那一轮自己发现并当日修掉的 s09；11-03 平头哥 13 段全过是真的。**

回放范围与结果（`docs/ACCEPTANCE_HISTORY_REPLAY_20261218.md` §2 全表，机器可读 `docs/acceptance_history_replay_20261218.json`）：

| 项 | 数 |
|---|---|
| 归档 `summary.tsv` 总数 | **12**（PPU 7 · MLU590 3 · PPU 衍生复核 1 · 空表 1） |
| 旧式（只看 rc）判 PASS | 11 / 12 |
| 加固规则（rc ≠ 0 ∨ verdict 含 `FAIL/PARTIAL/no-verdict/not-ready` ∨ verdict 缺 `PASS/通过` ∨ 同目录步骤日志出现明确失败词）判 PASS | **9 / 12** |
| flagged 行 | **3** 条（PPU 2 条 s09 + 1 条 s06），逐条定性见下 |

> 12-18 复验新增的 2 份 `summary.tsv`（`PPU/probes/retest_20261218_out/`：对照臂未打补丁 / 补丁臂）已计入回放表尾与 §7：**全量 14 份 → 旧式 PASS 13/14、加固后 PASS 10/14**；新增 flagged 1 条 = 对照臂 `r1218_base` 的 `s09`（真失败、属预期对照，正好再次说明加固必要）。

| flagged | 定性 | 结论 |
|---|---|---|
| 12-16 `s09`（衍生快照复核 `img20261208_20261216_full`） | **唯一被掩盖的真失败**：日志 `[verdict] SERVE_STANDARD_FAIL (ready=1 smoke=0)`，但 `run_t3` 恒 exit 0 ⇒ `summary.tsv` 记 `(no-verdict)`、旧 overall 印 `PASS` | 当日已发现、已修脚本（补 `SERVE_STANDARD_FAIL` 进 grep、overall 补 verdict 判定），已写进报告 §0/§5 |
| 10-26 `batch-b s09` | **假 FAIL**（同一 `O`/`HO` 路径 bug 的另一面）：form 臂日志 `form rc=0`（63 s）却印 `[A] 未通过`，消费方腿仍测到 `SERVE_LEG_PASS \| 10/10`（105.74 句/s、p50 28.0 ms、区分度 0.4118） | 不是失败；局限：该轮 form 臂原始 `serve_standard.log` 未入库（写到扁平目录后被覆盖），靠同轮消费方日志 + 11-03 同底座 form PASS 交叉作证 |
| 10-26 `batch-a s06` | **真非零退出** `rc=139⚠️SIGSEGV`（平台 weakref UAF 第 5 载体，`PPU_EXIT_SEGV_CARRIER5_20261026.md`） | 判据本身 4/4 PASS，不属「掩盖」；当日修到 rc=0，不重复计为掩盖 |

**11-03 平头哥 v2 镜像那次 13 段全过 = 真的**（问询稿点名的那次）：

- `PPU/probes/v2_acceptance_20261103_out/s09_t3_form_flat/serve_standard.log` 原文三段：
  `✅ 服务就绪 t=45s` → `维度=1024 范数=1.000000` → `[verdict] SERVE_STANDARD_PASS (ready=1 smoke=1)`；
- 同轮 `acceptance/summary.tsv` 的 s09 列的是消费方腿 `SERVE_LEG_PASS | 10/10`（rc=0，91.65 句/s、p50 34.3 ms、区分度 0.4118）；
- 当时控制台印的 `[A] 未通过` 是**假 FAIL**：`run_t3_ppu_serve_20261014.sh` 只给宿主视角 `HO` 拼了 `$RUNID`、容器视角 `O` 没拼 ⇒ 判据读 `$HO/<runid>/form/`、实际写入扁平目录；已修（`O=$O/$RUNID`），并在 `v2_acceptance_20261103_out/MANIFEST.md §3` 留了反证文件。

**寒武纪三轮干净**：11-03 验收（9 段）、12-16 能力复测（12 段）、12-17 收口（4 段）全部 verdict 含 PASS、无失败词；逐行重判全部通过（旧 overall 只看 rc 的隐患未造成掩盖）。

**本轮回放暴露的规则盲区 → 已加固**（`PPU/probes/run_acceptance_ppu.sh` 尾部，`bash -n` 通过）：

```bash
sel_fail() { awk -F'\t' 'NR>1 && ($2!=0 || $3 ~ /FAIL|PARTIAL|no-verdict|not-ready/ || $3 !~ /PASS|通过/)' "$SUMMARY"; }
```

改动点：verdict 含 `PARTIAL` / `no-verdict` / `not-ready` 也判失败；verdict **缺 `PASS`/`通过`**（grep 漏词造成的空判）也判失败。用 4 份样本回放校验：12-16 全量表 → 抓出 s09；11-03 v2 → 0 条；MLU 11-03 → 0 条；MLU 12-16 → 0 条。

**局限（如实）**：① 回放是「历史归档 + 现规则重算」，不能重跑物理实验；② 10-26 form 臂原始日志未入库（见上）；③ 910C / P800 没有单入口 `summary.tsv` 产物（各自分项脚本），本缺陷形态不适用于它们，但也不在逐文件覆盖范围内。

### 2.5 s09 是否四家必须？PPU 上谁真要用向量/池化服务？

**答：是四家同口径的验收判据之一，不属于「可按芯片声明不适用」的项；PPU 上四个方向有实际使用。**

（1）判据口径 —— `prototype/docs/NEW_CHIP_ONBOARDING_MANUAL_20260920.md` §6.2「推理腿（单卡前向 + vLLM 服务化）」（第 335 行起，原文要点）：

- 服务化判据 = `--runner pooling --convert embed`（**与两实例同口径**），子项：**服务就绪、维度/范数、语义区分度、吞吐与 p50、超长输入 → HTTP 400 → 统一分级 L2_PARAM/raise 且业务继续、服务与设备上下文同卡共存**；
- **参考锚点**：910C 区分度 0.4123 / 108 句/s；P800 0.4102 / 30.70 句/s（前向锚点：910C 0.638、P800 0.6392，维度均 1024）；
- 同一节还写明该 vLLM 版本**没有 `--task` 参数**、`vllm serve` 被杀有 EngineCore 残留占卡 ⇒ 这些是接入方必须踩过的接口事实，不是某家芯片专属。

⇒ 它和「推理腿前向」并列，属于**新芯片接入的通用判据**；能声明「不适用」的是**后端不具备的能力键**（如寒武纪 `context_lifecycle` / `context_query` 明确不具备、`HANDLE_FIELDS_ENUM_REGISTRY` 里的三态），不是验收判据。若总组要把它改成「按芯片可选」，需要改的是接入手册 + 四实例验收口径，**我方不建议**（PPU 上确有真实使用，见下）。我方立场：**不主张 PPU 声明 s09 不适用**，主张「修 plugin → 复跑转绿」。

（2）PPU 上的实际使用（证据逐条，均取公共 `dev-1.0` 上其他方向自己的记录）：

| 方向 | 在 PPU 上用什么 | 证据 |
|---|---|---|
| **performance** | **Qwen3-Embedding-0.6B 单卡 + TP2** 已测（两台同型 16 卡 PPU 主机）；报告开头即写「Qwen3-Embedding 的已测单卡、TP2 和采集分析报告链路可用」 | `dev/performance/evidence/PPU-Inference-v2实测结果-20261104.md` L3 / L8 / L21（TP2：nccl 后端、两台各双 rank 返回 0） |
| **communication** | 六款模型里两款是 embedding：**Qwen3-Embedding-0.6B**（T2Ranking，双卡训练完成，损失 0.8250 → 0.2538）与 **Qwen3-VL-Embedding-8B**（COCO，双卡训练完成） | `dev/communication/docs/PPU_SIX_AND_C14.md` L14 / L16 |
| **rag_ljy（RAG 精排）** | 默认就用 **Qwen3-Embedding-0.6B 的 vLLM embedding 引擎**；其 P800 侧已对**同一个 `isinstance` 缺陷**打过补丁（把 `AsyncModelRunnerOutput` 加进判断） | `dev/rag_ljy/README.md` L8-9；`dev/rag_ljy/scripts/runtime/p800/align_pooling.py` L6-9 |
| **memory** | PPU E2E 用 Qwen3-32B **生成**模型（该路径返回 `ModelRunnerOutput`，**不受**此缺陷影响）；同一份报告记录了路线②镜像内插件版本 | `dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1/REPORT.md` L11 / L31 |

另：12-16 我方在 PTG_1 上采兼容性时抓到的容器清单里，`rag-ljy-ppu112` **正跑在路线②镜像** `flagrelease_ppu_vllm024_gems_540:1012` 上（`Up 2 days`，同机还有 `rag-ljy-es-ppu112` / `rag-ljy-milvus-ppu112`）——即 PPU 上确有方向把 RAG 向量栈部署在**受该缺陷影响的镜像**上；它是否走 `/v1/embeddings`、是否已绕开，**我方未核实**，仅作线索。证据：`PPU/probes/ppu_compat_20261216_out/ppu-compat-20261216-os/host/all.log` L93。

## 3 §三 三件

### 3.1 固化 v0.4.0 与 v0.5.0 日期

| 项 | 我方答复 |
|---|---|
| v0.4.0 是否按现状固化 | **无异议**。v0.4.0 不含壁仞、不含 `HANDLE_EXT_KEYS`（`usage_label` / `owning_stream`）两字段，与总组描述一致 |
| v0.5.0 确切日期 | **2026-12-22 已发布**（12-18 原文为「暂不给日期 / 待我方确认后另报」；12-22 已兑现，见下「v0.5.0 发布补记」） |
| 已做的前置（按总组提醒） | 版本号由 `0.4.0` → **`0.5.0`**（`pyproject.toml` / `runtime/__init__.py` `__component_version__` / `README.md` / 协作仓 `prototype/runtime/__init__.py`；接口版本 `__version__` 仍 `0.1.0` 未动）；**12-22 已打 tag `runtime-v0.5.0`（→ `231027a`）并发布 GitHub Release（id `492160955`）**；`README.md` 口径对齐（47 出口 / 五家 / 安装 URL 换 v0.5.0）；新增 `RELEASE_NOTES_v0.5.0.md`；`pip install` 现装到 0.5.0 |
| v0.5.0 实含（2026-12-22 发布） | ① 第 5 家后端壁仞 BR_0（`biren`，路线 A 厂商官方插件；离线 83/0/1 + 真机 smoke 46/0 + conformance 13+6 + 多流探针 8/8 + 集合通信后端名 `sccl`；**训推两腿/服务化/错误闭环/审计未做**，12-21 起按用户口径挂起）；② 句柄扩展键两字段 `HANDLE_EXT_KEYS`（申请参数透传，统一层纯透传 + 值域校验；910C/P800 12-21 探针 5/5）；③ 寒武纪 MLU590 真机复测后的三键声明（`memory_alloc` / `memory_alloc_stat` / `record_stream`）与 `known_issues` 新增 `MLU-NO-CONTEXT-API`、`MLU-IPC-FORK-MEMPOOL-LIMITS`；④ 安装版冒烟入口 `sys.path` 前插修复（平头哥推理验收反馈；A/B：v0.4.0 ❌ `typing._ClassVar` → 修复后 28/0）；⑤ **不含**仓库收口 Phase 2（删协作仓 `prototype/runtime/` 副本 / README 只推 pip）：待 910C 实例复测 T2/T3/T6（受 v4/v2 镜像分发阻塞）后执行，已写入 Release 已知限制 |

**v0.5.0 发布补记（2026-12-22）**

| 项 | 值 |
|---|---|
| Release | https://github.com/FlagRT/flagos-device-context/releases/tag/runtime-v0.5.0 （id `492160955`；name `runtime v0.5.0 · 增量版（biren 后端 / HANDLE_EXT_KEYS / MLU590 能力声明 / 安装版冒烟入口修复）`；draft=False · prerelease=False；正文 6769 字符 = `RELEASE_NOTES_v0.5.0.md`） |
| tag / 提交 | tag `runtime-v0.5.0` → `231027a`（发版提交，`main` 当时 tip）；其后 `12afb56` 仅改 `RELEASE_NOTES_v0.5.0.md` §6.1 核对口径（正文已同步 PATCH） |
| 附件 | `flagos_device_context-0.5.0-py3-none-any.whl`（213,033 B）· `flagos_device_context-0.5.0.tar.gz`（186,069 B）；均 `uploaded` |
| SHA-256（本地 `shasum -a 256` = GitHub 资产 `digest` 逐字一致） | wheel `ef24fd3558bef42a9d1ffd867d28d62d6d557e5193acbd0b8d977e482105a835`<br>sdist `490cc70dc2b7e4d6a7ddc280f8e24dddba31cb96c5eb328f748c588667447be9` |
| 发布后核验 | GitHub 资产 `digest` 与本地两值一致；wheel 经 Release URL `pip download` 成功并复算一致（clean venv 安装 0.5.0 / 47 出口）；sdist 的 URL 直连本轮因本机到 `release-assets.githubusercontent.com` 出口超时 / 代理 502 未下载成功（资产大小一致，内容以 digest 为准） |
| 证据 | `dev/device-context/probes/release_v050_20261222_out/`（`MANIFEST.md` · `verify_20261222.log` · `rel_check.json`） |

### 3.2 SHA-256 补齐（已做）

```text
e4db9702338887104b9876b727b024ec6c47cbbed81de2e67f55461af82a60b9  flagos_device_context-0.4.0-py3-none-any.whl
a60cf11b8661518267c7d5639a14e4fae3287e45bcd6a1095289c3d9a70bbf93  flagos_device_context-0.4.0.tar.gz
```

- 来源：总组给的值；我方从发布页**重新下载两个资产**，`shasum -a 256` 独立复算，**逐字一致**。
- 落点：GitHub Release `runtime-v0.4.0` 正文新增 §6.1（含复算方式与勘误）；`flagos-device-context/RELEASE_NOTES_v0.4.0.md` §6.1 同文。

### 3.3 源码包文件名（已更正）

| | 名称 |
|---|---|
| 更正前（错，连字符） | `flagos-device-context-0.4.0.tar.gz` |
| 更正后（对，下划线，GitHub 资产实际名） | **`flagos_device_context-0.4.0.tar.gz`** |

Release 正文 §6 附件表已改正，并在 §6.1 留一行勘误（写明上一版页面名会导致照名下载 404）。

## 4 本轮我方改动清单（可复核）

| 文件 | 改动 |
|---|---|
| `dev/device-context/prototype/scripts/replay_acceptance_history.py` | **新增**：历史 `summary.tsv` 回放器（`--root` / `--json`，规则与加固后脚本同源） |
| `dev/device-context/docs/acceptance_history_replay_20261218.json` | **新增**：回放机器可读结果 |
| `dev/device-context/docs/ACCEPTANCE_HISTORY_REPLAY_20261218.md` | **新增**：回放报告（§2 全表 12 份、§3 三条 flagged 定性、§6 对总组答复） |
| `dev/device-context/PPU/probes/run_acceptance_ppu.sh` | **加固判定** `sel_fail()`（`PARTIAL`/`no-verdict`/`not-ready`/缺 PASS 均判失败） |
| `dev/device-context/PPU/docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md` | §3 追加补记①②（同源 + 路线②口径更正）、**③ 12-18 复验**；§5 第 3 条⚠️ 改口径 |
| `dev/device-context/PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md` | **新增**：12-18 真机复验报告（路线②镜像实测 md5 + s09 一行补丁 A/B：FAIL→PASS） |
| `dev/device-context/PPU/probes/retest_20261218_out/` | **新增**：复验证据（两臂 `summary.tsv` / `serve_standard.log` / `vllm_serve.log` / `proto_infer_serve_result.json` / `MANIFEST.md` / 探测原文） |
| `summary/WEEKLY_REPORT_20261216.md` | 把「两张镜像插件同版本」一句改成「引用显存方向 12-08 记录 ⇒ 推断同风险，待新底座实测」 |
| `dev/device-context/docs/INQUIRY_REPLY_20261218.md` | 本文件（含 12-18 复验补记）；个人分支提交 `3f6b95a`，合入 `dev-1.0` 的合并提交 `a6857f5`（2026-12-18） |
| `dev/device-context/STATUS.md` | 第三十九轮条目 |
| 自建仓 `flagos-device-context`：`RELEASE_NOTES_v0.4.0.md`(§6/§6.1)、`pyproject.toml`、`runtime/__init__.py`、`README.md` | 版本号 → 0.5.0；Notes 补 SHA-256 + 文件名勘误 |
| GitHub Release `runtime-v0.4.0` 正文 | 已 PATCH：补 §6.1 SHA-256、改附件表文件名、留勘误 |

## 5 依赖总组 / 待确认事项

1. **新底座镜像固化修复**：构建时让 `vllm-plugin-FL` 的 commit ≥ `039fb46`（含 `0c833a4`）。属基座/镜像构建侧，我方无法代做（我方对 `vllm-plugin-FL` dev-1.0 有写权、对上游 `flagos-ai/vllm-plugin-FL` 无写权）。
2. **新镜像上留一次 embedding 实测**（§2.1 两项 + §2.2 一次 s09 复跑）—— **12-18 已在派生镜像上以一行补丁做 A/B 验证（FAIL → PASS，10/10）**，可作预期参考，但仍以新底座镜像自身实测为最终判据；我方配合执行或收结果都行。
3. **v0.5.0 发布日期**：**已于 2026-12-22 发布**（`runtime-v0.5.0`，Release id `492160955`；详见 §3.1 补记与 Release 页）。
4. 已确认无异议：v0.4.0 固化（不含壁仞、不含两字段）。
