# 910C 设备资源遥测环境（宿主 DCMI 全指标 + 推理容器 DSMI 对照）

按[团队发布索引](../../../../images/RELEASE_INDEX.yaml)和 [910C 锁定规则](../../../../stack.lock.910c.v4.yaml)引用现行[昇腾推理固化镜像环境](infer.md)（`dev/images/ascend-infer-vllm/v2/env/v0`，零仓挂载，内置 `flagos-device-context 0.4.0`、`flagmemory 0.3.0`、`flagrt-framework-adapter 0.4.0`）。完整 SHA、镜像 ID、输入指纹、团队脚本和环境文件校验值见[第三批版本锁](../../../delivery/ascend910c-comm-telemetry-replay-r3/versions.json)。

## 为什么采用宿主 DCMI + 锁定容器跨容器拓扑

第二批 F03 已实测验证：昇腾官方推理镜像内不含 `npu-smi`，且 `v2/env/v0` 显式使用 `runtime: runc`，容器内遥测自动降级为 DSMI 驱动接口（`libdrvdsmi_host.so`），可采 `memory.used/total`、`temperature.chip`、`ascend.health`、`ascend.aicore.activity` 5 项指标，但无法采集板级功率域 `power.draw`、芯片频率 `clock.*`、多引擎利用率及进程级设备显存 `process.device_memory`。

本样例按 FlagPerf [监控指南](https://github.com/FlagRT/FlagPerf/blob/039ed9a6f1f1589715ea7d5df2b6ce94741f362f/inference/docs/monitoring.md) 与第二批限制解除条件：
1. 在宿主机运行独立 `flagprof watch start`（调用宿主机 `/usr/local/dcmi/libdcmi.so`，开启 `processes=True`），采集完整 DCMI 指标（含板级功率域 `card:<id>` 的 `power.draw`、3 项频率、7 项引擎/HBM 活跃度、芯片/显存温度、健康码/错误计数及跨容器 PID 命名空间反查的 `process.device_memory`）；
2. 在锁定推理容器内通过临时 `compose.case.yml` 挂载共享工作目录（`/workspace/shared`，与宿主 `watch` 同父目录以保持 `monitor-ref.json` 相对路径一致），以同 UID 运行 `Qwen3-Embedding-0.6B` 推理任务并接入宿主机 `agent.sock`；
3. 同时在容器内执行 `flagprof telemetry check --vendor ascend --devices all --json`，保留容器内 DSMI 降级能力对照证据。

## 准备

- 指定的 910C 验收节点（本批 `npu1-25`），宿主机普通用户可访问 `/usr/local/dcmi/libdcmi.so`、`/dev/davinci*`（`0666`）、`npu-smi`、Docker Compose v2、Git、tar 及含 PyYAML 的 Python 3.9+。
- 预先载入现行推理固化镜像 `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`（镜像 ID `sha256:69db39d9e82f...`，离线归档见 `dev/images/ascend-infer-vllm/v2/ARCHIVE.md`）。
- 协调仓根目录 `FlagPerf` 含提交 `039ed9a6`；模型目录（`FLAGRT_MODELS_DIR`，默认仓根同级 `models`）含完整本地 `Qwen3-Embedding-0.6B`。
- 1 枚空闲 910C die，按 2026-12-19 修订的单 die 门禁核验（健康 OK、零计算进程、HBM < 4096 MiB、无并存容器活跃 NPU 进程、单 die 探针容器开卡与枚举通过）。

## 执行和回收

```bash
bash dev/performance/cases/telemetry-ascend910c/run.sh
```

入口自动在节点 `/tmp` 准备隔离副本并核验锁定文件与镜像 ID，执行单 die 门禁、宿主 DCMI `telemetry check`、启动宿主机 `watch` 并等待 `running`，按 `baseline.py check` 双核对启动 `v2/env/v0` 推理容器，完成容器内 DSMI 对照与同 UID 真实 Qwen3 推理关联采集，优雅停止 `watch`，生成节点报告、任务报告、监控闭包 `delivery publish/verify/restore` 恢复复核与离线 HTML 重绘检查。无论成败均停止宿主机 `watch`、移除容器与探针容器并核验 HBM 回落。默认仅写入 `/tmp`，传入 `--update-evidence` 时更新仓内 `evidence/summary.json`。
