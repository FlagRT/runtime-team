# s09 embedding 服务化 · 路线②镜像实测 + 一行插件补丁 A/B（2026-12-18）

> 时间：**2026-12-18 09:30–09:56 CST** ｜ 机器：**PTG_1**（`192.168.5.117`，宿主 `hostname=localhost.localdomain`，登录 `xliu969`）
> 镜像：路线① 派生快照 `thead-base-vllm024-test:20261208`（id `sha256:8f85a892…f5e7ba`）· 路线② `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`（id `sha256:6cd05dcd…08527`）
> 入口：`PPU/probes/run_acceptance_ppu.sh --only s09`（`RUNID=r1218_base` / `r1218_patch`）｜证据：`PPU/probes/retest_20261218_out/MANIFEST.md`
> 触发：总组 12-17 问询 **§二.1**（「两张镜像插件版本相同」是实测还是推断？）与 **§二.2**（「带上修复后 s09 能否转绿」）
> 边界：**临时容器只读/一行 sed**——镜像未 commit、未打 tag、未入 `dev/images/`、未改 `stack.lock`；容器与远端工作目录用完已删。

## 0 结论

| 问 | 本轮实测结论 | 证据 |
|---|---|---|
| 路线② 镜像内 `vllm-plugin-fl` 是版本？ | **`0.3.0rc2.post3`**（`importlib.metadata` 直读），`vllm 0.24.0+empty`、`torch 2.11.0+v0.1.0.ppu2.1.0.oe`、`transformers 5.19.0`、`flag_gems 5.4.0+g0d95c2092` | `route2_and_md5_probe_20261218.txt` §2 |
| 「两张镜像插件版本相同」是实测还是推断？ | **已升为实测**：两镜像 `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py` **md5 逐字节相同** = `0f2b9650be06f9a75bf0273449516197`（同为 59766 字节、mtime `Oct 12 16:37`），**同为未修版**（L1031 `isinstance(output, (ModelRunnerOutput, NoneType)):`，L1034 `assert isinstance(output, IntermediateTensors)`） | 同上 §3–§4 |
| 不修时 s09 是什么结果？（同日复现 12-16） | **`SERVE_STANDARD_FAIL (ready=1 smoke=0)`**：form 臂 `✅ 服务就绪 t=80s` → `POST /v1/embeddings` HTTP 500 `EngineDeadError`；`overall: FAIL` | `acceptance_ppu/r1218_base/summary.tsv` · `dc_t3_20261014/r1218_base-t3/form/serve_standard.log` |
| 只给那一行补丁后 s09 能否转绿？ | **能**：`SERVE_STANDARD_PASS (ready=1 smoke=1)` + `SERVE_LEG_PASS \| 10/10`，`overall: PASS`；`维度=1024 范数=1.000000`、同卡跨流 `3.0`、区分度 `0.3763`（判据 ≥0.10） | `acceptance_ppu/r1218_patch/summary.tsv` · `…/r1218_patch-t3/consumer/proto_infer_serve_result.json` |
| 归因 | 同镜像、同机、同日、同脚本，**只改容器内 `worker.py` 一行 `isinstance`** ⇒ A 失败 / B 通过 ⇒ 阻断点确是该行（与昆仑芯 11-22 登记同一行） | §3 |
| 不构成 | ① 不是「新底座/年底发版镜像」上的验证（那要以总组构建的新镜像为准，见 §6）；② 不作性能结论；③ 未在路线②镜像上跑 s09 | §5 · §6 |

## 1 做了什么（可复现）

