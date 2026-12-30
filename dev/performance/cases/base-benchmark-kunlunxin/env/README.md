# P800-A 运行环境

使用算子 v3/env/v0 和同 NUMA 双卡。需要独占容量测试授权、libacl 和已配置的内部 Docker 网络 flagperf-p800-internal。先运行 docker network inspect 确认 Internal 为 true。本次运行按授权窗口记录预约，禁止叠加其他负载。

按[公共前提](../../_kunlunxin/README.md)准备[固定版本](../../_kunlunxin/versions.json)，从协调仓根目录运行。

在 P800 共享环境中，`FLAGPERF_RUN_ROOT` 指向共享盘，`FLAGPERF_RESULTS_SCRATCH` 指向 `/data1` 下已授权的私有目录。该目录须由当前用户持有、权限为 `0700`，并支持默认 ACL 继承。每次原生命令只把运行期 `results` 放在本机唯一子目录，源码、命令日志和最终制品保留在共享盘。未设置临时目录变量时，直接在输出盘使用私有 ACL。

以下命令假设共享工作区和本地私有临时目录均已按本轮授权准备好。更换机器时按本机授权路径设置两个变量。

```bash
export FLAGPERF_RUN_ROOT=/data/flagperf-runs
export FLAGPERF_RESULTS_SCRATCH=/data1/flagperf-results-scratch
bash dev/performance/cases/base-benchmark-kunlunxin/run.sh
```

命令结束后，包括非零退出，脚本会逐文件核对大小和 SHA-256，将结果发布到 `work/runtime/results/<用例名>`。在 `work/runtime/*-results-transfer.json` 中核对 `status=verified` 和 `scratch_removed=true`。校验失败或未确认容器退出时，保留本次临时文件并记录路径。原生报告保留执行时的路径。

使用隔离副本读取原生内置的团队 v3 环境声明（`base/configs/kunlunxin_p800_team_v3.yaml` 与 `base/vendors/kunlunxin/xpytorch_2.9_p800_team_v3/`），`environment.json` 记录只读声明核验结果（`patched=false`，零补丁）。保留原生命令、测量配置和准入检查。
