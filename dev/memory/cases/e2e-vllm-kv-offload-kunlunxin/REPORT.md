# 昆仑芯 P800-D · vLLM 推理与 FlagMemory KV 卸载验收

**结果 PASS。** 昆仑芯 P800-D 使用运行时组锁定的昆仑芯推理镜像，在监控索引 6（PCI `0000:b6:00.0`，宿主设备 `/dev/xpu5`）上通过两项设备清零，并以 Qwen2.5-1.5B 完成一次真实生成和 KV 缓存设备到主机卸载。实测时间为 2026-12-12（UTC+8）。

| 项目 | 观测 |
| --- | --- |
| int64，4,096 个元素 | `zeros_like`，同步 0.119 ms，回读非零数 0，从探针进程启动到核对回读 1.640 s |
| BF16，`(512, 4096)` | `zeros`，同步 0.128 ms，回读非零数 0，从探针进程启动到核对回读 1.684 s |
| 环境与服务 | 只授予 `/dev/xpu5` 与 `/dev/xpuctrl`，隔离网络。镜像和 FlagMemory 严格核对通过，模型服务就绪 |
| 真实推理 | HTTP 200，响应非空，`finish_reason=length`，生成 16 个 token |
| FlagMemory KV 卸载 | XPU worker 接管、缓存注册和搬运后端初始化通过。调度器记录该请求的查询，两个写入事件分别提交 36、1 个 KV 块，worker 均报告完成 |
| 收尾 | 自建容器已清理。目标卡回到 0 MiB、0% 利用率、驱动无计算进程。既有交互容器继续运行，同一实例和启动时间均经核对 |

原始摘录见[两项清零探针](evidence/post-reset-zero.txt)、[真实生成响应](evidence/generation-response.json)、[请求与搬运检查点](evidence/checkpoints.txt)、[运行前占用](evidence/occupancy-before.txt)和[收尾占用](evidence/occupancy-after.txt)。各阶段机器可读结果见[验收汇总](evidence/summary.json)。

## 复跑

- 宿主依赖 Docker Compose、`xpu-smi`、Python 3 和 PyYAML。目标卡须为零显存、零利用率、无驱动计算进程。已有容器的设备映射随占用快照登记，允许空闲卡上并存映射。
- 推理镜像按[昆仑芯锁定清单](../../../stack.lock.kunlunxin.v1.yaml)的 `lock.infer` 核对。入口从[推理环境基线](../../../images/kunlun-infer-vllm/v1/env/v1/env.baseline.yaml)派生仅用于本验收的容器，严格核对镜像与只读挂载的 FlagMemory 源树。
- 宿主须有完整的 Qwen2.5-1.5B 权重和干净的 FlagMemory 检出。用 `MODEL_DIR` 或 `FLAGMEMORY_ROOT` 指定本机路径。容器服务绑定回环地址，使用 `XpuSimpleCPUOffloadConnector`、`kv_role=kv_both` 和 8 GiB 主机缓存池。

    XPU_CARD=6 bash dev/memory/cases/e2e-vllm-kv-offload-kunlunxin/run.sh

传入的 `XPU_CARD` 是唯一允许使用的 `xpu-smi` 索引。入口按 PCI 地址确认宿主设备节点，创建容器前重新检查设备身份和计算占用。未设置时优先检查索引 5。运行日志保存在入口打印的宿主目录。

生成判据为 HTTP 200、响应无错误、文本非空、结束原因是 `stop` 或 `length`、生成 token 数大于零。回答的语义正确性不参与此用例判定。KV 卸载判据包括 XPU worker 接管、缓存注册、搬运后端初始化、同一生成请求进入连接器，以及至少一个非空设备到主机写入事件有匹配的完成回报。退出码 0 表示通过，1 表示业务检查失败，2 表示准备、启动或收尾异常。

验收覆盖指定卡上的设备清零、单请求生成和 KV 缓存写回主机。原 OneRec-8B 业务回归另行验证。
