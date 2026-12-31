# RAG 当前状态

更新日期为 2026-12-30（北京时间）。三个平台共用 8088 RAG API、8089 向量化与 8090 OneRec 生成服务。标准入口按请求选择 Milvus 或 Elasticsearch，默认 Elasticsearch。可独立启用 FAISS。BGE-M3 为可选向量模型，需配套索引。

## 昇腾 910C 外部 device-context 安装包验证（2026-12-30）

[三平台镜像版 device-context 使用指南](docs/device-context-serving.md)介绍团队推理镜像内置组件的使用方法。下述实测为独立 wheel 验证，使用了不同的环境。

在物理卡 1 的 die 3 上，RAG 通过 pip 安装的 `flagos-device-context==0.5.0` 完成设备绑定、BF16 张量运算、显存采样和 Qwen3-Reranker-0.6B 精排。临时容器未挂载 `dev/device-context`。安装前找不到 `runtime`，安装后主进程和独立采样进程均从临时虚拟环境的 `site-packages/runtime` 导入。两种非特权配置均未识别设备，使用现有特权模式后 ACL 核实物理 die 3。

法国首都查询的 3 条候选中，Paris 文档以 0.9975 排第一。独立采样实测显存从 153 MiB 增至 1,693 MiB，精排后与主进程读数一致，准入状态为 ready。本轮未运行完整 RAG 或高低水位压力测试。三平台常规启动仍通过 `PYTHONPATH` 引入仓库内的源码副本。

[实测摘要](experiment_outputs/checks/device-context-pip/20261230T151242Z/summary.json) · [运行日志](experiment_outputs/checks/device-context-pip/20261230T151242Z/ascend.log) · [复现方法](experiment_outputs/checks/device-context-pip/20261230T151242Z/README.txt)

## FAISS 三平台实测（2026-12-24）

[FAISS 配置与运行](docs/faiss.md)使用 API 独立 Python 路径下的 `faiss-cpu==1.12.0`。SQLite 持久化分块和向量，加载时在主机内存建立 `IndexFlatIP` 余弦检索和 FTS5 BM25 索引。沿用 RRF、Qwen3 向量化及精排、OneRec vLLM 生成。未重建镜像，未改变 `./start.sh` 的双库默认值。

三台物理卡 0，各用独立 18088 API，仅启用 FAISS。NFCorpus 3,633 篇文档、6,543 个 1,024 维分块，重放同一组 50 条查询，4 并发，循环分配三级优先级，最多生成 256 token。150 条均返回 HTTP 200，响应头与正文后端均为 faiss，每条最终精排结果都包含向量召回候选。显存准入保持 85%／75% 及 5 GiB 余量，本轮未压测水位。昇腾容器回归 358 项通过。

| 平台 | 完整生成 | CPU 向量检索中位数 | 端到端 P50 | 高优先级超越 | 达输出上限 |
|---|---:|---:|---:|---:|---:|
| 昇腾 910C | 50/50 | 2.979 ms | 10.21 秒 | 21 | 21 |
| 昆仑芯 P800 | 50/50 | 3.941 ms | 16.45 秒 | 24 | 50 |
| 平头哥 PPU | 50/50 | 2.420 ms | 20.03 秒 | 19 | 14 |

- 昇腾采用与原部署一致的特权模式，两个 die 分工，OneRec 显存比例 0.55，未启用 sleep。P800、PPU 复用已有 vLLM 服务，额外加载测试精排进程。测试 API 已停止。分块向量来自既有导出，查询实时编码。PPU 的分块 ID、标题和正文一致，向量与昇腾有差异，不能据此判定平台精度差异。
- P800 有 11 条回答出现同一单词连续至少 5 次，另有短语循环现象。换用 FAISS 后异常仍在，根因待查。其余两端未做回答正确性验收。
- [运行摘要](experiment_outputs/evidence/faiss-20261224/FAISS-20261224.txt) 和 [三平台逐请求证据](experiment_outputs/evidence/faiss-20261224/FAISS-20261224.zip) 含查询、回答、请求 ID、召回排名、采样与配置。12 月 14 日的[双库证据包](experiment_outputs/evidence/20261214-complete-20261224/RAG-evidence-20261214.zip)已补齐 PPU 原始记录。

