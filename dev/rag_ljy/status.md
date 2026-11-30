# RAG 当前状态

更新日期：2026-11-27（北京时间）。默认配置：Milvus/Elasticsearch请求级选择＋双die OneRec vLLM完整RAG链路，默认Elasticsearch。
容器`rag-ljy-vllm-910c`已应用统一启动入口，8088/8089/8090均已接入；主容器当前保持停止。
BGE-M3作为可选向量化组件，已通过独立容器和独立索引验证，不替换默认Qwen配置。

本文件只记录当前能力、运行规则、有效验证结果与待完成事项，固定保留在`dev/rag_ljy/status.md`。

## 当前运行规则与配置（2026-11-25核对代码及在线 `/health`）

以下为2026-11-25在线验证过的默认Qwen部署配置；规则实现状态和真实实验验证范围分别说明。

### 1. 工作流、模型与设备

| 服务/阶段 | 当前实现与位置 | 运行关系 |
| --- | --- | --- |
| RAG入口 | 8088，同时接入Milvus和Elasticsearch | 接收请求、显存准入、逐阶段调度、组织结果 |
| 向量化 | Qwen3-Embedding-0.6B，vLLM，8089，物理NPU0/die1 | RAG通过HTTP调用 |
| 检索 | Milvus/Elasticsearch，CPU检索 | 使用既有NFCorpus索引，不是NPU加速数据库检索 |
| 精排 | Qwen3-Reranker-0.6B，Transformers，die1 | 保持本地模型初始化/执行线程 |
| 生成 | OneRec-8B，vLLM，8090，物理NPU0/die0 | 8088通过HTTP传入实际构造的提示词token IDs |

每条请求通过`retrieval_backend: "milvus"`或`"elasticsearch"`选择数据库，两类请求可以在同一个8088服务中并发。
未指定字段时使用默认库（当前Elasticsearch，启动配置`RAG_WORKFLOW_BACKEND`只决定默认值）。
两个数据库客户端常驻，共享一套embedding、精排、生成模型和阶段队列；不会为每个数据库重复加载模型。
选择保存在请求上下文，不修改共享默认库，不自动切库或合并两库结果。
响应头`X-Retrieval-Backend`及生成响应`retrieval_backend`标明实际选择；非法或未启用的后端返回422。
启动时核对两个数据库连接和索引；`/health.retrieval_backends`列出已启用后端，`retrieval_backend`表示默认库。

完整生成请求顺序是向量化→检索→精排→生成；不同请求按各自依赖独立推进。
`generate=true`执行生成，未指定时保留原检索/精排返回格式；不是所有请求都强制生成。
当前统一启动明确选择vLLM生成，不加载旧Transformers OneRec，也不自动回退到旧后端。
各设备进程内都可称`npu:0`，但物理映射分别为die1和die0；**两颗die的容量和预算不能相加使用**。

### 2. 显存高低水位：85%暂停、75%恢复

唯一准入显存来源是`device-context.runtime.memory_stats()`，两颗die分别采样、分别保持压力暂停状态。
使用`used = max(used_mb, total_mb - free_mb)`处理读数舍入差异；比例为`used / total_mb`。

| 条件 | 行为 |
| --- | --- |
| 某颗所需die实测占用 **≥85%** | 进入压力暂停，拒绝依赖该die的新请求 |
| 已暂停，占用仍 **>75%**（包括75%～85%之间） | 保持暂停，不因刚降到85%以下就恢复 |
| 已暂停，占用降至 **≤75%** | 解除该die的压力暂停；仍需通过余量、遥测及预算检查才能接收 |
| 从未触发高水位，占用处于75%～85%之间 | 不因这个区间本身暂停，继续按其他条件判断 |

**软件预留预算不计入85%/75%水位判定**，它只影响可用余量检查。
有生成的RAG请求必须同时通过die1与die0检查；不执行生成的请求只依赖die1。
每次采样也更新暂停状态，不要求刚好有请求到达才能记录高水位。
已接收请求不因后续水位升高被取消，继续按阶段执行。

### 3. 5GiB余量与请求预算

| 设备 | 新请求的入口条件 | 预算归属 |
| --- | --- | --- |
| die1：向量化/精排 | `实测空闲 − 未释放预留 − 新请求估算 ≥5120MiB` | 根据查询token、模型形状/精度、精排批量及执行配置动态估算 |
| die0：vLLM生成 | `实测空闲 ≥5120MiB`，同时通过水位和遥测检查 | **生成请求预留为0**，生成并发与KV池由vLLM管理 |