| 步 | 动作 |
|---|---|
| 1 | 登录 PTG_1（`xliu969`）；`docker images` 确认两镜像在机；`ppu-smi` 卡 0–15 全 `2MiB / 0%`，端口 8100 空闲 |
| 2 | **只读探 route②**：`docker run --rm --entrypoint bash <路线②镜像>` 读包版本与 `worker.py` 关键行；`docker run --rm --entrypoint md5sum` 比对两镜像 `worker.py` |
| 3 | 起临时容器 `ppu1-dc-retest1218` = `thead-base-vllm024-test:20261208`，`--network host`、`--shm-size 32g`、挂 `-v /tmp/ppu-retest-20261218:/workspace` 与模型只读、附 `/dev/alixpu{,_ctl,_ppu0,_ppu1}`、`-e VLLM_HOST_IP=127.0.0.1 -e USE_HUB_KERNELS=0 -e NCCL_SOCKET_IFNAME=lo`，入口 `sleep infinity` |
| 4 | 仓库 HEAD 拷到 `/tmp/ppu-retest-20261218/runtime-team/`，**只改两处**（`s#hliu553-dc-dev#ppu1-dc-retest1218#g`、`s#/bmcp_lvm_fs/hliu553#/tmp/ppu-retest-20261218#g`）于 `run_acceptance_ppu.sh` 与 `run_t3_ppu_serve_20261014.sh`；`prototype/scripts/serve_standard.sh` md5 `2431b0a0b4f8c4b189ea3dc734e44a21` 与仓库文件一致（逻辑零改动） |
| 5 | **A 臂** `RUNID=r1218_base`（容器内插件原样） |
| 6 | 容器内一行 `sed`（见 §4），AST 校验通过 |
| 7 | **B 臂** `RUNID=r1218_patch` |
| 8 | `docker rm -f ppu1-dc-retest1218`、删 `/tmp/ppu-retest-20261218`；`ppu-smi` 卡 0/1/2 回 `2MiB / 0%`；残留 `vllm serve` 进程 0 |

> 环境特异（同 12-16）：PTG_1 本机回连自身 IP 超时 ⇒ 进度服务要 `VLLM_HOST_IP=127.0.0.1`；`transformers ≥5` 的 `model.train()` 要 `USE_HUB_KERNELS=0`（只影响 s07）；`NCCL_SOCKET_IFNAME=lo` 只影响 s07/s09 的 c10d。三者由容器 env 外传，**不写进脚本默认**。

## 2 路线② 镜像实测（要点）

- 镜像 id / 时间：`sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527`，`2026-10-12 17:58:46 +0800 CST`。
- 包版本：`vllm-plugin-fl 0.3.0rc2.post3`、`vllm 0.24.0+empty`、`torch 2.11.0+v0.1.0.ppu2.1.0.oe`、`transformers 5.19.0`、`flag_gems 5.4.0+g0d95c2092`（Python 3.12.3）。
- `/opt/vllm-plugin-FL/.git/HEAD` = `ref: refs/heads/0.3.0-rc2`；`worker.py` 59766 字节、`Oct 12 16:37`。

```
1031:            if isinstance(output, (ModelRunnerOutput, NoneType)):
1034:        assert isinstance(output, IntermediateTensors)
```

- **两镜像该文件 md5 相同**：`0f2b9650be06f9a75bf0273449516197`（路线①派生 20261208 与 路线② 1012 各跑一次 `md5sum`，逐字一致）
  ⇒ 12-17 问询里「两张镜像插件版本相同」那句，此前是**引用显存方向 12-08 实测记录**的推断，**本轮已亲测坐实**（且是**逐字节相同**，不是"同为某版本号"而已）。
- 两镜像其余包装不同（`torch 2.10.0` vs `2.11.0+…`、`transformers 5.27.0` vs `5.19.0`、`vllm 0.24.0+flagos` vs `0.24.0+empty`）——**插件文件一致**，其余不一致。
- 补丁后该文件 md5 变 `0b54f1c4d0572aa1794fb32940345632`（= 原文件 + 一行 `sed`）。

## 3 s09 A/B（同一镜像、同机同日）

### 3.1 臂 A · 未打补丁（复现 12-16）

