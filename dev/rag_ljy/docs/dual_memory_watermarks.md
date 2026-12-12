# 两库完整RAG显存水位测试

入口为 `scripts/checks/run_dual_memory_watermarks.sh`。复用已经运行的8088、8089和8090，不重启服务、不改模型配置或85%/75%/5GiB规则。每条请求显式选择Milvus或Elasticsearch，执行向量化、检索、精排和OneRec vLLM生成。

```bash
cd /home/jliu171/runtime-team/dev/rag_ljy
# 只读预检，不发送查询
bash scripts/checks/run_dual_memory_watermarks.sh
# 依次测试Milvus和Elasticsearch，各自覆盖同时、错峰、持续到达
bash scripts/checks/run_dual_memory_watermarks.sh --run
```

单独执行某库或某模式：

```bash
bash scripts/checks/run_dual_memory_watermarks.sh --run --backends milvus
bash scripts/checks/run_dual_memory_watermarks.sh --run --backends elasticsearch --modes burst
```

## 负载与边界

- 只用真实RAG请求制造负载，不额外分配占位显存。输入来自 `experiment_outputs/inputs/request_pressure/queries.jsonl` 的NFCorpus衍生长查询；不是原始50条短查询。构造后的实际输入另存 `inputs.json`。
- 默认按目标查询token数/请求精排batch逐级增加：1024/8、1024/16、2048/16、2112/32、2304/32、3072/32。token数按embedding tokenizer构造，实际精排拼接长度、准入调整后的batch以HTTP记录为准。
- 同时到达：每档4个客户端同时释放发送；错峰：每档4条，间隔0.2秒；持续：每档3秒，间隔0.2秒，最多16条。客户端最多16个在途任务，输出上限256 tokens。通过 `--count`、`--spacing`、`--continuous-seconds`、`--max-load-requests`、`--client-limit` 调整，实际参数保存在manifest中。
- 前一档完成且预算释放后才增加下一档。验收目标die达到85%即停止加压（默认两颗die均为目标），继续用小型完整RAG请求检测拒绝和恢复；每个探测请求只发送一次，不重试503。
- 每个库/模式默认观察窗口180秒，单请求超时180秒，另留180秒等待在途工作释放。窗口不是杀死服务器请求的超时。
- 显存低于5GiB、遥测过期、估算器故障或异常HTTP时停止发送；保留服务和已接收请求，不主动制造OOM。交互终端Ctrl-C停止提交并等待清理，不能保证立即返回。

## 判定与输出

两颗die分别验收，不能互相替代。当前Compose映射为物理NPU0：die1向量化/精排，die0生成；脚本读取部署环境中的映射。每颗die均须具有：

1. 实测占用达到85%。
2. 服务端该die准入快照证明高水位导致HTTP503，并带Retry-After。
3. 随后回落到75%～85%仍有该die压力503。
4. 再降至不高于75%后完整生成请求成功。
5. 高水位前已接收的请求在压力期间继续完成生成。

默认要求两库三模式、两颗die全部满足才报告总结果 `passed`。可用 `--target-stages generation` 或 `--target-stages embedding_rerank` 限定专项验收范围；仍记录两颗die的全部读数及独立结果，单阶段通过不能表述为双die通过。未达到阈值或证据缺失为 `incomplete`（退出码2）；异常或安全检查失败为 `failed`（退出码1）。预算不足的503单独统计，不算高水位拒绝。

OneRec的KV池按启动时的显存比例预分配，增加请求可能只复用现有KV池。生成专项允许事先调整 `RAG_GENERATION_MEMORY_FRACTION`，并用 `RAG_GENERATION_SLEEP_MODE=1` 启用空闲压力释放：高水位暂停后，等待已接收RAG请求排空，再由vLLM sleep level 1将权重移至CPU并释放KV显存；后续已通过准入的生成请求先wake_up再生成。测试期间不改变比例、不重启进程。

这种压力必须明确归因于**提高后的真实模型/KV预分配＋请求计算**，不能表述为查询自身增长到85%。睡眠释放也不能表述为KV池随每个请求自然缩小。低水位恢复以服务端准入时实测值和随后完整HTTP200为证据；新请求唤醒后显存可以再次升高。固定池未达到阈值时仍报告 `threshold_not_reached`。

生成专项命令（事先启动启用睡眠的高预分配配置；实际配置由manifest记录）：

```bash
bash scripts/checks/run_dual_memory_watermarks.sh --run --target-stages generation \
  --profiles 3072:1 --count 4 --max-new-tokens 1024 \
  --trial-seconds 300 --request-timeout 300 --drain-timeout 300 \
  --continuous-seconds 10 --spacing 0.5 --max-load-requests 20 \
  --inputs experiment_outputs/inputs/generation_pressure_20261125/queries.jsonl
```

在同一部署配置下单独验证向量化/精排die（仍执行完整生成链路）：

```bash
bash scripts/checks/run_dual_memory_watermarks.sh --run --target-stages embedding_rerank \
  --profiles 1024:32,2112:32,2304:32 --count 2 --max-new-tokens 16 \
  --continuous-seconds 10 --spacing 0.5 --max-load-requests 20 \
  --trial-seconds 300 --request-timeout 300 --drain-timeout 300
```

两项依次运行，不要同时启动。每档、每轮开始前等待在途请求、预算及两颗die的压力暂停解除；等待有超时，失败不会强制清除暂停状态。

输出位置：

`/home/jliu171/jliu171_data/hetero_data/rag/experiments/checks/dual_memory_watermarks/<UTC时间>/`

容器内对应 `experiment_outputs/checks/dual_memory_watermarks/<UTC时间>/`。

- `manifest.json`：命令、配置、初始健康状态、软件及模型信息、输入SHA。
- `source/`、`inputs.json`：执行代码快照与实际输入。
- `<数据库>/<模式>/events.jsonl`：实际显存采样、请求内容、HTTP/响应头、准入快照、结果及停止原因。
- `<数据库>/<模式>/summary.json`：每颗die的独立证据及结果。
- `summary.json`：整个验收矩阵。

请求到达模式、实测显存占用分别记录；本脚本不测NPU计算利用率，不把请求数或显存比例当作计算利用率。当前状态见[status.md](../status.md)。