生成入口不附加每请求显存预留；die1的向量化/精排仍使用动态预算。
`generation.reserved_mib=0`表示“不在RAG入口预留生成预算”，不表示生成不消耗显存。
权重、引擎常驻KV池和已保留的设备内存已体现在实测占用中，不按每条请求重复预留。
vLLM显存目标比例0.84是引擎分配配置，**不是85%高水位、计算利用率或硬显存上限**。

当die1预算不够时，可将精排执行批量逐步减小后重新估算；仍处理全部候选，不通过丢弃候选绕过预算。
本地精排执行前继续按实际形状检查，并保留估算异常/低估后的停止新准入机制；动态估算仍标记未完全校准。
die1预算随已接收请求持有至整个请求完成（包括等待远端生成）；完成后还需有效采样**开始时间晚于完成时间**，
才释放待回收预算，防止重复花费旧读数中的空闲显存。
已验证的空闲缓存抵扣仅用于无其他在途/待释放预算时；缓存释放导致实测占用下降时，抵扣额会相应转回预留，避免重复使用。

### 4. 遥测、拒绝与请求生命周期

- 当前采样间隔配置为 **0.01秒（10ms）**，两颗die各有独立采样进程；实际采样频率还受读取耗时影响。
- 最大可接受采样年龄为 **3秒**。读数过期、缺失、无效或估算器故障时，拒绝依赖它的新请求，不沿用旧值放行。
- 统计单位为MiB；当前底层scope仍是`backend_reported_unverified`，运行配置显式允许该scope，物理die映射另行核对。
- 准入拒绝返回 **HTTP503＋`Retry-After: 1`**，记录原因及相关设备/阶段；不会自动重新放回内部队列。
- 客户端断开不取消已经接收的任务；队列和预算继续持有到工作完成。异常会结束该任务并走预算释放流程。
- 生成后端调用失败返回503并记录，不重试、不伪造回答、不自动切回Transformers。
- 请求数量、显存占用和NPU计算利用率是不同指标；本轮50条实验记录了前两者，未测计算利用率。

### 5. 高／中／低优先级与等待老化

| 项目 | 当前规则 |
| --- | --- |
| 请求字段 | `priority: "high" / "normal" / "low"`，调用方指定 |
| 默认/非法值 | 未指定为`normal`；非法值HTTP422 |
| 传播范围 | 同一请求的原始等级传到向量化、检索、精排、生成四个阶段 |
| 出队选择 | 每次出队重新计算有效等级；高等级优先，同级按进入**该阶段队列**的顺序FIFO |
| 插队范围 | 高等级可以超越队列中较早的低等级任务；不打断正在执行或已派发的工作 |
| 老化间隔 | 默认 **30秒升一级**，由`--priority-aging-seconds`配置，不是实测确定的最优值 |
| 老化结果 | low等待30秒→normal，60秒→high；normal等待30秒→high；最高high |
| 计时起点 | 实际获得队列槽位时开始；等待空槽位的时间不计入本阶段老化 |
| 下一阶段 | 按请求原始等级重新进入新队列，等待时间重新计算，提升不永久写回请求 |

30秒是等级提升间隔，不是响应时限或开始执行保证。高优先级无需先等待30秒才能优先出队。
这是RAG各阶段队列的策略，不是跨阶段的全局顺序，也不保证高优先级请求最终最早返回；
vLLM内部批处理/执行仍由vLLM调度。**所有优先级使用相同的显存检查，高优先级不能绕过准入。**

### 6. 队列容量与并发配置

| 阶段 | 等待槽位 | 工作线程/消费者数 |
| --- | --- | --- |
| 向量化 | 8 | 8 |
| 检索 | 8 | 4 |
| 精排 | 8 | 1 |
| 生成HTTP调用 | 8 | 4 |

`max_inflight=0`表示关闭全局请求数量上限；**不是API最多8条请求**。
队列的8是该阶段等待槽位，不包含已经出队执行的任务。已接收请求遇到满队列会等待空位，不丢弃、不驱逐已有任务；
等待空槽位保留原有背压顺序，高优先级进入队列后才参与优先排序。
生成HTTP线程与本地精排线程分离，远端生成等待不占用精排模型执行线程。
API允许的精排批量上限32，请求默认批量4；批量是一次模型执行处理的样本数，不是RAG请求数量。

