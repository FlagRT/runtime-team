# BGE-M3可选组件验证

模型位于宿主机`/home/jliu171/jliu171_data/models/BAAI/bge-m3`，容器内为`/mnt/onerec/BAAI/bge-m3`。
下载脚本`scripts/data/download_bge_m3.py`固定官方revision，并保存逐文件SHA256；LFS文件与Hub公布的SHA256核对。

当前接入范围是BGE-M3的1024维dense向量，采用CLS池化与L2归一化，查询不添加Qwen指令前缀。
原有BM25、RRF融合、Qwen3-Reranker-0.6B和OneRec生成保持原实现。BGE自身的learned-sparse和ColBERT没有接入。
通过`RAG_EMBEDDING_FAMILY=bge-m3`及`EMBEDDING_MODEL_PATH`显式选择；未设置时仍使用Qwen。
两种模型虽同为1024维，向量空间不同，不能共用文档向量索引。

## 一次运行完整测试

原RAG主容器须停止，8088/8089/8090端口空闲；物理NPU0的die1用于BGE/精排、die0用于生成。
Milvus与Elasticsearch须运行。脚本创建专用临时测试容器，不修改原主容器配置或原Qwen索引。

```bash
cd /home/jliu171/runtime-team/dev/rag_ljy
# 启动现有数据库；不会重建旧数据
docker start rag-ljy-milvus rag-ljy-elasticsearch
# 只读预检
bash scripts/checks/run_bge_m3_acceptance.sh
# 真机验证、完整语料重新编码、两库各50条RAG生成
bash scripts/checks/run_bge_m3_acceptance.sh --run
```

默认测试镜像为`rag-ljy-runtime:before-npu0-20261125`，可用`RAG_RUNTIME_IMAGE`覆盖。
临时容器结束后删除，输出及新索引保留。已接收请求先排空，再停止本次启动的模型。

## 验证范围

1. 比较BF16 NPU vLLM与FP32 CPU CLS参考输出，余弦相似度要求≥0.995。
2. 检查1024维、单位范数、批量与单条一致性（≥0.9995）、并发重复一致性（≥0.9999）及8192-token输入。
3. 将NFCorpus的3633篇文档、6543个分块重新编码，写入独立资源：
   Elasticsearch `nfcorpus-bge-m3-5617a9f6-v1`；Milvus `nfcorpus_bge_m3_5617a9f6_v1`。
4. 重用冻结的`data/queries/nfcorpus-50.jsonl`，两库各50条、4并发、输出上限256 tokens；
   检查真实BGE→检索→Qwen精排→OneRec vLLM生成、HTTP结果、调度证据与显存读数。

动态预算新增XLM-RoBERTa编码器形状，编码器不计算自回归KV缓存；没有借用精排的融合算子证据来缩减BGE估算。
85%/75%水位、5GiB余量和生成零入口预留保持启用。
本兼容性测试使用OneRec预分配0.55；不修改原主容器0.84设置，也不把本轮成功当作BGE的85%水位验收。
回答质量、检索质量优于Qwen与三种到达模式的高水位压力不属于本轮通过条件。

## 输出

`/home/jliu171/jliu171_data/hetero_data/rag/experiments/checks/bge_m3/<UTC时间>/`

包含模型与语料指纹、代码快照、命令、向量验证、写入计数、服务身份、两库50条的逐请求结果、显存时间线和可读生成回答。
两库结果在`queries_50/priority_generation_50/<数据库>/<UTC时间>/`下，回答文件为`generated_responses.txt`。
当前通过范围见根目录[status.md](../status.md)。