## 部署入口

在目标机的 `dev/rag_ljy/` 运行 [`./start.sh`](start.sh) 选择平台和物理卡。加 `--smoke` 可验证两库的完整链路。也可指定 `./start.sh ascend --card 0 --smoke`，平台参数支持 `ascend`、`p800`、`ppu`。镜像、目录和容器要求见[三平台部署指南](scripts/runtime/README.md)。

- [ascend/](scripts/runtime/ascend/) 管理双 die 前台进程。旧容器的 Python 入口继续可用。共享盘加载 OneRec 曾超过 240 秒，每项服务的就绪等待上限现为 600 秒。
- [p800/](scripts/runtime/p800/) 与 [ppu/](scripts/runtime/ppu/) 分别处理 PCI 设备定位与路线②镜像。两者共用 [common/](scripts/runtime/common/) 中的单卡启动、向量化兼容处理与健康检查。
- 根入口复用现有数据库及索引，启动前检查容器。不同物理卡的配置不自动覆盖。测试只验证工作流和响应结构，未重新开展高低水位压力验收。

### 三平台入口复测（2026-12-14）

三台主机均选择物理卡 0，使用同一版本的 `./start.sh --smoke`。Milvus、Elasticsearch 各处理一次膳食纤维问题，经过向量化、混合检索、精排和 OneRec 生成。最终 6 次请求均返回 5 条精排结果、来源及非空回答，生成上限为 32 token。下表按 Milvus、Elasticsearch 顺序列出输出长度。

| 平台 | 启动方式 | 输出 token | 回答检查 |
|---|---|---:|---|
| 昇腾 910C | 从已停止的容器启动，使用兼容入口 | 32 / 32 | 两库回答一致，均在上限处截断 |
| 昆仑芯 P800 | 复用在线服务 | 32 / 32 | 两库均重复输出 `and`，生成质量未通过 |
| 平头哥 PPU | 复用路线②在线服务 | 32 / 27 | 两库均回答了食物来源，Milvus 输出截断 |

昇腾首次连续发请求时，生成 die 0 实测占用 53,453 / 62,740 MiB（85.20%），第二条请求收到 HTTP 503 `memory_pressure`。生成端释放后占用降至 1.37%，准入恢复。最终版本发请求前会等待准入恢复，最多轮询健康接口 90 秒，不重发 503 请求。线上阈值和 5 GiB 余量保持不变。

三个容器各通过 8 项入口测试。此次未从空环境重建容器，也未重跑每库 50 条的负载测试。复测证据位于各自宿主机。

- 昇腾 [deployment-smoke.json](experiment_outputs/runtime/vllm_workflow/20261214T080944.116488Z/deployment-smoke.json) 含首次拒绝、最终响应及恢复后的健康状态。
- P800 的 `/data1/jliu171/experiments/rag/reorg-38A5bRXY/` 和 PPU 的 `/bmcp_lvm_fs/jliu171/experiments/rag/reorg-xSedEen9/` 下，`checked-smoke.log` 保存实际回答，`checked-launchers.log` 保存入口测试结果。

## 平头哥 PPU 路线②（2026-12-14）

在 `.112` 单张 PPU-ZW810E 物理卡 0 上，Qwen3-Embedding-0.6B 和 OneRec-8B 由 vLLM 服务，Qwen3-Reranker-0.6B 通过 Transformers 精排。使用 `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`（镜像 ID 前缀 `6cd05dcdcf30`），实测 torch 2.11.0、vLLM 0.24.0、Triton 3.5.0、Transformers **5.19.0**，与选型表中 4.57.0 有差异。

