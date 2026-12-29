# 平头哥训练镜像真卡复跑证据 · 2026-12-28

固化前父镜像通过 13 段，固化镜像通过 11 段。离线契约与跨后端对称性在导入前检查推理插件时退出，未产生功能判定。固化镜像整体 FAIL，不能进入下一阶段。

## 复核入口

- 机器结果和返回码见 [summary.json](summary.json)。段号只属 FlagRT/runtime-team 平头哥方向，段名、原命令和汇总判定见[全量入口](../../../../../device-context/PPU/probes/run_acceptance_ppu.sh)。输入校验见 [inputs.sha256](inputs.sha256)，在测试提交仓根执行 sha256sum -c。服务与调度另核委派段内部返回码及结果。
- [父镜像](parent/acceptance.txt)使用相同环境装配替换镜像，经只读 .pth 指向该提交的 prototype。原入口使用相对 runtime，源码对称性默认五后端。父侧三个发行包不存在，不能作为固化验证。
- [固化镜像](baked/acceptance.txt)使用 [首发环境](../../env/v0/docker-compose.yml) 的 runtime-train 服务，临时只读挂载测试脚本、探针、基线版本和导入观察器，未挂载组件源码。入口传入解释器 purelib 下的 runtime，离线对称性原定四后端。[离线契约](baked/baked-01/s01-imports.json)和[对称性](baked/baked-01/s02-imports.json)均由[原四包检查](../../../../../device-context/PPU/probes/baked_acceptance.py)报告缺少 vllm-plugin-fl。入口没有到达底层检查。
- [进程内取证](imports.json)按运行批次、进程号、启动时间和时点索引。[只读观察器原文](origin-observer.py.txt)由 sitecustomize 启动，在收集前和执行命令前检查搜索路径、解析位置与发行记录，开卡探针另验证真实导入。正常退出时另记实际已加载模块。服务清理终止的进程不一定有退出快照。三包断言与原入口四包判定独立。
- 各轮 devices.txt 有开卡、设备 UUID、映射和退出清理结果。post-service.txt 是服务停止后、容器移除前的进程状态，Z 表示已退出待回收。两轮单卡固定物理 10，训练固定 10、11。[历史表](../../../../../device-context/PPU/docs/PPU_V2_ACCEPTANCE_20261103.md)未登记当时的完整卡号。吞吐只作观察。

## 原件定位

执行机 PTG_0，RAW 为本次执行用户在共享大盘的工作目录下的 ppu-accept-20261228-150249，和发版工作树同级。原件相对路径、字节数及 SHA-256 见 [originals.tsv](originals.tsv)。完整日志与选卡原始快照只存于执行机。仓内按批次保留机器结果、原入口输出、两时点记录和各段日志截选。日志截选以原行号标记，取判定、计数、跳过、错误、首末步、服务就绪、耗时与清理等匹配行及末行，超过 27 行取首 5 和末 22，每行最多 480 字符。清除行尾空白和 ANSI 控制码，原件根目录及网络地址用占位符显示。