| 项 | 读数（逐字） |
|---|---|
| `summary.tsv` | `s09	0	SERVE_STANDARD_FAIL SERVE_STANDARD_FAIL ` |
| 外壳 `overall` | `overall: FAIL（1/1 段 rc≠0 或 verdict 含 FAIL/PARTIAL/no-verdict 或缺 PASS）` |
| form 臂（`dc_t3…/r1218_base-t3/form/serve_standard.log`） | `✅ 服务就绪 t=80s` → 冒烟 `POST /v1/embeddings` 耗时 8 s → `❌ 冒烟失败`、`HTTP 500 {"error":{"message":"EngineCore encountered an issue…","type":"InternalServerError","code":500}}` → `[verdict] SERVE_STANDARD_FAIL (ready=1 smoke=0)` |
| vllm 日志 | `vllm.v1.engine.exceptions.EngineDeadError`（12-16 栈为 `AssertionError` at `worker.py:1034`，同文件同镜像） |
| consumer 臂 | 服务起得来（`✅ 服务就绪`）但冒烟同样 500；随后 `ready` 轮询空转（消费者脚本固定 90×10 s 上限） |
| 时间 | 启动 `09:32:31`；form 500 在 `09:34:13`；consumer 冒烟失败 `09:35:16`；整段收尾在 `09:50` 前后（空转所致） |

⚠️ 臂 A 的 **`rc=0`**（`run_t3` 委派脚本恒 exit 0）；`overall: FAIL` 是 12-16/12-18 加固后的 `sel_fail()` 抓出来的 ——
**旧式只看 rc 的写法会把这轮真失败再印成 `overall: PASS`**，与本轮加固目的互为印证。

### 3.2 臂 B · 容器内一行补丁

| 项 | 读数（逐字） |
|---|---|
| `summary.tsv` | `s09\t0\tSERVE_STANDARD_PASS SERVE_LEG_PASS \| 10/10 SERVE_STANDARD_PASS ` |
| 外壳 `overall` | `overall: PASS（1 段 rc=0 且 verdict 均为 PASS、无 FAIL/PARTIAL/no-verdict）` |
| form 臂（`…/r1218_patch-t3/form/serve_standard.log`） | `✅ 服务就绪 t=40s` → `维度=1024 范数=1.000000`（冒烟 0 s）→ `[verdict] SERVE_STANDARD_PASS (ready=1 smoke=1)` |
| consumer 臂 `verdict` | `SERVE_LEG_PASS`，`passed 10 / total 10`（`perf`: `qps 3.54`、`p50 146.1 ms`、`max 2037.8 ms`、`rounds 5`、`batch 3`） |
| 时间 | 启动 `09:49:55` → form `09:50:03`–`09:51:06` → consumer 完成 `09:53` 前 |

消费方 10 项逐字（`…/r1218_patch-t3/consumer/proto_infer_serve_result.json` `checks`）：

| # | 项 | 结果 | detail |
|---|---|---|---|
| 1 | `device_context` | ✅ | 后端=ppu 设备数=2 已绑定 device 0 |
| 2 | `stream_on_serving_device` | ✅ | **服务运行同卡上跨流计算 = 3.0**（= 服务与设备上下文**同卡共存**） |
| 3 | `service_ready` | ✅ | `/v1/models -> 200`，served model = `qwen3-embedding-0.6b` |
| 4 | `embedding_valid` | ✅ | 维度=1024 有限=True 首条范数=1.000000 |
| 5 | `semantic_order` | ✅ | 同主题 0.6572 > 异主题最小 0.2809 |
| 6 | `semantic_gap` | ✅ | 区分度 0.3763（判据 ≥0.10） |
| 7 | `throughput` | ✅（仅记录） | 3.54 句/s，p50 146.1 ms |
| 8 | `error_injection` | ✅ | 超长输入 → HTTP 400（`maximum context length is 4096 tokens…`）→ 统一分级 `L2_PARAM` / `disposition=raise` |
| 9 | `error_grading_consistency` | ✅ | 期望 L2_PARAM/raise，实测 L2_PARAM/raise |
| 10 | `business_continues` | ✅ | 注入后仍可正常请求，维度一致 |

⇒ 手册 §6.2 服务化判据的 6 个子项（就绪 / 维度范数 / 语义区分度 / 吞吐与 p50 有读数 / 超长 400 分级且业务继续 / **同卡共存**）**全部取得读数并通过**。

## 4 补丁（一行）与清理

```bash
# 容器内（不改镜像、不 commit）；AsyncModelRunnerOutput 在该文件 L63 已 import，无需加 import
docker exec ppu1-dc-retest1218 sed -i \
  '1031s/isinstance(output, (ModelRunnerOutput, NoneType))/isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, NoneType))/' \
  /opt/vllm-plugin-FL/vllm_fl/worker/worker.py
# 补丁后（sed -n 1030,1035p）：
#             if isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, NoneType)):
#                 return output
#         assert isinstance(output, IntermediateTensors)
# python3 -c 'ast.parse(...)' ⇒ AST_OK
```

