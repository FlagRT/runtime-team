# RAG 三平台部署

在目标宿主机的 `dev/rag_ljy/` 运行 `./start.sh`，选择平台并输入物理卡号。使用 `./start.sh --smoke` 可在启动后向两库各提交一条生成请求。自动化脚本可直接指定平台和卡。先确认该卡可用，两个数据库已有 NFCorpus 索引。

根入口会启动已停止的数据库容器，等待 Docker 健康检查。无健康检查的数据库只检查运行状态，建议使用 `--smoke` 验证检索。可用 `RAG_MILVUS_CONTAINER`、`RAG_ES_CONTAINER` 指定容器名，已有外部数据库时传 `--external-db` 跳过容器检查。数据库的连接参数仍需预先配置。底层平台脚本只管理推理容器。

## 已有环境

| 平台 | 宿主机入口 | 容器内入口 | 设备 |
|---|---|---|---|
| Ascend 910C | [ascend/start_workflow.sh](ascend/start_workflow.sh) | [ascend/start_services.sh](ascend/start_services.sh) | 卡 N 的 die 2N 生成，die 2N+1 向量化和精排 |
| 昆仑芯 P800 | [p800/start_workflow.sh](p800/start_workflow.sh) | [p800/start_services.sh](p800/start_services.sh) | 按 PCI 地址匹配设备，三模型同卡 |
| 平头哥 PPU | [ppu/start_workflow.sh](ppu/start_workflow.sh) | [ppu/start_services.sh](ppu/start_services.sh) | 路线②，映射指定 PPU，三模型同卡 |

**Ascend 910C**

```bash
./start.sh ascend --card 0 --smoke
```

**P800（.189）**

```bash
./start.sh p800 --card 0 --smoke
```

**PPU（.112，复用原容器名）**

```bash
sudo ./start.sh ppu --card 0 --smoke
```

PPU 物理卡 0 如有旧容器 `rag-ljy-ppu112`，根入口优先复用，可用 `PPU_CONTAINER` 覆盖。默认容器名为 `rag-ljy-ppu-card0`。有同名推理容器时复用原挂载和端口，设备不匹配时退出。迁移到其他卡前应先确认部署配置和端口可用。脚本不会重建旧容器。

## 检查服务

`--smoke` 使用宿主机 Python 3 标准库，先检查物理卡、显存读数和准入配置，再通过 8088 向 Milvus 和 Elasticsearch 各发送同一条膳食纤维问题，最多生成 32 token。两次均要求选库正确、有精排结果和来源、vLLM 生成非空内容。请另行检查回答是否合理，尤其是 P800 的重复词问题。

每次发请求前和最后一条完成后，若显存压力暂停准入或预留尚待释放，脚本只轮询 `/health`，每次最多等 90 秒。超时、样本过期或请求被拒均报错退出，不重发请求。该检查不改变线上准入规则。

数据库就绪后，三个平台依次使用 8090（OneRec vLLM）、8089（向量化 vLLM）、8088（RAG API，含 Transformers 精排）。单卡平台仅将 8088 映射到宿主机回环地址。以下命令读取状态，可按实际宿主机端口调整。

```bash
curl -fsS http://127.0.0.1:8088/health | python3 -m json.tool
```

检查 `retrieval_backends` 包含两库、`memory_admission` 已启用、显存样本新鲜。显存暂停时服务仍在线。准入规则、验收范围及跨平台差异见 [status.md](../../status.md)。固定查询测试见 [评测指南](../../docs/evaluation.md)。

## 新建容器前的配置

**Ascend** 沿用仓库现有的 Compose 配置，读取项目 `.env`。准备已含 CANN/ATB 的 `RAG_RUNTIME_IMAGE`、项目 `.venv`、缓存回收桥及可写的 `RAG_OUTPUT_DIR`。设置 `MODEL_DIR` 指向 Qwen 模型根目录，`RAG_ONEREC_MODELS` 指向含 `OneRec-8B/` 的宿主机目录。默认镜像和挂载兼容原部署。Compose 使用特权模式，应用自行绑定 die。新容器通过 [supervisor.py](ascend/supervisor.py) 管理子进程，已有容器的 [旧 Python 入口](start_vllm_workflow.py) 仍有效。启动配置见 [Compose](../../docker_compose/compose.onerec.yml)。

**P800、PPU** 需要已准备的数据库网络，别名为 `milvus` 和 `elasticsearch`，集合为 `nfcorpus_chunks_v1`，索引为 `nfcorpus-chunks-v1`。准备本地 `db.env`，按现有数据库设置 `ELASTICSEARCH_USERNAME`、`ELASTICSEARCH_PASSWORD` 和可选 `MILVUS_TOKEN`。凭据留在宿主机。模型根目录下需有 `OneRec-8B/`、`Qwen/Qwen3-Embedding-0.6B/`、`Qwen/Qwen3-Reranker-0.6B/`。

| 配置 | P800 | PPU |
|---|---|---|
| 默认镜像 | [tele4 配置](../../../images/kunlun-infer-vllm/v1/env/v1/docker-compose.yml) | `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012` |
| 数据根目录 | `P800_DATA_ROOT=/data1/$USER` | `PPU_DATA_ROOT=/bmcp_lvm_fs/$USER` |
| 容器名 | `P800_CONTAINER`，默认 `rag-ljy-p800-cardN` | `PPU_CONTAINER`，默认 `rag-ljy-ppu-cardN` |
| 数据库网络 | `P800_NETWORK=rag-jliu171` | `PPU_NETWORK=rag-ljy-ppu112` |
| 凭据文件，相对数据根目录 | `P800_DB_ENV` 默认 `deploy/db.env` | `PPU_DB_ENV` 默认 `deploy/ppu/db.env` |
| 离线客户端依赖 | `P800_WHEELS` 默认 `deploy/wheels/` | `PPU_DEPLOY_DIR` 默认 `deploy/ppu/`，使用其中的 `wheels/` |
| 其他覆盖项 | `P800_IMAGE`、`P800_API_PORT`、`P800_RESULTS` | `PPU_IMAGE`、`PPU_API_PORT`、`PPU_RESULTS` |

指定路径时使用绝对路径。默认绑定数据根目录的 `models/`、`datasets/` 及 `experiments/rag/<平台>-cardN/`，容器内分别为 `/models`、`/datasets`、`/results`。复用容器时按原挂载查找实验结果。PPU 将数据库客户端安装到独立的 `/opt/rag-db`，离线目录应只含配套的客户端依赖包。单卡容器重启后再次执行宿主机入口启动服务。

## 代码位置

- [start_workflow.sh](start_workflow.sh) 选择平台，原平台入口也可直接运行。
- [common/host.sh](common/host.sh) 负责参数解析、启动锁和单卡容器管理。
- [common/single_card.sh](common/single_card.sh) 管理 P800 与 PPU 的模型启动顺序，平台目录负责设备和依赖差异。
- [common/align_pooling.py](common/align_pooling.py) 处理 FL 异步向量输出兼容性。PPU 仅修改向量化进程的临时副本。
- [serve_queries.py](serve_queries.py) 为三个平台共用的 API 入口，业务逻辑位于 [src/rag_engine](../../src/rag_engine/)。
