# 证据索引 · s09 embedding 复验（路线②镜像插件版本 + 一行补丁 A/B，2026-12-18）

> 机器：**PTG_1**（`192.168.5.117`，宿主 `hostname=localhost.localdomain`）｜账号 `xliu969`｜时间 **2026-12-18 09:30–09:56 CST**
> 报告：`PPU/docs/PPU_S09_PLUGIN_FIX_AB_20261218.md`
> 被测镜像：路线① 派生快照 `thead-base-vllm024-test:20261208`（id `sha256:8f85a892…f5e7ba`，80 层）；
> 　　　　　路线② `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`（id `sha256:6cd05dcd…08527`）
> ⚠️ 本轮**只读/临时容器**：容器 `ppu1-dc-retest1218` 用完 `docker rm -f`，远端临时目录 `/tmp/ppu-retest-20261218` 已删；
> 　　**镜像未 commit、未打 tag、未入 `dev/images/`、未改 `stack.lock`**；补丁只落在容器**可写层**（一行 `sed`）。

## 目录

| 路径 | 内容 |
|---|---|
| `acceptance_ppu/r1218_base/` | **对照臂 A（未打补丁）** 单入口 `run_acceptance_ppu.sh --only s09`：`summary.tsv`（`rc=0` / `SERVE_STANDARD_FAIL SERVE_STANDARD_FAIL`）、`s09-serve.log`（form 臂 HTTP 500 EngineDead、`[A] 未通过`、`[B]` 消费方冒烟 500、`[verdict] SERVE_STANDARD_FAIL (ready=1 smoke=0)`） |
| `acceptance_ppu/r1218_patch/` | **实验臂 B（容器内一行补丁）**：`summary.tsv`（`SERVE_STANDARD_PASS SERVE_LEG_PASS \| 10/10 SERVE_STANDARD_PASS`）、`s09-serve.log`（`ready=1`、`[4] 语义 区分度 0.3763`、`[5] 吞吐 3.54 句/s p50 146.1ms`、`=== SERVE_LEG_PASS \| 10/10 ===`） |
| `dc_t3_20261014/r1218_base-t3/{form,consumer}/` | A 臂委派证据：`serve_standard.log`（form 臂 `ready=1 smoke=0`、HTTP 500 原文）、`vllm_serve.log`（含 `AssertionError` 栈）、`serve_standard.pid` |
| `dc_t3_20261014/r1218_patch-t3/{form,consumer}/` | B 臂委派证据：`serve_standard.log`（`✅ 服务就绪 t=40s` → `维度=1024 范数=1.000000` → `[verdict] SERVE_STANDARD_PASS (ready=1 smoke=1)`）、**`proto_infer_serve_result.json`（`verdict: SERVE_LEG_PASS`，`passed 10 / total 10`，10 项 `detail` 逐字）**、`vllm_serve.log` |
| `host_r1218_base.log` | A 臂宿主级外壳日志（`overall: FAIL（1/1 段 rc≠0 或 verdict 含 FAIL/PARTIAL/no-verdict 或缺 PASS）`） |
| `host_r1218_patch.log` | B 臂宿主级外壳日志（`overall: PASS（1 段 rc=0 且 verdict 均为 PASS、无 FAIL/PARTIAL/no-verdict）`） |
| `route2_and_md5_probe_20261218.txt` | 路线②镜像内实测原文（包版本、`worker.py` L1031/1034、两镜像 `worker.py` md5 比对） |

## 判据结论（逐字，见两份 `summary.tsv`）

| 臂 | 容器内 `worker.py:1031` | summary.tsv verdict | overall | 判定 |
|---|---|---|---|---|
| A `r1218_base` | `if isinstance(output, (ModelRunnerOutput, NoneType)):`（原样） | `SERVE_STANDARD_FAIL SERVE_STANDARD_FAIL`（rc=0，委派脚本恒 0） | **FAIL** | 与 12-16 同结果，复现成立 |
| B `r1218_patch` | `if isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, NoneType)):`（容器内 sed 一行） | `SERVE_STANDARD_PASS SERVE_LEG_PASS \| 10/10 SERVE_STANDARD_PASS`（rc=0） | **PASS** | 判据转绿 |

⚠️ 两臂 `rc` 都是 0（`run_t3` 恒 exit 0）⇒ 只能看 verdict；A 臂的 `overall: FAIL` 是 12-16 加固后的 `sel_fail()` 抓出来的
（旧式只看 rc 会把它再印成 `overall: PASS`）。

## 轮次时间线（宿主 `date`）

| 时刻 | 事件 |
|---|---|
| 09:30 | 登录 PTG_1（`xliu969`），`docker images` 确认两张镜像在机；`ppu-smi` 卡 0–15 全 `2MiB / 0%` |
| 09:31 | 路线②镜像 `docker run --rm` 探包版本与 `worker.py` 关键行（不占卡）；两镜像 `worker.py` md5 比对 |
| 09:32 | 起临时容器 `ppu1-dc-retest1218`（= `thead-base-vllm024-test:20261208`，`--network host`，挂 `-v /tmp/ppu-retest-20261218:/workspace` + 模型 `:ro`，`-e VLLM_HOST_IP=127.0.0.1 -e USE_HUB_KERNELS=0 -e NCCL_SOCKET_IFNAME=lo`，附 `/dev/alixpu{,_ctl,_ppu0,_ppu1}`） |
| 09:32:31 | **A 臂** 启动（`RUNID=r1218_base`） |
| 09:34:13 | A 臂 form 臂 `POST /v1/embeddings` → HTTP 500 `EngineDeadError` |
| 09:35:16 | A 臂 consumer 臂冒烟失败（服务已就绪但功能不通）；就绪轮询空转到 09:50 前后 |
| 09:49:55 | **B 臂** 启动（`RUNID=r1218_patch`，容器内已 `sed` 打补丁，见 `route2_and_md5_probe_20261218.txt` 的补丁前后 `sed -n`） |
| 09:50:03 → 09:51:06 | B 臂 form 臂：`ready` 40 s、`维度=1024 范数=1.000000`、`SERVE_STANDARD_PASS (ready=1 smoke=1)` |
| 09:51 → 09:53 | B 臂 consumer 臂：`SERVE_LEG_PASS \| 10/10` |
| 09:53 | 取回证据（`retest_out.tgz` 13 KB / 28 文件），`docker rm -f ppu1-dc-retest1218`，删远端工作目录，`ppu-smi` 卡 0/1/2 回 `2MiB / 0%` |

## 与 12-16 复核的关系

- 同一张镜像（`sha256:8f85a892…`）、同一套判据（`run_acceptance_ppu.sh` + `run_t3_ppu_serve_20261014.sh` + `serve_standard.sh`）、同一台机（PTG_1）。
- 12-16 的 s09 证据在 `../derived_img20261208_review_20261216_out/`（`img20261208_20261216_full`）；本轮 A 臂是**同日重跑复现**，B 臂是**只改一行**后的对照。
- 本轮脚本由仓库 HEAD 拷出后只做**两处路径/容器名改写**（`hliu553-dc-dev`→`ppu1-dc-retest1218`，`/bmcp_lvm_fs/hliu553`→`/tmp/ppu-retest-20261218`），
  逻辑未改；`prototype/scripts/serve_standard.sh` 的 md5 `2431b0a0b4f8c4b189ea3dc734e44a21` 与仓库文件一致。