这行与 `dev/issues/vllm-plugin-fl-pooling-dispatch`（昆仑芯 11-22，`FlagRT/vllm-plugin-FL` 合并 `039fb46` / 本体 `0c833a4`）**同一行**；
昆仑芯当时也是在**同一容器内手工 sed、不重建镜像**复现 PASS（`overall: PASS`、`EMBED_OK, dim= 1024`）。
⇒「**发版镜像带上修复后 s09 应转绿**」在本镜像上得到直接验证：**预期成立**（仍需以新底座镜像自身实测为准，§6）。

清理：`docker rm -f ppu1-dc-retest1218` → 删 `/tmp/ppu-retest-20261218`（含 root 属主的挂载空目录，用一次性容器内 `rm -rf` 清）→ `ppu-smi` 卡 0/1/2 回 `2MiB / 0%`、`pgrep -af "[v]llm serve"` 空。

## 5 数值可比性（如实）

| 读数 | 本轮（B 臂，12-18） | 11-03 v2 归档 | 说明 |
|---|---|---|---|
| 区分度 | **0.3763** | 0.4118 | 同一脚本 `proto_infer_serve.py`，`rounds=5`；判据门槛 ≥0.10，两者均过；**是否同量级受模型/服务栈差异影响，不作结论** |
| 吞吐 / p50 | 3.54 句/s / 146.1 ms（max 2037.8 ms） | 91.65 句/s / 34.3 ms | ⚠️ 差 ~26×；本轮 `max 2.0 s` 显示首轮含编译开销；且本轮 PTG_1 同机多个他人容器在跑；**本轮只作功能判据，不作性能结论，原因未定位**（未验证项） |
| 就绪时延 | form 40 s（A 臂 80 s） | — | 就绪不属吞吐口径 |
| 维度 / 范数 | 1024 / 1.000000 | 1024 / 1.000000 | 一致 |

## 6 局限（如实列）

1. **只跑了 s09 一段**（`--only s09`），其余 12 段本轮未重跑；12-16 在同一镜像上已 12 PASS，且本轮未改 runtime。
2. **只验了派生快照 `thead-base-vllm024-test:20261208` + 容器内一行 `sed`**，不是「新底座镜像」；路线② `…1012` 只做了只读探包与 md5 比对，**未在其上跑 s09**（该镜像无我方 `/workspace` 布局与模型挂载配置）。
3. **单卡 `DEV=0`、`EAGER=1`、`gmu` 脚本默认**（12-16 同口径）；多形态（`gmu 0.9` / `EAGER=0` / TP2）未做。
4. 单次运行，无重复 n 次；A/B 各一轮（同镜像同机同日，环境变量一致）。
5. 补丁只落在临时容器可写层；**镜像未改**；因此结论的适用形态是「**镜像里带着这行修复**」，不是「我们改了镜像」。

## 7 证据索引（`PPU/probes/retest_20261218_out/`）

| 路径 | 内容 |
|---|---|
| `MANIFEST.md` | 证据索引（时间线、判据结论、与 12-16 的关系、路径改写说明） |
| `route2_and_md5_probe_20261218.txt` | 路线②包版本 / `worker.py` 关键行 / 两镜像 md5 / 补丁前后 `sed -n` / 容器 env 原文 |
| `acceptance_ppu/r1218_base/` · `acceptance_ppu/r1218_patch/` | 两臂 `summary.tsv` + `s09-serve.log` |
| `dc_t3_20261014/r1218_base-t3/{form,consumer}/` · `dc_t3_20261014/r1218_patch-t3/{form,consumer}/` | 两臂 `serve_standard.log` / `vllm_serve.log`；B 臂另有 `proto_infer_serve_result.json`（10/10 逐字） |
| `host_r1218_base.log` · `host_r1218_patch.log` | 两臂外壳日志（`overall: FAIL` / `overall: PASS`） |