- 适配范围包括单卡可见性核验、共享显存采样及优先级测试。Embedding 进程使用独立的 FL 插件副本，补齐对 vLLM 异步 pooling 输出的处理。原插件在首条向量请求上触发 `IntermediateTensors` 断言。数据库客户端独立安装于容器的 `/opt/rag-db`。
- Milvus 3.0.0 和 Elasticsearch 9.5.2 各恢复 NFCorpus 3,633 篇文档、6,543 个分块及已有 1,024 维向量，均通过 BM25 和向量检索。在线查询在 PPU 上实时向量化。两库同时提交 `dietary scoring`，均返回 HTTP 200、5 条精排结果及 32 个生成 token。
- `DC_BACKEND=ppu`，三个模型共享一份 `runtime.memory_stats()` 读数。实测占用 ≥85% 暂停新请求，≤75% 恢复，另查准入后的 5 GiB 余量。OneRec 的 KV 池由 vLLM 管理。空卡初次探针曾返回负的已用显存，现有校验会拒绝该读数。FlagMemory 卸载尚未验收。
- 现有容器重启后，运行 `sudo ./start.sh ppu --card 0`。已验证该入口可复用在线服务及生成相同的兼容副本。首次部署分步启动，尚未验证此脚本整套冷启动。

固定 NFCorpus 50 条查询，每库分批 4 并发，每条最多生成 256 token。按低、中、高循环指定优先级，同级先进先出，等待 30 秒提升一级。两库均无遥测错误，未观察到老化提升，常规负载未触发高水位。容器内回归 340 项通过。

| 检索后端 | 完整生成 | 高优先级超越次数 | PPU 实测显存峰值 | 客户端 P50 | 达到输出上限 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Milvus | 50/50 | 15 | 56.27% | 22.86 秒 | 15 |
| Elasticsearch | 50/50 | 16 | 56.53% | 21.00 秒 | 17 |

Milvus 的 `PLAIN-1496` 只重复了查询词 `leeks`。上述完整生成统计检查请求执行、来源、非空回答、耗时及调度记录，未评估回答正确性。证据保存在 `.112` 的 `/bmcp_lvm_fs/jliu171/experiments/rag/ppu112-20261214-131636/`，汇总见 `ppu-validation.json`，两库的 `summary.json`、`generated_responses.txt`、`requests.jsonl` 和 `memory.jsonl` 位于 `priority_generation_50/<后端>/<时间戳>/`。

### PPU 显存准入专项（2026-12-14）

单卡 98,304 MiB，交替向两库发送合成文本，实际执行向量化、检索、精排和生成。正文从 160 个英文单词起，每次增加 64 个，候选 32，精排批量 8，生成上限 16 token。未额外分配占位显存。两轮均有已接收请求跨过高水位并完成，两库探测结果一致。暂停期间均为 HTTP 503、`memory_pressure`、`Retry-After: 1`，恢复后均为 HTTP 200 且生成非空。

| 实测配置 | 加压请求完成 | 高位暂停 | 回落仍暂停 | 自动恢复 |
| --- | ---: | ---: | ---: | ---: |
| 常规单 API | 14/14 | 87.47% | 回收过快，未采到 | 54.55% |
| 同卡临时增加一个 API，共用两项 vLLM 服务，分别回收精排缓存 | 主 12/12，辅助 1/1 | 86.94% | 82.73% | 56.13% |

- 实测占用 63.35% 时，空闲 36,025 MiB，已有预留 13,385 MiB，新请求估算 18,447 MiB，预计仅剩 4,193 MiB，按 `request_budget` 返回 503。PPU 精排缓存抵扣已限制，保留输出投影、KV 和工作区预算，避免高估可复用缓存导致低水位仍被估算故障拦截。估算尚未全面校准。
- 独立 HTTP 边界测试使用模拟读数，验证上升时 83,558 MiB 放行、83,559 MiB 暂停，下降时 73,729 MiB 仍暂停、73,728 MiB 恢复，过期读数不解锁，余量 5,119 MiB 拒绝、5,120 MiB 放行。
- 本次实机负载为逐条加压和双库并发探测，未覆盖三种到达模式的分别验收。临时 API 已退出。证据在上述实验目录的 `watermarks-140916/`，见 `verified.json`、`b/`（单 API）、`c/`（分时回收）内的 `events.jsonl`、`driver.py`、`manifest.json`，以及 `synthetic-http.log` 和 `regression2.log`。目录 `a/` 为修复前恢复失败的样本。

