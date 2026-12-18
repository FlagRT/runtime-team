# 派生镜像 `thead-base-vllm024-test:20261208` · device-context 职责复核

> 时间：2026-12-16 16:55–17:25 CST ｜ 机器：**PTG_1（`192.168.5.117`，`hostname=localhost.localdomain`）**｜ 账号 `xliu969`（docker 组）
> 测试容器：`ppu1-dc-review`（= 派生镜像本身，`--network host`，挂 `/dev/alixpu`·`/dev/alixpu_ctl`·`/dev/alixpu_ppu0`·`/dev/alixpu_ppu1`，`/tmp/ppu-review → /workspace`，0.6B 模型只读挂载）
> 入口：`PPU/probes/run_acceptance_ppu.sh`（`RUNID=img20261208_20261216_full`；复用同一套 13 段判据）
> 证据：`PPU/probes/derived_img20261208_review_20261216_out/`

## 0 结论

| 项 | 结果 |
|---|---|
| 13 段总体 | **12 段 PASS，s09 服务化 FAIL**。⚠️ 脚本 `overall: PASS（13 段全部 rc=0）` 是**误报**：`run_t3` 内部 `SERVE_STANDARD_FAIL` 仍返回 0，且 s09 verdict 的 grep 未包含 `SERVE_STANDARD_FAIL`（已修脚本，见 §5） |
| s01–s08 / s10–s13 | **全 PASS、rc=0**（离线 118/0/1、对称性 7/0、smoke 46/0、conformance 13/13+6/6、不变式 4/4、训练腿 6/6 loss 逐字 15.4498→11.1530、推理腿 13/13、错误闭环 5/0/0、多流 8/8、图捕获 4/4、配额 3/3、职责审计 73/0/5（78）） |
| **s09 服务化（embed）** | ❌ `SERVE_STANDARD_FAIL (ready=1 smoke=0)`：vLLM 0.24.0 就绪，但 `POST /v1/embeddings` → HTTP 500，`AssertionError` at `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1034`；消费方臂 `Connection refused`（服务已挂） |
| 根因归属 | **vllm-plugin-FL 0.3.0rc2.post3 自身对 vLLM 0.24 pooling 未适配**（§3），不是本层 runtime 代码改动不到位；torch/triton/flagtree 与 v2 锚定一致，其余 12 段读数与 v2 基线一致 |
| 镜像是否被改动 | 否。只以只读/临时容器方式复核，未 commit、未改 tag、未动 `dev/images` / `stack.lock` |

## 1 镜像事实（实测）

| 项 | 实测值 |
|---|---|
| id | `sha256:8f85a892256849a77c35233031b0c9f2aa453d7de05fbb754c479967c8f5e7ba` |
| parent | `sha256:1ba7ead15378160ba9aa1dafcfb77686de6b16732590ffab062bab19c60c32b8`（= v2 锚定镜像 id） |
| 层数 | **80**（父 79 层 + 顶层 `docker commit` 1 层，674 MB） |
| Created | 2026-12-08T14:06:39Z（22:06:39 CST） |
| extra label | `org.flagrt.fm-official-base=xliu969-fm-base-install-offline-5r1nYx`；仍保留 v2 的 `org.flagrt.base.ref` / `org.flagrt.delta` / maintainer（Alibaba Cloud EGS&LingJun） |

容器内包版本（派生镜像 vs v2）：

| 包 | v2 锚定 | 派生 `20261208` |
|---|---|---|
| torch | 2.10.0 | **2.10.0（未变）** |
| triton | 3.6.0（import） | **3.6.0（未变）** |
| flagtree | 0.7.0+ppu.gite223f42c | **0.7.0+ppu.gite223f42c（未变）** |
| vllm | 0.19.0+cu130 | **0.24.0+flagos** |
| transformers | 4.57.0 | **5.27.0** |
| vllm-plugin-fl | 无 | **0.3.0rc2.post3**（`/opt/vllm-plugin-FL`） |
| flag_gems | 无 | **5.4.0+g0d95c2092** |

