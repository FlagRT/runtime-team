# 用节点监控复核一次推理停滞

这个示例在一张昇腾芯片上投影同一组小矩阵。正常组持续处理请求，暂停组在测量区间内自行暂停 9 秒再继续。节点用 3 秒的无进展阈值判定。沿目标日志、任务报告和离线重放，可以分别确认程序何时恢复、监控何时解除告警，以及原始证据能否再次读取。目标不依赖模型权重。[推理程序](workload.py) · [任务 YAML](task.yaml) · [节点规则 JSON](watch.json)

## 运行和阅读

在有可用 CANN、PyTorch 和匹配的 torch_npu 的环境中，从 runtime-team 根目录执行以下命令。当前 Python 需要能够导入生产 `flagprof` 和 PyYAML。首次安装可在该环境运行 `python3 -m pip install './FlagPerf/inference[batch]'`。以下命令中的 4 是所选**物理芯片 ID**，请按本机空闲芯片替换。每次指定一个新的输出目录。

```bash
python3 dev/performance/docs/inference/runtime-diagnosis/run.py --device 4 --out /tmp/flagprof-progress-01
```

运行中终端显示节点就绪、任务执行、等待退出回执和 watch 收尾。支持 `--progress plain` 的 FlagPerf 还会实时显示 YAML 内部步骤与报告生成进度，原始进度同步保存到 `logs/<步骤>.stderr`，命令标准输出保存在同名 `.log`。成功时控制台打印 `verified.json` 和节点 HTML 的路径。

要提前结束，按 Ctrl-C 或向示例进程发送 SIGTERM。脚本先向本次命令的进程组转发 SIGINT，让 record 收回目标，再关闭自建 watch，最后以 130 退出。已执行步骤及其退出码可从 `commands.jsonl` 查询。

| 想核对什么 | 输出目录下的入口 | 读数含义 |
| --- | --- | --- |
| 是否真正观测到健康请求 | `normal-final/report.html` | 看有效执行心跳、退出回执和告警数。请求完成次数由目标程序另行记录 |
| 是目标自行恢复还是监控解除告警 | `pause-final/report.html`、`verified.json` | `observed_pause_s` 来自目标的暂停和恢复时间。其余两项分别是从暂停到首报、从恢复到解除的时差 |
| 采样器有没有单独断流 | `node-report/index.html` | 两个目标共用同一节点时钟。业务告警按任务归属，节点中断另在资源告警和原始缺口中查看 |
| 两次结论能否复核 | `replay/findings.jsonl`、`commands.jsonl` | 校验器按告警 ID 与修订号比较线上和重放的完整对象，再检查任务报告包含的原始证据 |
| 配置和报告在什么时候生成 | `normal/report/report.html`、`pause/report/report.html`、`logs/` | YAML 先生成任务初报。脚本等两份退出回执到达、收尾本次 watch，再重绘两份 final 报告 |

任务 YAML 负责采一次推理，`monitor.root` 指向同级 `node/`。节点规则在 `watch start --config` 启动时固定，两个任务共享同一组阈值。程序只看见所选物理芯片，脚本和 YAML 内均使用逻辑 `npu:0`。校验器会核对任务报告中的逻辑与物理设备映射。业务暂停位于 `flagprof.scope("measure")` 内，因此有持续心跳时也能判断执行是否推进。[一键入口](run.py) · [退出、设备和证据核验](verify.py)

## 手动走一遍相同入口

在一个新建的工作目录放入本目录的 `workload.py`、`task.yaml` 和 `watch.json`。在第一个终端启动节点会话。以下命令沿用物理芯片 4。

```bash
export ASCEND_RT_VISIBLE_DEVICES=4
python3 -m flagprof watch start --root node --vendor ascend --devices 4 --config watch.json
```

第二个终端进入相同目录，使用同一 Python 环境。`watch status` 的 JSON 中 `status` 为 `running` 后执行 YAML。暂停组仅覆盖目标脚本的场景参数。

```bash
export ASCEND_RT_VISIBLE_DEVICES=4
python3 -m flagprof watch status --root node
python3 -m flagprof run task.yaml --check
python3 -m flagprof run task.yaml --out normal
python3 -m flagprof run task.yaml --set 'target.command=["python3","-B","workload.py","pause"]' --out pause
```

一键入口从每个 `summary.json` 的 `type=store` 产物取得路径，等待两份退出回执，然后给自建 watch 发送 SIGTERM 并等待子进程结束。手动运行时，可在第二个终端用相同公共接口读取回执。当两组均显示 0，回到第一个终端按 Ctrl-C 结束 watch。读取到 `None` 表示回执仍待到达，可稍后再次查询。

```bash
python3 - <<'PY'
import json
from pathlib import Path
from flagprof.store import StoreView
for job in ("normal", "pause"):
    summary = json.loads((Path(job) / "summary.json").read_text())
    run = next(a["path"] for a in summary["artifacts"] if a["type"] == "store")
    with StoreView(run) as view:
        print(job, next((r["returncode"] for r in view.iter_diagnostic_coverage() if "returncode" in r), None))
PY
```

关闭 watch 后从同一目录生成收尾报告和重放。

```bash
for job in normal pause; do
  store=$(python3 -c 'import json,sys; print(next(a["path"] for a in json.load(open(sys.argv[1]))["artifacts"] if a["type"]=="store"))' "$job/summary.json")
  python3 -m flagprof report "$store" --out "$job-final"
done
python3 -m flagprof report node --out node-report
python3 -m flagprof watch replay node --out replay
```

用 `python3 /path/to/runtime-diagnosis/verify.py . --device 4` 复核上述结果。校验要求两次测量都有执行覆盖、芯片身份匹配且目标以 0 退出，正常组无业务告警。暂停组须有同一条进度停滞告警的打开和解除修订，目标暂停期间请求数保持一致，之后继续增加。时差由实测时钟计算，随采样和消费进度变化。实际耗时以及检查失败的命令请查运行目录的 `commands.jsonl` 和对应日志。

## 一次实机验收

2026-11-26 使用 Ascend910_9382 物理芯片 4、torch 2.6.0、torch_npu 2.6.0.post5 和 CANN 8.5，在 FlagPerf 提交 `7073c8e1` 执行一键入口，墙钟 72.009 s。正常组 YAML 用时 31.107 s，完成 95 次请求。暂停组 YAML 用时 31.336 s，完成 50 次请求。两组各有 19 次有效执行心跳，退出回执均为 0。

暂停实测 9.000 s，暂停开始 4.705 s 后首次检出，目标继续执行后 1.855 s 登记解除。4 个原始证据引用均可读，离线重放逐对象匹配 2 条线上修订。节点会话记录 258 条原始 counter 事件、零次中断，正常收尾。两份任务重绘分别用时 0.701 s 和 0.717 s，节点报告 0.554 s，重放 0.213 s。
