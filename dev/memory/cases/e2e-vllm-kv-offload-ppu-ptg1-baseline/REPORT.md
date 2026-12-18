# 平头哥 PPU 推理基座 · FlagMemory KV 卸载端到端验证

**PASS**。2026-12-08 22:06:49–22:08:53（UTC+08:00），在平头哥备用机 PTG_1 上用 3 号卡实际运行 Qwen3-32B。vLLM 返回正常生成内容，FlagMemory connector 记录了调度入口和三条正块数的设备到主机（D2H）换出请求。

## 基线关联说明

本样例的服务镜像是运行时组现行登记的平头哥推理基座加装三项组件后，用 **`docker commit`** 保存的一层派生快照。平头哥[基座锁定声明](../../../stack.lock.thead-ppu.v1.yaml)指向 [thead-ppu-runtime v2 镜像登记](../../../images/thead-ppu-runtime/v2/image.baseline.yaml)。登记和父镜像的现场包清单均确认原装 vLLM 为 **`0.19.0+cu130`**，Torch 为 2.10.0。父镜像 ID 为 `sha256:1ba7ead15378160ba9aa1dafcfb77686de6b16732590ffab062bab19c60c32b8`。派生镜像保留父镜像的 79 层并增加一层，服务使用的本地标签为 `thead-base-vllm024-test:20261208`，ID 为 `sha256:8f85a892256849a77c35233031b0c9f2aa453d7de05fbb754c479967c8f5e7ba`。

| 加装组件 | 版本与来源 |
| --- | --- |
| vLLM | `0.24.0+flagos`，来自现场留存的 PPU 适配 wheel `vllm-0.24.0+flagos-py3-none-any.whl`，安装记录列于镜像取证 |
| vLLM-Plugin-FL | `0.3.0rc2.post3`，从 `flagos-ai/vllm-plugin-FL` 的 `v0.3.0-rc2.post3` 标签源码以 editable 方式安装，源码提交 `f1052770d3ff2666d86f46d1779648dba62b2cbc` |
| FlagGems | `5.4.0`，使用现场留存的 FlagGems wheel `flag_gems-5.4.0+g0d95c2092-py3-none-any.whl` |

vLLM wheel 要求 transformers 至少为 5.5.3，因此安装依赖时由父镜像的 **`4.57.0`** 升到 **`5.27.0`**。派生环境的 `pip check` 记录了六条依赖冲突，验收范围限于本报告的单卡服务与 KV 卸载检查。[镜像与安装取证摘录](evidence/image-provenance.txt)保留了现场包清单、安装报告、制品校验信息和 `pip check` 输出。

本样例验证运行时组登记基座的加装派生路线。[FlagMemory 定档镜像样例](../e2e-vllm-kv-offload-ppu-ptg1/REPORT.md)验证另一条路线，直接使用 FlagMemory RUNBOOK 单独钉版的 `harbor.baai.ac.cn/flagrelease-public/flagrelease_ppu_vllm024_gems_540:1012`。两个样例的服务镜像和运行证据各自独立。

## 验收结果

| 检查 | 结果 | 现场证据 |
| --- | --- | --- |
| 四项选卡 | PASS | 核对显存、利用率、计算进程与显式设备映射，选定 3 号卡 `/dev/alixpu_ppu3` |
| 服务镜像 | PASS | 运行记录的实际镜像 ID 与本机派生镜像 ID 一致 |
| PyTorch 设备探针 | PASS | 父镜像内 Torch 2.10.0 只看到一张卡，完成单卡分配、同步和回读 |
| 单卡容器 | PASS | 非特权容器映射一张计算卡与两个 PPU 公用节点，模型和 FlagMemory 源码以只读方式挂载 |
| 服务就绪 | PASS | vLLM 加载 Qwen3-32B，`/v1/models` 返回 HTTP 200 |
| 真实推理 | PASS | `POST /v1/completions` 返回 HTTP 200，输入 240 token、生成 24 token，响应以 “The notebook is blue.” 开头 |
| Connector 调度 | PASS | `PpuSimpleCPUOffloadConnector` 被创建，日志记录调度入口，命中长度为 0 |
| D2H 换出 | PASS | 三条正块数 store 日志，分别为 14、1、1 块，合计 16 块 |
| 清理 | PASS | 3 号卡前后均为驱动空闲读数 2 MiB、利用率 0%、零计算进程、零显式映射。四个快照的运行容器 ID 集合一致，本次容器清理后零残留 |

本轮 D2H 标记出现在异步搬运提交前，证明执行进入换出路径。实测范围为单次推理请求，截至换出路径的日志检查点。H2D 回读、缓存复用和逐字节一致性超出本样例范围。

## 证据

- [机器判定](evidence/summary.json)沿用实测结果、时间、八项判据和清理记录，归档时补上独立用例名与核实后的派生镜像信息。[原始判定文件](evidence/summary.raw.json)逐字保留。原脚本的 `runbook_digest_ref` 字段记录默认参考镜像，本次实际镜像以 `image.used_id` 和 `image.local_override_id` 为准。
- [选卡与清理快照](evidence/card-preflight.txt)保留 3 号卡在初始、探针前、服务前及清理后的设备读数。
- [探针、推理与 connector 日志摘录](evidence/service-checkpoints.txt)保留本轮服务的实际响应和换出请求。完整日志在 PTG_1 的 `/tmp/xliu969-ppu-ptg1-e2e-20261208/run-20261208-220649-TkyL3z`。
- 实测运行时仓提交为 `d6cba23df17e5f22da380788c930814b3b7a2e26`，FlagMemory 提交为 `3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6`。

## 复跑

在 PTG_1 的本分支工作区执行。需要本机已有登记的父镜像和派生镜像、干净的 FlagMemory 指定提交、共享盘模型和空闲卡。`PPU_CARD=auto` 重新检查四项选卡条件。本次实测启动参数为单卡、显存利用比例 0.84、最大序列长度 1024、启用前缀缓存和 8 GiB CPU 池。

~~~bash
FLAGMEMORY_DIR=/tmp/xliu969-ppu-ptg1-e2e-20261208/runtime-team/FlagMemory \
  MODEL_DIR=/bmcp_lvm_fs/cusa/models/Qwen3-32B \
  PPU_CARD=auto bash dev/memory/cases/e2e-vllm-kv-offload-ppu-ptg1-baseline/run.sh
~~~

入口验证派生镜像和父镜像 ID，按标签清理本次容器，在每次独立运行目录下输出 `evidence/summary.json`。终端打印具体路径和判定状态，仓内留存 12 月 8 日原始证据。