同时新增/带入：`deep_gemm 1.0.0+dev284.g5ebfaef89`、`compressed-tensors 0.17.0+flagos`、`xgrammar 0.2.3+flagos`、`opencv-python-headless 5.1.0.95+flagos`。⇒ 与 12-08 memory 线 `image-provenance.txt` 的 `candidate-freeze` 一致（`vllm==0.24.0+flagos`、`transformers==5.27.0`、`flag_gems 5.4.0+g0d95c2092`、plugin-FL @ `f1052770`）。

## 2 13 段判据结果（RUNID `img20261208_20261216_full`，原始 `summary.tsv` 存证）

| 段 | rc | verdict（逐字） | 关键读数 |
|---|---|---|---|
| s01 离线契约自检 | 0 | `PASS` | **118 通过 / 0 失败 / 1 跳过** |
| s02 跨后端对称性 | 0 | `PASS` | **7 / 0** |
| s03 smoke | 0 | `PASS` | **46 通过 / 0 失败** |
| s04 conformance 13 | 0 | `CONFORMANCE_PASS` | **13/13** |
| s05 conformance 推理 6 | 0 | `CONFORMANCE_PASS` | **6/6**（`rel_err=6.59e-06`） |
| s06 契约不变式 I1–I4 | 0 | `CONTRACT_INVARIANTS_PASS` | **4/4** |
| s07 训练腿（2 卡 50 步） | 0 | `TRAIN_LEG_PASS 6/6` | loss `15.4498→11.1530`（**与 v2 归档逐字相同**）；rank0 `5072.6` / rank1 `5057.0` tok/s |
| s08 推理腿（单卡） | 0 | `INFER_LEG_PASS 13/13` | dim 1024；`126.12 句/s` p50 `23.63ms`；区分度 **`0.6389`**（v2 归档 `0.6391`，差 0.0002 ≈ 0.03%） |
| **s09 服务化 + 消费方腿** | 0（⚠️假 rc） | ⚠️ raw grep `(no-verdict)`；**真实 `SERVE_STANDARD_FAIL (ready=1 smoke=0)`**，消费方 `rc=1` | 见 §3 |
| s10 错误闭环 + 多流 + 调度效果 | 0 | `ERROR_RECOVERY_LOOP_PASS`（5/跳过0/失败0）· `STREAM_SEMANTICS_PASS 8/8` · `STREAM_PRIORITY_SCHED_EFFECT_PASS`（`applicable=True`, `effect_observed=False`，如实） | 同 v2 口径 |
| s11 图捕获 | 0 | `GRAPH_CAPTURE_PASS` | **4/4** |
| s12 流配额 | 0 | `STREAM_QUOTA_PASS` | **3/3** |
| s13 职责响应审计 | 0 | `DUTY_RESPONSE_PASS` | **OK 73 / FAIL 0 / SKIP 5（共 78）** |

## 3 s09 失败证据与根因

`form` 臂：`✅ 服务就绪 t=70s` → `POST /v1/embeddings` 返回
`{"error":{"message":"EngineCore encountered an issue...","type":"InternalServerError","code":500}}`，服务端栈：

```
File "/opt/vllm-plugin-FL/vllm_fl/worker/worker.py", line 1034, in execute_model
    assert isinstance(output, IntermediateTensors)
AssertionError
```

源码对照（容器内实测）：

| 文件:行 | 内容 |
|---|---|
| `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1031` | `if isinstance(output, (ModelRunnerOutput, NoneType)): return output` → 认的太窄 |
| `vllm/v1/worker/gpu_worker.py:905-908`（官方 0.24） | `if isinstance(output, ModelRunnerOutput \| AsyncModelRunnerOutput \| NoneType): return output` |
| `vllm/v1/worker/gpu_model_runner.py:3413` | pooling（embedding）路径返回 **`AsyncGPUPoolingModelRunnerOutput`**（继承 `AsyncModelRunnerOutput`，不是 `ModelRunnerOutput`） |