### 7. 模型执行与输入输出限制

| 配置 | embedding vLLM | OneRec vLLM |
| --- | --- | --- |
| 精度/执行方式 | BF16、eager | BF16、eager |
| 引擎显存目标比例 | 0.15 | 0.84 |
| 最大模型序列长度 | 8192 | 5120（输入＋输出） |
| 引擎活跃序列配置 | 8 | 4 |
| prefix caching | 关闭 | 关闭 |
| chunked prefill | 关闭 | 开启，批处理token上限4096 |

RAG生成输入上限4096 tokens（含系统提示、查询、来源上下文），服务输出上限1024；请求默认输出上限256。
引擎的4条活跃序列和RAG生成队列4个消费者是两项配置，不是4条请求的全局准入上限。
提示词保留查询，按上下文预算截取来源并返回截断标记；向vLLM传入最终token IDs，避免再次套模板。
生成调用使用`temperature=0`，模板关闭thinking；返回原始模型回答、来源、token用量及结束原因。
达到输出上限会标记`finish_reason=length`，HTTP200不等于回答未截断或事实质量已验收。

### 8. 启动、观察与验证口径

`start_vllm_workflow.py`是已应用的容器入口：顺序就绪检查OneRec8090、embedding8089、RAG8088，
复用已有服务时核对模型/设备；新启动服务由统一进程管理。容器启动后看到`WORKFLOW=ready`可执行测试。
数据库须已启动；该入口不会重建数据库。退出先停止接收并等待API排空，再停止自身启动的模型进程，
超出停机等待期限会终止进程；不是无限等待。Compose的restart仍为no，不表示宿主机开机自动启动。

`/health`提供`scheduling`、`stage_queues`、`device_memory_by_stage`、`memory_admission_by_stage`；
生成响应的`scheduling.stages`保留原始/有效等级、出队时间、等待时长、候选数和超越数量，日志也记录dispatch事件。
生成设备控制器仅做准入条件检查，不建立请求预留，其accepted/rejected字段不是vLLM实际完成数；
请求执行结果以HTTP记录和模型响应为准。

已验证：两库各50条真实RAG生成、生成优先级与等待老化，以及当前0.84预分配配置下双die各自两库三模式的真实85%/75%验收。
未完成：回答质量评估、动态显存估算充分校准；Milvus嵌入etcd启动参数目前仍保存在现有容器可写层。
具体数值和证据见两库50条及混合并发结果，不能用低占用成功请求替代高水位验收。

## Elasticsearch固定50条验证：通过（2026-11-18，北京时间16:34～16:37）

用户执行`run_priority_generation_50.sh --run`，结果位于
`benchmarks/priority_generation_50/elasticsearch/20261118T083441.833295Z`。
原固定50个ID与文本逐条核对一致，输入SHA256为
`9b0a898ba4e50ccf0081591ba4a2a1ddccc960c112582692a52e90aca09e7429`。
**50/50 HTTP200且生成后端全部vLLM，0个503、0错误、0自动重试；实际在途峰值4。**
生成预留全部0；入口embedding/精排预算1539～3540MiB。

总请求跨度约161.24秒；请求平均9.278秒、P95 17.580秒。
200条阶段出队记录中，14次出队超越较早的低有效等级任务，累计16个超越关系
（embedding 5、retrieval 1、rerank 10）。生成阶段未观测插队；老化提升未观测。
因此已获得真实NPU完整链路及部分阶段优先排序证据，不能称为所有阶段/老化验收全部通过。

794个双die显存样本：die7峰值21.142%、最低空闲49,482MiB；
die6峰值57.093%、最低空闲26,920MiB。无遥测错误，结束两颗die准入ready、在途0、预算0、估算fault为空。
未达到85%，此次不作为双die高低水位压力验收。生成内容有14条达到256-token输出上限，1条与查询相同，
工作流成功不代表回答质量已通过评估。

[完整结果](experiment_outputs/benchmarks/priority_generation_50/elasticsearch/20261118T083441.833295Z/summary.json) ·
[可读生成回答](experiment_outputs/benchmarks/priority_generation_50/elasticsearch/20261118T083441.833295Z/generated_responses.txt)。