## 可选向量模型 Qwen3-VL-Embedding-8B

使用 [多模态检索检查脚本](scripts/checks/check_qwen3_vl_embeddings.py) 对 3 条文本建独立索引。文本查询法国首都，PNG 输入为 128 × 128 的红色方块。图片通过向量适配器输入，RAG API 只接收文本。本项未测试 OneRec 生成或 NFCorpus 50 条负载。

三平台共 16 次检索首位命中、8 次文本精排通过。昇腾测两库，昆仑芯和平头哥各测三库。详见[多模态汇总](experiment_outputs/evidence/qwen3-vl-20261224/Qwen3-VL-20261224.txt)和[原始证据](experiment_outputs/evidence/qwen3-vl-20261224/Qwen3-VL-20261224.zip)。以下周报快照生成于平头哥验证前。

### 平头哥 PPU（2026-12-24）

物理卡 0 使用 vLLM BF16 推理。模型从昇腾同步，23 个文件的 SHA-256 一致。FAISS、Elasticsearch、Milvus 的文本和 PNG 查询共 6 次命中预期首位，3 次文本精排均返回 HTTP 200，Paris 文档均为第一。测试服务已停止，原 API 就绪。原 Milvus 启动时内嵌 etcd 切换主节点，重启恢复后实查 NFCorpus 原集合仍有 6,543 条分块。

[三库结果](experiment_outputs/evidence/qwen3-vl-20261224/ppu/run1/summary.json) · [精排响应](experiment_outputs/evidence/qwen3-vl-20261224/ppu/api-results.json) · [Milvus 启动日志](experiment_outputs/evidence/qwen3-vl-20261224/milvus/milvus-startup.txt) · [恢复查询](experiment_outputs/evidence/qwen3-vl-20261224/milvus/milvus-recovery.txt)

### 昆仑芯 P800（2026-12-24）

物理卡 0 使用 vLLM BF16 推理，FAISS、Elasticsearch 和 Milvus 各执行一次文本检索和一次图搜文，6 次均命中预期首条文档。另经 RAG 文本接口逐库精排，3 次均返回 HTTP 200，Paris 文档均排第一。选择 FAISS 时需用 `--output-dir` 指定新目录，保存独立索引、输入图片和检索分数。

[三库首位及分数](experiment_outputs/evidence/rag-week-20261224/Qwen3-VL/p800/run1/summary.json) · [精排原始响应](experiment_outputs/evidence/rag-week-20261224/Qwen3-VL/p800/api-results.json) · [本周汇总](experiment_outputs/evidence/rag-week-20261224/RAG-20261224.txt) · [三平台 FAISS 150 条回答](experiment_outputs/evidence/rag-week-20261224/answers-150.csv) · [证据包](experiment_outputs/evidence/rag-week-20261224/rag-week-20261224.zip)

### 昇腾 910C（2026-12-01）

模型位于 `/home/jliu171/jliu171_data/models/Qwen/Qwen3-VL-Embedding-8B`，固定版本为 `2c4565515e0f265c6511776e7193b22c0968ddc7`。使用 `RAG_EMBEDDING_FAMILY=qwen3-vl` 选择该模型。vLLM 在物理卡 0 的 die 1 上运行 BF16 推理。适配器将 4096 维输出截取到 1024 维并归一化；切换模型时需要用同一模型重新编码文档并使用独立索引。

