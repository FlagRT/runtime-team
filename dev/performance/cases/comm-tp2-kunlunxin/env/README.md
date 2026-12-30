# P800-A 双卡通信复验

按[公共前提](../../_kunlunxin/README.md)准备[固定版本](../../_kunlunxin/versions.json)的算子 v3/env/v0 镜像、输入和离线安装包，包含 accelerate 1.10.1。确认使用窗口后，选择同一 NUMA 节点的两张空闲卡。从协调仓根目录执行阶段验收。

```bash
BKCL_INFERENCE=1 bash dev/performance/cases/comm-tp2-kunlunxin/run.sh
```

可在命令末尾追加 `--cards 4,6` 指定已核实的卡对。脚本在同一对卡上依次运行 BKCL 与 FlagCX，单独记录 Gloo 控制组。

F04 入口接受 `BKCL_INFERENCE=1` 或 `0`，未设置时沿用镜像环境。阶段验收指定 `1`，仅传给容器内本格验收进程及其子进程。核对 `summary.json` 的 `groups.runtime.metrics`，其中 `requested_bkcl_inference` 与 `bkcl_inference` 分别记录请求值和容器实读值，两者均应为字符串 `"1"`，并按[实测报告](../REPORT.md)核对双端设备计时关联。