## 双库混合并发验证

同一个8088服务同时运行4条完整RAG请求，2条指定Elasticsearch、2条指定Milvus，4/4成功生成。
实际在途峰值4；每条HTTP响应头和生成响应后端均与请求选择一致，生成预留0，无遥测错误。
[混合并发结果](experiment_outputs/checks/vllm_rag_live/20261118T091000.416689Z/summary.json)。
两库50条入口的只读预检均已通过；按请求选库无需重启或重建容器。

## 验证范围与待完成事项

| 项目 | 当前状态 |
| --- | --- |
| Elasticsearch固定50条完整RAG | 已通过：50/50生成成功、4并发、0个503，详见上节 |
| 优先级调度 | 已实现；向量化、检索、精排取得真实优先出队证据；生成阶段优先出队及真实老化提升已在2026-11-25专项中取得证据，见末节 |
| 双die显存准入 | 已实现；高低水位、余量、过期采样及在途完成有模拟回归覆盖；die1向量化/精排已通过两库三模式真实85%/75%验收；die0生成未达85% |
| 完整回归 | 308项通过，实际执行于2026-11-18；包含双库并发路由、结果隔离、共享模型及50条后端核验 |
| Milvus＋当前vLLM完整工作流 | 50/50完整生成通过、0个503；同端口两库混合4并发实测通过 |
| 回答质量与输出完整性 | 待评估；本次14条达到输出上限、1条复述查询，HTTP成功不代表质量通过 |
| 动态显存估算校准 | 向量化/精排估算仍标记`analytical_uncalibrated`，需要扩大实际输入与批量验证范围 |
| 通用可组合工作流 | 待开发；当前为固定依赖链路＋可选生成阶段 |

验证证据：[完整回归](experiment_outputs/checks/dual_backend/20261118T090656Z/regression.log)、
[双die部署核验](experiment_outputs/runtime/vllm_workflow/20261118T083014.398829Z/verified_dual_die_health.json)。

## 启动、测试与数据位置

容器停止后启动完整工作流：

```bash
docker start rag-ljy-vllm-910c
docker logs -f rag-ljy-vllm-910c
```

看到`WORKFLOW=ready`后运行原50条查询，按请求选择数据库，无需重启：

```bash
cd /home/jliu171/runtime-team/dev/rag_ljy
bash scripts/checks/run_priority_generation_50.sh --backend elasticsearch --run
# 或选择Milvus
bash scripts/checks/run_priority_generation_50.sh --backend milvus --run
```

该脚本使用原始50条查询，默认4并发、输出上限256 tokens，高/中/低优先级分别16/17/17条；
每条只提交一次，503不自动重试。生成覆盖、优先出队和老化观测分别报告。
测试入口核对实际后端为vLLM，以及两颗die的独立遥测与准入配置。

| 内容 | 位置 |
| --- | --- |
| 固定50条查询 | `data/queries/nfcorpus-50.jsonl` |
| 模型宿主机目录 | `/home/jliu171/jliu171_data/models/OneRec-8B` |
| 模型容器目录 | `/mnt/onerec/OneRec-8B`（只读） |
| 实验根目录 | `/home/jliu171/jliu171_data/hetero_data/rag/experiments/`；仓库`experiment_outputs`指向此目录 |
| 50条测试输出 | `experiment_outputs/benchmarks/priority_generation_50/<backend>/<UTC时间>/` |
| 可读回答 | 对应运行目录的`generated_responses.txt` |
| 输入、HTTP结果、显存及汇总 | `queries.jsonl`、`requests.jsonl`、`memory.jsonl`、`summary.json` |
| 运行日志 | `experiment_outputs/runtime/vllm_workflow/<UTC时间>/` |
| 统一启动代码 | `scripts/runtime/start_vllm_workflow.py` |
| Compose配置 | `docker_compose/compose.onerec.yml` |

当前统一入口管理服务生命周期；冷启动压力实验需要适配该入口，不能直接套用独立API重启方式。


## Milvus固定50条验证