⇒ `--runner pooling --convert embed` 下 `output` 是 `AsyncGPUPoolingModelRunnerOutput`，落到 plugin Worker 的 `assert isinstance(output, IntermediateTensors)` ⇒ **EngineDeadError / HTTP 500**。生成/completions 路径返回 `ModelRunnerOutput`，所以 memory 线 12-08 用 Qwen3-32B 的 E2E 不受影响；我方四实例同口径的 **embedding 服务标准**（Qwen3-Embedding-0.6B）在这张镜像上不可用。

`VLLM_PLUGINS=""` 禁用插件后：回落到内置 CUDA 平台，启动即 `ModuleNotFoundError: No module named 'vllm._C_stable_libtorch'`（该 flagos 构建的 vLLM 走 plugin 平台），**不能作为绕法**。

> **补记（2026-12-18，回应总组 12-17 问询）**
> ① 本缺陷与昆仑芯 11-22 登记的 `dev/issues/vllm-plugin-fl-pooling-dispatch`（`worker.py execute_model()` 的 `isinstance` 漏 `AsyncModelRunnerOutput`；当时插件 0.2.0 / vLLM 0.13 的约 L849，本镜像插件 0.3.0rc2.post3 / vLLM 0.24 的 L1031，**同一行语义**）同源；该缺陷的**一行修复已在 `FlagRT/vllm-plugin-FL` 的 `dev-1.0`**（合并 `039fb46`，修复本体 `0c833a4`），但**未提上游、现行发版镜像未重打包** ⇒ 任何厂商/智源按其构建的镜像都不会自带。
> ② **口径更正**：§5 第 3 条里「路线②镜像内 plugin 同为 0.3.0rc2.post3」**不是我们在新底座镜像里亲测**——该版本号引自显存方向 12-08 E2E 的容器内实测记录（`dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1/REPORT.md` 与 `fm-dev-env-ppu/env/image.anchor.yaml`）；我方只对路线①派生镜像 `thead-base-vllm024-test:20261208` 实测过（本报告 §1 的包版本表）。因此「同风险」属引用+推断，构建新底座时应加对照组实测，详 `docs/INQUIRY_REPLY_20261218.md`。
> ③ **复验补齐（2026-12-18 09:30–09:56，PTG_1 · `xliu969`）**：② 的「引用」已用真机实测补上 —— 路线② `…1012` 镜像内 `vllm-plugin-fl 0.3.0rc2.post3`（`importlib.metadata` 直读），其 `/opt/vllm-plugin-FL/vllm_fl/worker/worker.py` 与本派生镜像 **md5 逐字节相同 = `0f2b9650be06f9a75bf0273449516197`**（59766 B、`Oct 12 16:37`），**同为未修**（L1031 `isinstance(output, (ModelRunnerOutput, NoneType)):`、L1034 assert）；并在本派生镜像上做了**一行补丁 A/B**（临时容器内 `sed` L1031 加 `AsyncModelRunnerOutput`，不改镜像）：**未修 `SERVE_STANDARD_FAIL (ready=1 smoke=0)`（`overall: FAIL`）→ 打补丁后 `SERVE_STANDARD_PASS (ready=1 smoke=1)` + `SERVE_LEG_PASS 10/10`（`overall: PASS`）**，其余读数 `维度=1024 范数=1.000000`、同卡跨流 `=3.0`、区分度 `0.3763`（判据 ≥0.10）、超长 400→`L2_PARAM/raise`。报告 `docs/PPU_S09_PLUGIN_FIX_AB_20261218.md`，证据 `probes/retest_20261218_out/`（`MANIFEST.md` + 两臂原始日志 + 探测原文）。

## 4 运行环境适配（已实测并记录）