- 以 3 条文本建立独立测试索引。法国首都文本查询和红色方块 PNG 查询在 Milvus、Elasticsearch 中均命中预期首条文档。[向量和检索验证](experiment_outputs/checks/qwen3-vl-ascend-UiIek48D/adapter.log)
- 经 RAG 文本接口分别向两库各发送 1 条查询，开启显存准入，使用 Qwen3-Reranker-0.6B 精排。两次均返回 HTTP 200，Paris 文档均排第一。本次范围为向量化、检索与精排，OneRec 生成和 NFCorpus 50 条负载未纳入。[实际请求结果](experiment_outputs/checks/qwen3-vl-ascend-UiIek48D/api-results.json)

## 昆仑芯 P800 显存准入专项（2026-12-14）

在 `.189` 物理卡 0（98,304 MiB，tele4）上，Qwen3 向量化、精排和 OneRec-8B 生成共享同一张卡。以 `device-context.runtime.memory_stats()` 的实测占用判定水位。交替向 Milvus、Elasticsearch 提交合成长文本，每次增加 64 个英文单词，候选 32，精排批量 8。全部显存压力来自实际 RAG 工作负载，未添加占位分配。

| 配置 | 加压请求成功 | 暂停 | 回落仍暂停 | 自动恢复 |
| --- | ---: | ---: | ---: | ---: |
| 单 API，向量化输入 181–1,013 token，最多生成 16 token | 14/14 | 87.02% | 采样未覆盖 | 53.79% |
| 同卡双 API，主接口向量化输入 181–885 token，最多生成 32 token | 主 12/12，辅助 1/1 | 86.72% | 82.17% | 55.30% |

两库暂停时均返回 HTTP 503、`memory_pressure` 和 `Retry-After: 1`，恢复后均返回 HTTP 200。两轮各有已接收请求在暂停期间继续完成。临时 API 与主 API 共用 vLLM，精排缓存分开自然回收，预算独立。测试结束后已关闭临时 API。此次为逐条加压与双库并发探测，未分别验收三种到达模式。

- 实测占用 62.90% 时，36,468 MiB 空闲减去 13,100 MiB 预留和 18,447 MiB 新预算后只剩 4,921 MiB，按 5 GiB 余量规则返回 `request_budget`。模拟读数另测了高低水位相邻 MiB、恰好 75%、过期读数与 5 GiB 边界。P800 容器回归 336 项通过。
- P800 精排预算已限制缓存抵扣，保留输出投影、KV 和工作区预算。修复前的样本中，实测增量 3,078 MiB 超过估算 2,987 MiB，在 83.74% 触发估算故障。当前估算仍未全面校准。
- 生成质量待查。纯重复词输入曾有 3 次生成响应校验失败，均单独记为 `generation_service_unavailable`。上表使用附明确问题的输入，部分 HTTP 200 回答仅含短片段或重复词。显存准入验证不代表生成质量通过。
- 证据在 `.189` 的 `/data1/jliu171/experiments/rag/189-card0/p800-watermarks-20261214-152735/`，见 `verified.json`、`e/`、`c2/`、`boundaries.log`、`regression3.log` 和 `reproduction.txt`。失败样本与未捕获滞回的轮次保留在各自目录。

## 昆仑芯 P800 完整链路与 Ascend 对照（2026-12-07）

在 P800 宿主机的仓库 `dev/rag_ljy/` 下运行：

```bash
./start.sh p800 --card 0
docker exec -e RAG_WORKFLOW_P800_CARD=0 rag-ljy-p800-card0 /root/miniconda/envs/python310_torch29_cuda/bin/python scripts/checks/check_generation_50.py --backend elasticsearch --priority-cycle --require-vllm-generation --parallel 4 --output-root /results --run
docker exec -e RAG_WORKFLOW_P800_CARD=0 rag-ljy-p800-card0 /root/miniconda/envs/python310_torch29_cuda/bin/python scripts/checks/check_generation_50.py --backend milvus --priority-cycle --require-vllm-generation --parallel 4 --output-root /results --run
```