实际执行于2026-11-18，结果为50/50完整生成成功、0个503、0错误。
平均响应9.533秒、P95 14.874秒；逐请求复核200条阶段出队记录，原始等级传递无不一致。
23次优先出队各超越1个更早的低有效等级任务：向量化7次、检索2次、精排14次；生成阶段未观测超越。
最长阶段排队约2.758秒，未达到30秒老化间隔，因此本轮没有验证真实老化提升。
19条回答达到256-token输出上限，1条复述查询，生成成功不代表回答质量验收通过。
[结果](experiment_outputs/benchmarks/priority_generation_50/milvus/20261118T090101.236292Z/summary.json) ·
[可读回答](experiment_outputs/benchmarks/priority_generation_50/milvus/20261118T090101.236292Z/generated_responses.txt)。
两库各自50条通过与混合并发验证是不同范围；不据此宣称双die85%压力验收通过。

## 两库完整链路水位验收脚本

已准备 `scripts/checks/run_dual_memory_watermarks.sh`，对Milvus、Elasticsearch依次执行同时、错峰、持续3种请求到达模式。
按查询长度、精排batch及生成引擎预分配配置制造实际压力，两颗die分别验收85%拒绝、75%～85%滞回及不高于75%后恢复；预算拒绝不计作高水位证据。当前物理映射为die1/die0。
脚本保留当前85%/75%/5GiB规则、生成零入口预留及运行中的模型，不重启或额外分配占位显存。
脚本相关34项测试及只读预检通过。2026-11-18真实压力运行已结束，总结果 **incomplete**：两库各执行同时、错峰、持续3种模式，共276条请求，57条完整生成成功、219条因 `request_budget` 返回503，无运行错误。
该次Milvus三模式合计30条成功、108条预算拒绝；Elasticsearch合计27条成功、111条预算拒绝。die7实测峰值73.915%，die6峰值57.601%，六轮均未达到85%，该次未取得真实高水位拒绝、滞回和低水位恢复证据。预算503不能替代高水位503。
运行后服务ready、在途请求0、两颗die预留均为0，遥测有效。
[本轮验收结果](experiment_outputs/checks/dual_memory_watermarks/20261118T103814.960230Z/summary.json)。
OneRec预分配KV池可能使生成die无法达到85%，未达阈值必须报告未完成。

```bash
bash scripts/checks/run_dual_memory_watermarks.sh --run
```

输出：`experiment_outputs/checks/dual_memory_watermarks/<UTC时间>/`，包含两库三模式、两颗die的独立结果、请求与显存时间线、配置、模型信息及代码快照。
参数、判定和命令见[双库显存水位测试说明](docs/dual_memory_watermarks.md)。

## NPU0生成优先级与老化真机验收

2026-11-25在物理NPU0完成专项，OneRec使用die0，向量化/精排使用die1。
Compose默认映射已更新，支持通过`RAG_WORKFLOW_GENERATION_DIE`和`RAG_WORKFLOW_EMBEDDING_DIE`配置物理die；
运行镜像为`rag-ljy-runtime:before-npu0-20261125`，保留既有依赖。设备映射与生成相关30项回归通过。

测试输入为要求详细长回答的真实健康主题查询，实际检索NFCorpus并执行精排、OneRec生成。
请求输出上限1024 tokens，检索20、粗排20、精排返回3、精排batch1；生成消费者4、队列8、老化30秒。
先提交4条高优先级请求占用生成消费者，再提交8条低优先级请求；观察实际生成排队后提交4条高和4条中优先级请求。

| 数据库 | 请求数 | 完整生成 | 预算503 | 生成优先出队 | 生成老化提升 | 最长生成排队 |
| --- | --- | --- | --- | --- | --- | --- |
| Elasticsearch | 20 | 18 | 2 | 4次 | 10次 | 87.631秒 |
| Milvus | 20 | 18 | 2 | 4次 | 10次 | 88.534秒 |

每库4次高优先级出队各超越3个更早入队的低有效等级任务。
每库8条low和2条normal发生老化提升，出队有效等级均符合`max(0, 原等级数值-floor(阶段排队秒数/30))`，high数值为0。
low实际等待超过60秒后升为high，normal等待超过30秒后升为high。
逐条核对已接收请求全部完成、503均为预算原因且带Retry-After，结束在途0、两颗die预算0。
本专项完成生成优先出队与真实等待老化验收；高低水位验收范围见下文。

Elasticsearch的`summary.json`已按调度专项验收条件修正为passed，与`priority_acceptance_review.json`一致。
验收要求实际优先出队、符合30秒规则的老化提升、所有已接收请求完成，以及预算拒绝带Retry-After。
首版附加的20条全部HTTP成功条件已去除；旧汇总备份为`summary.before_correction.json`，逐请求原始记录保留。
复核脚本`review.py`、原始请求、显存时间线、运行配置及可读生成输出均保存在同目录。

