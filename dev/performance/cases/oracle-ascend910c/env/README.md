# 910C 单卡 Oracle 精度差分环境

按[团队发布索引](../../../../images/RELEASE_INDEX.yaml)和 [910C 锁定规则](../../../../stack.lock.910c.v4.yaml)分别引用[原生推理环境](native.md)和[组件试验环境](components.md)。本例在单卡上直接运行 PyTorch/Transformers embedding 精度采集与 Oracle 对照，不启动推理服务。完整 SHA、镜像 ID、输入指纹、团队脚本和环境文件校验值见[版本锁](../../../delivery/ascend910c-oracle-diag-r2/versions.json)。

## 准备

- 在指定的 910C 验收节点操作。本轮先 `ssh npu1-25`，进入共享协调仓根目录。使用 Docker Compose v2、可访问 Docker 的账号、Git、tar、npu-smi、含 PyYAML 的 Python 3.9+ 和可写的本机 /tmp。正式复验建议预留 10 GiB 临时空间及构建空间。
- 预先取得团队两张镜像和下列仓。协调仓根目录的 FlagPerf、FlagMemory、flagos-device-context、FlagCX 各为独立 Git 仓，需有[版本锁](../../../delivery/ascend910c-oracle-diag-r2/versions.json)指定的对象。缺少仓时从 GitHub FlagRT 组织按同名仓克隆。FlagCX 可用绝对路径变量 `ORACLE_FLAGCX`（或 `PROFILE_FLAGCX`）指向另一个本地克隆。
- 模型父目录默认取协调仓的同级 models，可用绝对路径 `FLAGRT_MODELS_DIR` 指定。其下须有 Qwen3-Embedding-0.6B 的完整 Hugging Face 本地目录，包括权重、配置和分词器。模型只读挂载，容器内禁止联网下载模型。权重与分词输入指纹在 T04 核对。
- 复验须处在团队允许的设备窗口，两组串行。默认严格按 910C 带卡容器独占规则预检；若共享节点上存在经现场确认的全 `sleep` 空壳容器需放行，可通过逗号分隔环境变量 `FLAGPERF_IDLE_CONTAINERS` 显式传入（本批 2026-12-15 在 `npu1-25` 复验时放行 `FLAGPERF_IDLE_CONTAINERS=adrec3-acc,fs-acc`）。出现其他带卡容器或空闲 die 不足时等待，每分钟复核，最长 30 分钟。选卡按 npu-smi 实际的 NPU、Chip 与 Phy-ID 映射，健康 OK、无进程、计算占用为零、HBM 小于 4096 MiB。不会停止其他人的容器。

## 执行和回收

在协调仓根目录执行。节点如使用独立的团队管理工具环境，先将其 bin 放到 PATH 首位。

```bash
bash dev/performance/cases/oracle-ascend910c/run.sh
```

可传入 `native` 或 `components` 单独核验对应环境，默认 `both` 串行运行两组。入口从固定 Git 对象导出推理包，在节点临时目录复制核验过的基线和挂载仓，调用原版 `dev/lib/up.sh <环境> --strict`。等待 editable 安装完成后在容器内离线安装推理包，执行 `flagprof run --check`、`flagprof run --dry-run --json`、双侧 `accuracy` 采集与 Oracle 对照、负例未声明阻断检查、归档恢复和离线重绘核验。所有代码和挂载依赖均从临时副本运行。

正常结束或执行出错都按本次唯一 Compose 项目 down，核查项目无残留、die 无进程、计算空闲、HBM 回到起点加 128 MiB 以内。终端会打印每组 /tmp 目录与本次汇总摘要路径。保留 up.log、run.log、down.log、前后设备表、oracle/job、oracle/archive 和恢复结果。默认不改写仓内已归档摘要，显式传入 `--update-evidence`（或 `FLAGPERF_UPDATE_EVIDENCE=1`）时才更新 `evidence/`。
