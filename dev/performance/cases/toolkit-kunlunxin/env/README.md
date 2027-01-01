# P800-A 运行环境

使用算子 v3/env/v0、libacl 和单机双卡。原生 XRE 进程只授予两张已选卡及控制节点，容器关闭网络。优先选同 NUMA 的空闲卡对，也可显式指定同一主机上的两张空闲卡。先跑 FP32 和双向 P2P 短测，测量、诊断、设备权限与清理核验通过才进行全量测试。预留完整双卡窗口，正式测量约需数小时。

按[公共前提](../../_kunlunxin/README.md)准备[固定版本](../../_kunlunxin/versions.json)，从协调仓根目录运行。

在 P800 共享环境中，`FLAGPERF_RUN_ROOT` 指向共享盘，`FLAGPERF_RESULTS_SCRATCH` 指向 `/data1` 下已授权的私有目录。该目录须由当前用户持有、权限为 `0700`，支持默认 ACL 继承，允许执行原生工具 `toolkit-evidence/build/native_bench`。短测与全量测量分别使用唯一的本机 `results` 子目录，源码、命令日志和最终制品保留在共享盘。未设置临时目录变量时，直接在输出盘使用私有 ACL。

以下命令假设共享工作区和本地私有临时目录均已按本轮授权准备好。更换机器时按本机授权路径设置两个变量。

```bash
export FLAGPERF_RUN_ROOT=/data/flagperf-runs
export FLAGPERF_RESULTS_SCRATCH=/data1/flagperf-results-scratch
bash dev/performance/cases/toolkit-kunlunxin/run.sh --cards 4,7
```

命令结束后，包括非零退出，脚本会逐文件核对大小和 SHA-256，将结果发布到 `work/runtime/results/smoke/` 或 `work/runtime/results/full/`。在 `work/runtime/*-results-transfer.json` 中核对 `status=verified` 和 `scratch_removed=true`。校验失败或未确认容器退出时，保留本次临时文件并记录路径。原生报告保留执行时的路径。

使用隔离副本读取冻结版本，`environment.json` 记录三份环境声明调整前后的摘要，`environment.patch` 给出具体差异。保留原生命令、测量配置和准入检查。