- [Elasticsearch调度验收证据](experiment_outputs/checks/priority_generation_contention/elasticsearch/20261125T075919.223450Z/priority_acceptance_review.json)
- [Milvus调度验收证据](experiment_outputs/checks/priority_generation_contention/milvus/20261125T080258.850247Z/priority_acceptance_review.json)

复现命令（两次依次运行）：

```bash
docker exec -w /workspace/dev/rag_ljy rag-ljy-vllm-910c .venv/bin/python -u scripts/checks/check_priority_generation_contention.py --backend elasticsearch --run
docker exec -w /workspace/dev/rag_ljy rag-ljy-vllm-910c .venv/bin/python -u scripts/checks/check_priority_generation_contention.py --backend milvus --run
```

Milvus当前启动配置：容器内`/milvus/configs/embedEtcd.yaml`追加`heartbeat-interval: 1`及`election-timeout: 5`（毫秒），
用于绕开单节点恢复时首次会话注册遇到`etcdserver: leader changed`的启动竞态。该配置保存在现有容器可写层，
重新创建数据库容器时须单独处理。原配置备份位于宿主机`/tmp/rag-embedEtcd.yaml`。
CPU可见范围恢复为0-639。现有集合`nfcorpus_chunks_v1`保持6543条分块，数据库未重建。

原始50条的16并发、1024-token输出试跑为37条完成、13条预算拒绝，未观测老化，结果为incomplete；
该轮与上述生成专项分别保留：[试跑结果](experiment_outputs/benchmarks/priority_generation_50/elasticsearch/20261125T075649.796301Z/summary.json)。


## die1真实高低水位验收（OneRec 0.55配置）

2026-11-25，物理NPU0/die1向量化与精排在完整OneRec RAG链路中，通过Milvus、Elasticsearch两库的同时、错峰和持续到达验收。
压力由真实查询和精排计算产生，先执行目标查询长度1024-token、请求精排batch32，再执行2112-token、batch32。
输出上限16 tokens；实际输入、执行批量调整及完整响应保存在events.jsonl。阈值85%/75%、5GiB余量和动态预算保持启用。
同时到达2条，错峰2条间隔0.2秒。持续到达另行使用每0.5秒一条、每档最多10秒的负载，观测高水位后停止加压并探测恢复。

| 数据库 | 同时峰值 | 错峰峰值 | 持续峰值 | die1验收 |
| --- | --- | --- | --- | --- |
| Milvus | 85.646% | 85.665% | 85.646% | 三模式通过 |
| Elasticsearch | 85.665% | 85.646% | 85.665% | 三模式通过 |

每轮均取得高水位memory_pressure 503、随后75%～85%区间继续memory_pressure 503、低水位恢复后完整生成HTTP200，
并验证高水位前已接收请求继续完成。中间区间拒绝的实测占用为78.834%～83.137%。
该批运行同时要求die0通过，因此其双die汇总保留为incomplete；其中embedding_rerank独立判定全部passed。

- [同时及错峰证据](experiment_outputs/checks/dual_memory_watermarks/20261125T083659.759924Z/summary.json)
- [持续到达10秒负载证据](experiment_outputs/checks/dual_memory_watermarks/20261125T083844.268365Z/summary.json)
- [首次die1达到86.733%的试验](experiment_outputs/checks/dual_memory_watermarks/20261125T083611.456221Z/summary.json)

水位脚本已按部署环境读取die映射，相关31项测试通过。
此前0.55配置启动日志记录KV池17.45GiB、126976-token容量。
追加的合成3072-token查询、1024-token输出、8并发测试用于核对生成端的显存变化，输入位于
`experiment_outputs/inputs/generation_pressure_20261125/queries.jsonl`。该0.55配置试验未达到85%。
该0.55配置试验峰值57.431%，保留为未达到阈值的证据；当前已改为下述0.84配置。

## 生成显存预分配与释放恢复

