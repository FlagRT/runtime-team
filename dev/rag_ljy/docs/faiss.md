# FAISS 本地检索

使用已有模型服务、单个 RAG API 和本地分块文件即可运行。FAISS 只负责 CPU 上的稠密检索。文档向量和查询向量归一化后，用 `IndexFlatIP` 做精确余弦检索。词法检索使用 SQLite FTS5 的 BM25，两路结果沿用现有 RRF 融合、精排和生成。FAISS 不占加速卡显存，索引和全文检索使用主机内存。

## 准备 Python 环境

在目标推理容器内进入 `dev/rag_ljy`，使用运行 RAG API 的 Python。昇腾使用 `.venv/bin/python`，P800 使用 `/root/miniconda/envs/python310_torch29_cuda/bin/python`，PPU 使用镜像内的 `python`。将下方 `PY` 改为相应路径。需已有 NumPy、packaging 和带 FTS5 的 Python SQLite。离线环境预先下载对应 Python 版本与架构的 wheel。

```bash
PY=python
export FAISS_HOME=/results/faiss
mkdir -p "$FAISS_HOME"
"$PY" -m pip install --no-deps --target "$FAISS_HOME/lib" faiss-cpu==1.12.0
export PYTHONPATH="$FAISS_HOME/lib:${PYTHONPATH:-}"
"$PY" -c 'import faiss, sqlite3; sqlite3.connect(":memory:").execute("CREATE VIRTUAL TABLE t USING fts5(s)"); print(faiss.__version__)'
```

只为 API 和建库进程设置上述路径。不要替换厂商镜像的 PyTorch、NumPy 或 vLLM。选择一个可写的宿主机挂载目录作为 `FAISS_HOME`。离线安装时将包名替换为本地 wheel 的绝对路径并加 `--no-index`。

## 建立索引

```bash
export RETRIEVAL_BACKEND=faiss
export RAG_RETRIEVAL_BACKENDS=faiss
export RAG_FAISS_PATH="$FAISS_HOME/nfcorpus.sqlite"
export EMBEDDING_DIMS=1024
"$PY" scripts/data/import_faiss.py /datasets/nfcorpus/chunks-1024.jsonl.gz
```

用实际分块导出路径替换示例路径。输入为 JSONL 或压缩的 JSONL，每行包含 `chunk_id`、`document_id`、`title`、`text`、`source_uri` 和 `embedding`。分块向量须与查询向量来自同一模型和维度。导入命令不覆盖已有文件。已有库可直接复用，跳过导入。只有原始文档时可先执行 `scripts/data/create_index.py`，再用 `scripts/data/ingest_test_data.py --input 文档路径` 生成向量后入库。

SQLite 文件存放分块、模型名、维度和向量。每个 API 进程启动时在内存中构建 FAISS 和 FTS5 索引。适合小规模静态语料。离线更新后需要重启该 API。不同分词器会影响混合检索结果。

## 启动与验证

以下命令用于已有 8089 向量化、8090 OneRec 服务的容器，沿用原来的设备映射、模型目录、device-context 与显存采样环境。将 `DEVICE` 设为昇腾的 `npu:0` 或单卡平台的 `cuda:0`。P800 还需沿用 `RAG_P800_PCI_ADDRESS` 和精排的 `XPU_ENABLE_PROFILER_TRACING=1`。本次使用容器内回环地址的 18088，原 `./start.sh` 仍按 Milvus 和 Elasticsearch 双库配置启动。独立 API 另加载一份精排模型，多个 API 的请求预留独立，勿在共享卡上同时压测。

```bash
export RAG_EMBEDDING_BACKEND=vllm RAG_GENERATION_BACKEND=vllm
export RAG_MEMORY_PROBE_PROCESS=1
"$PY" scripts/runtime/serve_queries.py --device "$DEVICE" --host 127.0.0.1 --port 18088 \
  --generation --memory-admission --memory-allow-unverified-scope --memory-probe-interval 0.1 \
  --max-inflight 0 --stage-queue-capacity 8 --max-reranker-batch-size 32
```

在同一容器的另一个终端中设置相同的 Python、设备和路径。测试脚本核验物理卡号，卡 0 分别设置昇腾的 `RAG_WORKFLOW_GENERATION_DIE=0` 和 `RAG_WORKFLOW_EMBEDDING_DIE=1`、P800 的 `RAG_WORKFLOW_P800_CARD=0` 或 PPU 的 `RAG_WORKFLOW_PPU_CARD=0`。

```bash
"$PY" scripts/checks/check_generation_50.py --backend faiss \
  --url http://127.0.0.1:18088 --parallel 4 --priority-cycle \
  --require-vllm-generation --max-new-tokens 256 --output-root "$FAISS_HOME" --run
```

完整请求与可读回答位于 `$FAISS_HOME/priority_generation_50/faiss/<UTC 时间>/`。实测范围与限制见 [status.md](../status.md)。