入口按 PCI 地址映射物理卡，依次启动并检查 OneRec、embedding 和 RAG API，复用在线服务。两库须在同一 Docker 网络可达，且已有 NFCorpus 索引。模型、网络和离线依赖配置见[部署指南](scripts/runtime/README.md)。[P800 启动脚本](scripts/runtime/p800/) 使用[共用的 pooling 兼容处理](scripts/runtime/common/align_pooling.py)。

新入口已在 .189 物理卡 0 验证在线复用和已有容器停止后的启动。冷启动后两库各 1 条完整请求均返回 HTTP 200、5 条精排结果和 32 个生成 token。原始响应位于 .189 的 `/data1/jliu171/experiments/rag/p800-repo-launch-CLMHSATA/`。本次未从空白镜像新建容器。

在 .189 物理卡 0 重置成功后，原 4096 元素 int64 设备端清零用例通过。使用 tele4、Qwen3-Embedding-0.6B、Qwen3-Reranker-0.6B 和 OneRec-8B，按 4 并发、最多 256 个输出 token 重放同一组 NFCorpus 查询。P800 精排进程启用 `XPU_ENABLE_PROFILER_TRACING=1`，显存采样循环修正了 Python 3.10 的超时异常处理，采样相关回归 21 项通过。

| 与 11 月 18 日 Ascend 同库基线逐条对照 | 完整生成成功 | 精排首条相同 | 前五条及顺序相同 | 回答全文相同 |
| --- | ---: | ---: | ---: | ---: |
| Elasticsearch | 50/50 | 49/50 | 29/50 | 0/50 |
| Milvus | 50/50 | 46/50 | 26/50 | 0/50 |

P800 两库共 100 条回答均达到输出上限，Ascend 分别为 14 条和 19 条。两端生成差异的原因尚未定位。可读回答和逐请求日志在 .189 的 `/data1/jliu171/experiments/rag/189-card0/rag-20261207T080202Z/priority_generation_50/`，有效轮次为 Elasticsearch `20261207T080914.650026Z`、Milvus `20261207T081307.689324Z`。

## 昆仑芯 P800 移植验证（2026-11-30）

P800 仓库位于 `/data1/jliu171/runtime-team`，测试分支 `jliu171/rag-p800`，基线 `dev-1.0@b4de449`。用 `xpu-smi` 的 PCI 地址匹配宿主设备节点。本机物理卡 7（`0000:bb:00.0`）对应 `/dev/xpu6`，物理卡 5（`0000:9c:00.0`）对应 `/dev/xpu7`。单卡容器内均使用逻辑设备 `cuda:0`。

- 模型已落盘至 `/data1/jliu171/models`。此前 Qwen3 向量化和精排 Transformers 测试使用 `/dev/xpu7`（物理卡 5）。该次测试的 `physical_xpu=7` 记录的是设备节点后缀。
- P800 使用独立的 Milvus 3.0.0、Elasticsearch 9.5.2 容器。3,633 篇 NFCorpus 文档已入库，两库各核实 6,543 个分块，均通过 BM25 和向量检索检查。见 `/data1/jliu171/experiments/rag/deploy/ingest.log`。
- 昆仑 tele4 容器补装了两库客户端；vLLM 插件 pooling worker 按镜像内 vLLM 接口处理异步结果后，实际返回了 1,024 维向量。OneRec 的独立 vLLM 请求生成了 8 个 token。这两项验证在物理卡 5 完成。相关准入、优先级、生成回归 94 项通过。
- 物理卡 7 的 PCI 地址与进程归属已经核实。两引擎初始化停滞，独立设备探测也超时。物理卡 4（PCI 0000:84:00.0，/dev/xpu4）空闲时复测：tele4 能读到显存，四元素 BF16 运算在 synchronize 处等待，55 秒超时退出；日志为 card4-run.log。完整 RAG 单条、两库各 50 条、真实 85%／75% 压力验收仍待验证。设备及部署证据在 `/data1/jliu171/experiments/rag/deploy/`。

