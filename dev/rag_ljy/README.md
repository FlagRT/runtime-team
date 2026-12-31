# RAG 检索、精排和生成

在已准备模型、镜像和双库索引的目标服务器上，从仓库根目录运行以下命令。

```bash
cd dev/rag_ljy
./start.sh --smoke
```

选择 **1 昇腾 910C、2 昆仑芯 P800、3 平头哥 PPU**，再输入物理卡号。需要 Docker 管理权限的主机可使用 `sudo ./start.sh --smoke`。省略 `--smoke` 只启动服务。自动化调用示例为 `./start.sh p800 --card 0 --smoke`。

[三平台部署指南](scripts/runtime/README.md) 说明环境要求、容器名、模型目录和设备映射。[status.md](status.md) 记录当前能力、实测结果与限制。

使用团队推理镜像内置的设备接口，见 [三平台镜像版 device-context 使用指南](docs/device-context-serving.md)。本项目默认入口仍加载仓库内的源码。

工作流使用 Qwen3-Embedding-0.6B 向量化，按请求选择 Milvus 或 Elasticsearch 执行 BM25 和向量检索，再经 RRF 融合、Qwen3-Reranker-0.6B 精排及可选的 OneRec-8B 生成。各阶段独立排队，支持三级优先级与等待老化。显存准入使用设备实测水位、动态预算和 5 GiB 安全余量。

## 从这里开始

| 想做什么 | 文件 |
|---|---|
| 启动三个平台的完整工作流 | [部署入口](scripts/runtime/README.md) |
| 试用 FAISS 本地混合检索 | [Python 环境与建库步骤](docs/faiss.md) |
| 查询数据库与运行参数 | [运行指南](docs/operations.md) |
| 接入 OneRec 生成 | [OneRec接入](docs/generation.md) |
| 理解源码、检索模式与多请求调度 | [实现结构](docs/architecture.md) |
| 复用固定50条查询、运行测试、找保存结果 | [评测指南](docs/evaluation.md) |
| 查看已完成内容、证据与后续工作 | [status.md](status.md) |
| 查看研究方向、实验矩阵与论文骨架 | [研究计划](docs/research-plan.md) |
| 了解 device-context 接入 | [接入说明](docs/device-context.md) |
| 找文件移动后的路径 | [路径变更表](docs/paths.md) |
| 查看实验记录与原始证据 | [结果索引](artifacts/README.md) |

## 目录

```text
rag_ljy/
├── start.sh            # 平台选择、启动和可选的双库验证
├── src/rag_engine/      # 主实现：模型适配、阶段调度、数据库接口
├── scripts/            # runtime / data / benchmarks / checks / diagnostics
│   └── check_multi_request/  # 多请求HTTP校验入口
├── tests/              # 硬件无关测试
├── docker_compose/     # 数据库与NPU容器配置
├── data/               # 样本文档、固定查询集
├── docs/               # 当前指南；history/ 保存此前记录
└── artifacts/          # 具日期的结果、日志与复现快照
```

代码入口见 [scripts/README.md](scripts/README.md)。完整语料、模型和数据库
持久化目录位于宿主机 RAID；`.venv`、缓存和包元数据为本地生成文件。

请求优先级与功能测试：[三级优先级调度](docs/priority.md)（high/normal/low、等待老化、非抢占）。
