# MLU590 收口轮证据清单（2026-12-17，第三十七轮）

> 报告：`../../docs/MLU590_CLOSEOUT_20261217.md`
> 入口：`../run_mlu590_closeout_20261217.sh`（宿主 `Mlu-1` 跑，`RUNID=close1217`）
> 机器/容器：`tza-0a06-ai01-em9` · `dc-mlu590-hliu553`（运行时）/ `dc-mlu590-vllm-hliu553`（服务化）
> 选卡：`MLU_VISIBLE_DEVICES=6,7`（`s07b`/`l1`）· `6`（`sv1`/`sv2`）
> 原始位置（宿主）：`/srv/hliu553/dc_closeout_20261217_out/run_close1217/`（`rsync -a` 回本目录）
> 结论：**4 段 rc=0 全 PASS** —— `s07b STREAM_SEMANTICS_PASS`（S13 `[2.0, 3.0]` 首次真跑）· `l1 LEGPARITY_PASS` 9/0 · `sv1 SERVE_STANDARD_PASS (ready=1 smoke=1)` · `sv2 SERVE_LEG_PASS | 10/10`

| 路径 | 段 | 说明 |
|---|---|---|
| `summary.tsv` | all | 4 段 `step / rc / verdict` 汇总表 |
| `k0_md5.txt` | `k0` | 8 个被测/驱动文件的容器内 md5（与仓库 HEAD 逐个一致，见报告 §3） |
| `s07b_stream_semantics_2card.log` | `s07b` | 双可见卡流语义全量输出（`devices=2`；S1–S13，`S13=[2.0, 3.0]`） |
| `s07b/stream_semantics_full_result.json` | `s07b` | 同上的结构化结果（`verdict=STREAM_SEMANTICS_PASS`, `8/8`） |
| `l1_legparity.log` | `l1` | 两腿段完整控制台（`P1`–`P4` 逐判据 + `VERDICT: LEGPARITY_PASS` + `9 通过 / 0 失败` + `\|Δloss\|=0.000000`） |
| `l1_legparity_run/s1_offline.log` | `l1` | P1 离线口径自检（含 AST 同源守卫）：`23 通过 / 0 失败 / 0 跳过` |
| `l1_legparity_run/s2_infer_hub.log` | `l1` | 推理腿 × 合成 HF 缓存根：`INFER_LEG_PASS 13/13`（41.83 句/s、p50 71.75 ms、0.6391） |
| `l1_legparity_run/infer_hub.json` | `l1` | 同上结构化结果 |
| `l1_legparity_run/s3_train_hub.log` | `l1` | 训练腿 50 步 × 合成 HF 缓存根：`TRAIN_LEG_PASS 6/6`（loss 15.4498→11.1479、3084.0/3083.9 tok/s） |
| `l1_legparity_run/s4_infer_plain.log` | `l1` | 推理腿 × 普通模型目录：`INFER_LEG_PASS 13/13`（41.31 句/s、p50 71.22 ms、0.6391） |
| `l1_legparity_run/infer_plain.json` | `l1` | 同上结构化结果 |
| `l1_legparity_run/s5_train_plain.log` | `l1` | 训练腿 50 步 × 普通模型目录：`TRAIN_LEG_PASS 6/6`（loss 同、3086.5/3089.7 tok/s） |
| `l1_legparity_run/train_leg_result_rank0.json` | `l1` | 训练腿 rank0 结果（最近一次：普通目录臂；P2-b 的缓存根臂同文件被覆盖，见日志 s3/s5） |
| `l1_legparity_run/train_leg_result_rank1.json` | `l1` | 同上 rank1 |
| `sv1/serve_standard.log` | `sv1` | 服务标品完整日志（`ready t=175s`、冒烟 38 s、`SERVE_STANDARD_PASS (ready=1 smoke=1)`） |
| `sv1/vllm_serve.log` | `sv1` | vLLM 服务端日志 |
| `sv1/serve_standard.pid` | `sv1` | pid 记录（`STOP_AFTER=1` 用后即停） |
| `sv2/serve_standard.log` | `sv2` | 服务（`STOP_AFTER=0`）启动日志（ready t=175 s、冒烟 37 s） |
| `sv2/vllm_serve.log` | `sv2` | 该次服务端日志 |
| `sv2/serve_standard.pid` | `sv2` | pid 记录（脚本收尾时按 `VLLM::` 前缀清理） |
| `sv2_consumer_warm.log` | `sv2` | 消费方预热轮（丢弃）：`SERVE_LEG_PASS \| 10/10`（吞吐 0.10 句/s 含首请求编译 74.6 s ⇒ 不作数） |
| `sv2/consumer_warm.json` | `sv2` | 预热轮结构化结果 |
| `sv2_consumer.log` | `sv2` | 消费方计时轮：`SERVE_LEG_PASS \| 10/10`（4.58 句/s、p50 652.0 ms、max 671.1 ms、区分度 0.4091、错误注入 L2_PARAM/raise） |
| `sv2/consumer_measured.json` | `sv2` | 计时轮结构化结果 |