在第二台 P800 服务器（43.138.5.189），两库均已恢复 6,543 个分块并通过检索检查，证据见 `/data1/jliu171/experiments/rag/189-card5/restore.log`。物理卡 3（`0000:2e:00.0`，`/dev/xpu1`）已通过 BF16 矩阵乘、同步和结果回读，见 `~/rag-card-check-20261130/sweep-20261130T090154Z-bqiq/card-3.log`。卡 3 的双库各 50 条完整 RAG 请求待验证。

同机物理卡 0（`0000:03:00.0`，`/dev/xpu0`）在 tele4 镜像上做了 1024×1024 BF16 矩阵乘对照。未设置 `XMLIR_MATMUL_FAST_MODE` 时，预热 2 次后 10 次同步计时中位数为 0.046 ms，抽样结果通过 FP32 参考校验；设置为 `1` 的独立进程在乘法后的同步处超时。部署保持未设置，默认容器复测中位数为 0.064 ms，回读通过。OneRec 生成服务未就绪，两库各 50 条均未执行。同步诊断与独立复现均定位到设备端 int64 清零：4096 元素的 `zeros_like` 超时，卡 0 驱动记录 `constant<long>`、cluster 10/11 超时及 `KL_XID_KERNEL_EXCEPTION`。独立 FP32 标量、CPU 零缓冲复制到设备均通过；临时改用复制后，模型在另一处 positions 清零时再次触发相同错误。已恢复原始缓冲区实现。每批 token 上限从 4096 调到 512 做对照后，另一个 BF16 输入缓冲区的清零内核仍触发同类驱动异常。最小复现与驱动证据见远端 `/data1/jliu171/experiments/rag/189-card0/default-retry/`。远端证据目录为 `/data1/jliu171/experiments/rag/189-card0-fast/`。

同机卡 1–7 均在空闲时用 tele4 复测，7 张卡全部在设备端清零 4096 个 int64 元素时超时；各自的 PCI 地址均对应同一个 `constant<long>` 内核异常。加上卡 0，本机 8 张卡均复现该问题。卡 1–7 均未进入后续 BF16 清零或 OneRec 生成测试。各卡日志、映射及驱动证据位于远端 `/data1/jliu171/experiments/rag/189-card-screen-r0iYwmoN/`。

卡 0 同卡镜像对照：除 tele4 外，仓库算子镜像 v2（`cac5ddae5f62`）及 SDK 19.1.7 候选镜像（`03cf2d849ddf`）运行同一 `repro_int64.py device-fill` 均在 30 秒后超时退出（124）。远端日志目录为 `/data1/jliu171/experiments/rag/189-image-ab-KyH8nU09/`。

跨主机对照：43.179.154.78 物理卡 0 使用与 .189 相同的 tele4 镜像 ID 和复现脚本，设备端清零 4096 个 int64 元素在 30 秒后超时（124），驱动记录 `constant<long>` 及 `KL_XID_KERNEL_EXCEPTION`；CPU 清零后复制到设备并回读校验通过。此次未启动 OneRec。证据位于 .78 的 `/data1/jliu171/experiments/rag/78-tele4-ab-Ps5g6SMP/`。

主机 .189 卡 0 的 tele4 单算子对照：设置 `GEMS_VENDOR=kunlunxin`，分别用 `flag_gems.use_gems(include=[...])` 注册 `zeros_like`（4096 个 int64，CPU 源张量）和 `zeros`（512×4096 BF16）。两项 60 秒内均未完成回读。后者日志确认进入昆仑 FlagGems 实现；前者仅确认注册。远端复测脚本与日志位于 `/data1/jliu171/experiments/rag/189-flaggems-klNC9ehf/`。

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
| 双die显存准入 | 2026-11-25 已通过两库、三种到达模式、两颗 die 的 12 项独立验收。生成端采用预分配与释放恢复配置，详见[统一验收报告](experiment_outputs/checks/dual_memory_acceptance/20261125T092500Z/report.md) |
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
| 统一启动代码 | `start.sh`，Ascend 容器进程管理见 `scripts/runtime/ascend/supervisor.py` |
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
