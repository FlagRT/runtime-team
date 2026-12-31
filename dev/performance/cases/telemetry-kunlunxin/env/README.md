# P800-A 运行环境

使用推理 v2/env/v0 和单卡，宿主遥测动态库只读挂载到临时容器。

按[公共前提](../../_kunlunxin/README.md)准备[固定版本](../../_kunlunxin/versions.json)，从协调仓根目录运行。

```bash
bash dev/performance/cases/telemetry-kunlunxin/run.sh
```

监控进程与被测进程的 UID 必须一致。团队推理镜像的部分 Python 启动文件、插件、BKCL 库及 FlashAttention 包信息仅 root 可读。一次性容器在启动目标进程前仅对指定依赖给予目标组读及目录遍历权限，容器退出后删除修改层。镜像 ID 和包内容不变。