当前OneRec vLLM预分配目标比例0.84，启用sleep mode，Ascend `weight_nz_mode=0`。
Compose默认值为`RAG_GENERATION_MEMORY_FRACTION=0.84`、`RAG_GENERATION_SLEEP_MODE=1`；当前容器已应用。
启动日志记录KV池35.17GiB、256000-token容量，生成模型/引擎仍为BF16、5120-token序列上限、4条活跃序列。
生成die达到85%后，8088拒绝新的生成请求；等待所有已接收RAG请求排空，再调用vLLM `sleep?level=1&mode=wait`。
该操作把权重暂存CPU并释放权重/KV显存，进程不重启；实测降至75%以下后解除压力暂停。
新请求仍需通过两颗die的水位、遥测和5GiB检查，生成阶段执行前先调用`wake_up`恢复模型与KV池。
生成入口预留保持0，优先级、有界队列及向量化/精排动态预算不变。
`/health.generation.memory_lifecycle`提供睡眠状态、活跃生成调用数及释放错误；释放失败停止新的生成准入。

实验压力来源是**提高后的真实模型/KV预分配＋请求计算**，不是查询自身额外占用了全部85%显存。
释放由引擎睡眠触发，不表示固定KV池会随单个请求结束自动缩小。唤醒需要额外时延。
睡眠释放约3.4～3.7秒，唤醒约2.9～3.0秒（本轮日志样本），不承诺所有请求具有相同时延。
水位专项以服务端实测快照、HTTP503/Retry-After与恢复后的完整HTTP200为判据。

## 当前配置的双die验收结果

2026-11-25，同一组运行中的OneRec/embedding/API进程、相同水位配置下，分别对die0生成及die1向量化/精排加压。
Milvus、Elasticsearch × 同时、错峰、持续 × 两颗die，共12项独立验收全部通过；不是要求两颗die同时达到85%。

| 数据库 | 到达模式 | die1向量化/精排峰值 | die0生成峰值 | 两项独立验收 |
| --- | --- | --- | --- | --- |
| Milvus | 同时 | 85.893% | 85.716% | 通过 |
| Milvus | 错峰 | 85.945% | 86.277% | 通过 |
| Milvus | 持续 | 85.947% | 86.278% | 通过 |
| Elasticsearch | 同时 | 85.917% | 85.991% | 通过 |
| Elasticsearch | 错峰 | 85.776% | 85.995% | 通过 |
| Elasticsearch | 持续 | 85.614% | 86.195% | 通过 |

每项均取得：实测≥85%、该die高水位503、随后75%～85%继续压力503、≤75%恢复后的完整生成200、
高水位前已接收请求继续完成。生成滞回拒绝读数80.679%～83.787%，向量化/精排滞回拒绝75.529%～83.749%。
生成专项最低空闲8609MiB，向量化/精排专项目标die最低空闲8818MiB；两颗die全程均满足5GiB保护余量，无OOM或运行错误。
低水位恢复使用服务端准入时的实测快照；恢复请求唤醒引擎后显存再次升高，不影响先前低水位准入事实。

生成负载：NFCorpus衍生3072-token长查询，实际模型输入4096 tokens、输出上限1024、精排batch1；
同时4条、错峰4条间隔0.5秒，持续按0.5秒一条发送、最多10秒/20条，达到高水位即停止新增负载。
本轮每库同时/错峰各4条负载生成完成，持续各10条完成；恢复探测另用原始短查询、16-token输出上限。
向量化/精排负载：先1024-token/batch32，再2112-token/batch32，输出上限16；同时和错峰每档2条，
错峰间隔0.5秒，持续每0.5秒一条、每档最多10秒，达到目标die高水位后停止加压。
实际发送数、预算拒绝、压力拒绝及执行批量均保存在逐请求记录中，不把503总数当作水位拒绝数。

所有输入、模型版本信息、依赖版本、运行代码快照、命令、显存时间线和HTTP结果保存在数据目录。
统一复核报告重新读取原始events.jsonl，核对运行进程、准入配置及运行时代码一致，并记录文件SHA256。
请求到达模式、显存占用分别记录，NPU计算利用率未测量。

- [统一验收报告](experiment_outputs/checks/dual_memory_acceptance/20261125T092500Z/report.md) · [复核JSON](experiment_outputs/checks/dual_memory_acceptance/20261125T092500Z/acceptance.json)
- [生成die两库三模式原始结果](experiment_outputs/checks/dual_memory_watermarks/20261125T091204.739102Z/summary.json)
- [向量化/精排die两库三模式原始结果](experiment_outputs/checks/dual_memory_watermarks/20261125T092157.491351Z/summary.json)
- [330项回归日志](experiment_outputs/checks/generation_sleep_regression/20261125T091055Z/regression.log)
- [复现命令及验收口径](docs/dual_memory_watermarks.md)

