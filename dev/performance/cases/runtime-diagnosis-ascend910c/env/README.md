# 910C 单卡运行时监控与停滞诊断环境

按[团队发布索引](../../../../images/RELEASE_INDEX.yaml)和 [910C 锁定规则](../../../../stack.lock.910c.v4.yaml)引用[华为昇腾官方推理环境](native.md)。本例在单卡容器内运行确定性 NPU 投影负载，不依赖模型权重，也不启动推理服务。完整 SHA、镜像 ID、团队脚本和环境文件校验值见[版本锁](../../../delivery/ascend910c-oracle-diag-r2/versions.json)。

## 准备

- 在指定的 910C 验收节点操作。本轮先 `ssh npu1-25`，进入共享协调仓根目录。使用 Docker Compose v2、可访问 Docker 的账号、Git、tar、npu-smi、含 PyYAML 的 Python 3.9+ 和可写的本机 /tmp。节点监控默认要求数据盘至少有 2 GiB 可用空间，建议预留 5 GiB 临时空间。
- 预先取得华为昇腾官方推理镜像及 FlagPerf、FlagMemory、flagos-device-context 三个本地 Git 仓，需包含[版本锁](../../../delivery/ascend910c-oracle-diag-r2/versions.json)指定的对象。
- 本例不需要模型权重；宿主入口在节点临时目录创建空只读目录传递给 `FLAGRT_MODELS_DIR`，满足团队 Compose 的只读挂载要求。
- 复验须处在团队允许的设备窗口，需 1 枚空闲 die。默认严格按 910C 带卡容器独占规则预检；若共享节点上存在经现场确认的全 `sleep` 空壳容器需放行，可通过逗号分隔环境变量 `FLAGPERF_IDLE_CONTAINERS` 显式传入（本批 2026-12-15 在 `npu1-25` 复验时放行 `FLAGPERF_IDLE_CONTAINERS=adrec3-acc,fs-acc`）。出现其他带卡容器或空闲 die 不足时等待，每分钟复核，最长 30 分钟。选卡按 npu-smi 实际的 NPU、Chip 与 Phy-ID 映射，健康 OK、无进程、计算占用为零、HBM 小于 4096 MiB。不会停止其他人的容器。

## 执行和回收

在协调仓根目录执行。节点如使用独立的团队管理工具环境，先将其 bin 放到 PATH 首位。

```bash
bash dev/performance/cases/runtime-diagnosis-ascend910c/run.sh
```

入口从固定 Git 对象导出推理包，在节点临时目录复制核验过的基线和挂载仓，调用原版 `dev/lib/up.sh dev/images/ascend-infer-vllm/v1/env/v2 --strict`。等待 editable 安装完成后在容器内离线安装推理包，依次执行设备遥测体检、启动独立节点监控 `flagprof watch start`、运行正常组与暂停组工作流、等待两份退出回执、优雅关闭监控、生成最终任务/节点报告与离线重放，并验证可搬运归档恢复与离线 HTML。容器内目标进程固定逻辑设备 `ASCEND_RT_VISIBLE_DEVICES=0`，监控与校验使用实测物理 die 编号。

正常结束或执行出错都先确保容器内监控进程退出，再按本次唯一 Compose 项目 down，核查项目无残留、die 无进程、计算空闲、HBM 回到起点加 128 MiB 以内。终端会打印节点 /tmp 目录与本次摘要路径，完整日志与归档留在其中；默认不改写仓内已归档摘要，显式传入 `--update-evidence`（或 `FLAGPERF_UPDATE_EVIDENCE=1`）时才更新 `evidence/`。