| 现象 | 根因 | 处置 |
|---|---|---|
| 首次 s07 训练腿 rc=1 | `transformers 5.27` 在 `model.train()` 触发 Hub kernels 拉取：`File reconstruction error: CAS Client Error ... 401 Unauthorized`（`hub_kernels.py:546 → kernels/repo.load`） | 环境变量 **`USE_HUB_KERNELS=0`**（transformers `is_env_variable_true`，默认 YES）⇒ s07 PASS |
| 加 `USE_HUB_KERNELS=0` 后训练腿卡 NCCL | 日志 `bootstrapRoot Listening on socket 192.168.5.117<43671>` / `socketPollConnect: connect returned Connection timed out`；**宿主自身 Python 回连 `192.168.5.117` 也 timeout**（PTG_1 防火墙/策略，PTG_0 不这样） | **`NCCL_SOCKET_IFNAME=lo`** ⇒ 训练腿 PASS |
| s09 首次启动卡 c10d | `distributed_init_method=tcp://192.168.5.117:47827`，`The server socket ... has timed out`（同上的本机自连被阻） | **`VLLM_HOST_IP=127.0.0.1`** ⇒ `ready t=70s`（form）/`45s`（consumer 臂） |
| s07/s09 卡死残留 | 超时打断后 `proto_train_leg` / `vllm serve` 进程仍占卡 | 已全部清理；复核结束 `ppu-smi` 两张卡均回 2 MiB / 0% |

## 5 本轮改动（脚本侧，如实）

1. `PPU/probes/run_acceptance_ppu.sh`：
   - s09 verdict 捕获补 **`SERVE_STANDARD_FAIL`**（此前漏掉 ⇒ 真实失败被印成 `(no-verdict)`）；
   - `overall` 判失败条件补 `$3 ~ /FAIL/`（rc=0 但 verdict=FAIL 不再算过）；
   - s07 训练腿 docker exec 增 `-e USE_HUB_KERNELS=0`（针对 transformers ≥5 的离线机；v2 上 4.x 会忽略该变量）。
   - 校验：`bash -n` 通过；用本次原始 `summary.tsv` 回放 —— 修后 grep 能抓出 `SERVE_STANDARD_FAIL`、新判定 `($2!=0 || $3 ~ /FAIL/)` 计出 1 段失败（旧式只看 rc 得 0 段 ⇒ 即误报来源）。
2. **未改** `serve_standard.sh` / runtime：s09 的阻断点在第三方 plugin 的 WorkerFL；`VLLM_PLUGINS=""` 亦不可行（§3）。`VLLM_HOST_IP` / `NCCL_SOCKET_IFNAME=lo` 属 PTG_1 环境特异，由外传 env 提供，不写入脚本默认。
3. 建议（if 后续把带 vLLM 0.24 的基座定为锚点）：请上游修 `WorkerFL.execute_model` 的 isinstance（纳入 `AsyncModelRunnerOutput`）或换含修复的 `vllm-plugin-FL` 版本；否则 device-context **embedding 服务化判据**在该基座系列上恒 FAIL（路线①派生镜像与路线②镜像内 plugin 同为 0.3.0rc2.post3，需同样处理；⚠️ 路线②版本号原为引用显存方向实测记录（非我方亲测），**2026-12-18 已由我方实测复核：与派生镜像 `worker.py` md5 逐字节相同、同为未修，且同镜像一行补丁 A/B 已把 s09 转绿** —— 见 §3 补记②③）。

## 6 证据目录

`PPU/probes/derived_img20261208_review_20261216_out/`
- `acceptance_ppu/img20261208_20261216_full/`：13 段原始 `summary.tsv`、各 `*.log`/`*.json`、`s09-serve.log`
- `acceptance_ppu/img20261208_20261216/`：首次 s07 HF-401 失败日志、NCCL 挂起日志、`USE_HUB_KERNELS=0`+`lo` 成功日志
- `dc_t3_20261014/img20261208_20261216_full-t3/{form,consumer}/`：服务化 form/消费方 `serve_standard.log`、`vllm_serve.log`（含 500 + AssertionError 栈）
- `dc_t456_20261014/img20261208_20261216_full-t456/`：错误闭环、多流、调度效果
- `try_noplugins/`：`VLLM_PLUGINS=""` 试验（`vllm._C_stable_libtorch` 缺失）
