# 证据索引 · 派生快照 `thead-base-vllm024-test:20261208` 复核（2026-12-16）

> 机器：`PTG_1`（`192.168.5.117`，宿主 `hostname=localhost.localdomain`）｜容器：`ppu1-dc-review`（= 派生镜像本身，`--network host`）
> 入口：`PPU/probes/run_acceptance_ppu.sh`，`RUNID=img20261208_20261216_full`｜报告：`PPU/docs/PPU_DERIVED_IMG_VLLM024_REVIEW_20261216.md`
> ⚠️ 本目录只读复核产物；**镜像未 commit、未打 tag、未入 `dev/images/`、未改 `stack.lock`**

## 目录

| 路径 | 内容 |
|---|---|
| `acceptance_ppu/img20261208_20261216_full/` | **正式一轮** 13 段：`summary.tsv`、各段 `*.log` / `*.json`（`s09-serve.log` 含 `[verdict] SERVE_STANDARD_FAIL (ready=1 smoke=0)`） |
| `acceptance_ppu/img20261208_20261216/` | 首次调试轮：s07 `transformers 5.27` HF Hub kernels `401 Unauthorized` 失败日志、加 `USE_HUB_KERNELS=0` 后 NCCL 自连超时日志、`USE_HUB_KERNELS=0` + `NCCL_SOCKET_IFNAME=lo` 成功日志 |
| `dc_t3_20261014/img20261208_20261216_full-t3/{form,consumer}/` | s09 委派证据：`serve_standard.log`（HTTP 500 + `AssertionError` 栈，`/opt/vllm-plugin-FL/vllm_fl/worker/worker.py:1034`）、`vllm_serve.log` |
| `dc_t456_20261014/img20261208_20261216_full-t456/` | s10：错误闭环（5/0/0）、多流语义 8/8 全量、调度效果（`effect_observed=False` 如实） |
| `try_noplugins/` | `VLLM_PLUGINS=""` 试验：回落内置 CUDA 平台 → `No module named 'vllm._C_stable_libtorch'`（⇒ 不可作绕法） |

## 判据结论（逐字，见 `summary.tsv`）

| 段 | rc | verdict |
|---|---|---|
| s01 离线 | 0 | `PASS`（118/0/1） |
| s02 对称性 | 0 | `PASS`（7/0） |
| s03 smoke | 0 | `PASS`（46/0） |
| s04 conformance 13 | 0 | `CONFORMANCE_PASS`（13/13） |
| s05 conformance 推理 6 | 0 | `CONFORMANCE_PASS`（6/6） |
| s06 契约不变式 | 0 | `CONTRACT_INVARIANTS_PASS`（4/4） |
| s07 训练腿 2 卡 50 步 | 0 | `TRAIN_LEG_PASS 6/6`（loss 15.4498→11.1530） |
| s08 推理腿 | 0 | `INFER_LEG_PASS`（13/13，区分度 0.6389） |
| **s09 服务化 embed + 消费方** | 0（⚠️委派脚本恒 0） | ❌ `SERVE_STANDARD_FAIL (ready=1 smoke=0)` |
| s10 错误闭环 + 多流 + 调度效果 | 0 | `ERROR_RECOVERY_LOOP_PASS` · `STREAM_SEMANTICS_PASS 8/8` · `STREAM_PRIORITY_SCHED_EFFECT_PASS` |
| s11 图捕获 | 0 | `GRAPH_CAPTURE_PASS`（4/4） |
| s12 流配额 | 0 | `STREAM_QUOTA_PASS`（3/3） |
| s13 职责响应审计 | 0 | `DUTY_RESPONSE_PASS`（OK 73 / FAIL 0 / SKIP 5） |

⚠️ 该轮 `summary.tsv` 里 s09 记的是 `(no-verdict)`：当日脚本的 s09 verdict grep 未含 `SERVE_STANDARD_FAIL`、`overall` 只判 rc ⇒ 打印了假的 `overall: PASS`。已在 `PPU/probes/run_acceptance_ppu.sh` 修正（后记）。