0.83预分配试验峰值84.570%，该次仍保留为incomplete，不能计作通过：
[未达到阈值的结果](experiment_outputs/checks/dual_memory_watermarks/20261125T090546.492701Z/summary.json)。


## BGE-M3向量化组件替换验证（2026-11-27）

模型已下载到`/home/jliu171/jliu171_data/models/BAAI/bge-m3`，与OneRec位于同一models根目录；
容器路径为`/mnt/onerec/BAAI/bge-m3`。官方revision固定为`5617a9f61b028005a4858fdac845db406aefb181`，
`download_manifest.json`保存文件SHA256，权重已与Hub LFS校验值核对。

BGE-M3通过当前vLLM Ascend镜像运行，接入1024维dense向量、CLS池化和L2归一化，查询不加Qwen指令。
原BM25、融合、Qwen3-Reranker-0.6B Transformers及OneRec vLLM生成保留；BGE自身的learned-sparse/ColBERT尚未接入。
选择通过`RAG_EMBEDDING_FAMILY=bge-m3`与`EMBEDDING_MODEL_PATH`完成，默认仍为Qwen。
动态预算支持BGE的XLM-RoBERTa编码器形状，不计算解码KV缓存，不借用精排融合算子证据削减BGE预算。
估算仍标记analytical_uncalibrated；85%/75%、5GiB、优先级及生成零入口预留均保持启用。

真实NPU向量与FP32 CPU参考结果最低余弦相似度为0.9999156（要求≥0.995）。
1024维单位范数、批量/单条一致性、8次并发重复一致性、8192-token输入验证全部通过。
NFCorpus的3633篇文档、6543个分块已用BGE重新编码并写入两个独立资源，原Qwen索引未覆盖：
Elasticsearch `nfcorpus-bge-m3-5617a9f6-v1`；Milvus `nfcorpus_bge_m3_5617a9f6_v1`。
两库均核对6543条并通过BM25及dense查询检查。

| 数据库 | 原固定查询数 | 完整生成HTTP200 | 503 | 执行/遥测错误 |
| --- | --- | --- | --- | --- |
| Elasticsearch | 50 | 50 | 0 | 0 |
| Milvus | 50 | 50 | 0 | 0 |

两轮均为4并发、输出上限256 tokens，经过真实BGE→混合检索→精排→OneRec生成。
每库200条阶段出队记录，均观察到优先级超越；本轮未观察到等待老化，不作为新的老化专项验收。
333项完整回归通过，另核对BGE位置参数不能绕过1024维约束。

本次兼容性试验使用OneRec预分配0.55；原主容器的0.84配置未改变。
本结果不代表BGE新的85%水位专项通过，也不证明检索或回答质量优于Qwen。
验收临时模型进程已退出，模型、独立索引、实验输出和测试脚本保留；原主容器仍停止。

- [本轮汇总](experiment_outputs/checks/bge_m3/20261127T041933.074706Z/summary.json)
- [向量参考与一致性验证](experiment_outputs/checks/bge_m3/20261127T041933.074706Z/embedding_validation.json)
- [Elasticsearch 50条结果](experiment_outputs/checks/bge_m3/20261127T041933.074706Z/queries_50/priority_generation_50/elasticsearch/20261127T042338.648558Z/summary.json)
- [Elasticsearch可读回答](experiment_outputs/checks/bge_m3/20261127T041933.074706Z/queries_50/priority_generation_50/elasticsearch/20261127T042338.648558Z/generated_responses.txt)
- [Milvus 50条结果](experiment_outputs/checks/bge_m3/20261127T041933.074706Z/queries_50/priority_generation_50/milvus/20261127T042613.828458Z/summary.json)
- [Milvus可读回答](experiment_outputs/checks/bge_m3/20261127T041933.074706Z/queries_50/priority_generation_50/milvus/20261127T042613.828458Z/generated_responses.txt)
- [333项回归日志](experiment_outputs/checks/bge_m3_regression/20261127T041836Z/regression.log)
- [测试说明与复现命令](docs/bge_m3.md)
