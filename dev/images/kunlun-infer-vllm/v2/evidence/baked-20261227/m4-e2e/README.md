# M4 · 真实 vLLM 服务端到端（固化物口径）证据

机器 P800-C、xpu-smi 索引 7（PCI `0000:bb:00.0`，宿主设备节点 `/dev/xpu6`）、镜像
`sha256:672ec5d07df4dad70c82a6ef20253d6e7fe75e33dcb641fac35c06c20bffa830`、运行环境
`dev/images/kunlun-infer-vllm/v2/env/v0`、模型 `/data2/xliu969/models/Qwen2.5-1.5B`。

入口为样例自己的单入口 `dev/memory/cases/e2e-vllm-kv-offload-kunlunxin/run.sh`，经
`R=baked` 开关切到固化物口径（不带 `R` 时行为与原先逐字一致，见本目录
`entry-derivation-equivalence.log`）。判据一字未改。

| 文件 | 内容 |
|---|---|
| `entry-derivation.diff` | 派生入口改动全文（改前 / 改后逐行对照） |
| `entry-derivation-equivalence.log` | 不带开关时生成的 compose、env.baseline、`docker compose config` 展开与 `docker exec` argv 四项逐字一致核验（`VERDICT: ALL_IDENTICAL`） |
| `docker-ps-before.txt` · `xpu-smi-before.txt` | 开工时他人容器与八卡占用实测 |
| `device-probe-smi7-dev-xpu6.json` | 用卡前设备探针：只授予 `/dev/xpu6` + `/dev/xpuctrl`，容器内枚举一卡、BF16 置零回读全零 |
| `device-probe-dev-xpu7-smi5.json` | 同一探针误落在 `/dev/xpu7` 的那次读数。该节点在本机对应 xpu-smi 索引 **5**（当时同样空闲），不是索引 7；保留以示节点名与监控索引在本机不等同 |
| `probe-up-strict.log` | 探针阶段 `up.sh --strict` 的镜像核对 |
| `case-evidence-run2/` | 入口自己写出的本轮终态产出（`summary.json` / `occupancy-before|after.txt` / `checkpoints.txt`） |
| `run2-artifacts/` | 该轮临时证据目录的全量留档，含 `vllm.log`、`probe.json`、`response.json`、`imports.json`、`baked-origins.log`、三次 `xpu-smi` 与 `device-mappings-*`、以及入口生成的运行环境 `generated-env/` |
| `case-evidence-run1/` | 首轮产出。三段判据同样全 PASS，但入口在写 `checkpoints.txt` 时因另存落点尚未建目录报 `FileNotFoundError`，`steps.vllm_ready` 被该写盘失败盖成 `ERROR`。已在入口里补建落点后重跑为 run2；首轮读数原样保留，不删不改 |
| `xpu-smi-during-run2.txt` | 本意是运行中采样，实际落在该轮结束之后（卡 7 已回零），**不足以证明运行期占用**；用卡身份由入口按 PCI 地址匹配 + 单卡设备授予自证 |

加载位置断言复用训练腿的 `dev/images/kunlun-operator-runtime/v3/env/v0/baked_origins.py`，
判据代码来自仓内、不随镜像固化。`imports.json` 两个时点（`before_import` 收集前、
`before_checks` 用例执行前）均 `passed: true`、`shadow_paths: []`。目标解释器为 Python 3.10，
没有 `safe_path` 标志位，`safe_path` 如实记 `false`、`safe_path_supported` 记 `false`，
等效收紧由 `no_user_site: true` / `cwd_on_sys_path: false` / `shadow_paths: []` /
`search_path_guarded: true` 四字段在进程内自证。

对照口径：端到端的历史读数是 **2026-12-12 在 P800-D 上、另一张卡**（xpu-smi 索引 6 /
PCI `0000:b6:00.0` / `/dev/xpu5`）取的 ⇒ 本轮在 P800-C 卡 7 跑通**不是同机同卡对照**。
