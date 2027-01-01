# MANIFEST · BR_0 恢复后复验与收尾证据（2026-12-30）

> 原始证据目录。判读入口见 `../../docs/EVIDENCE_INDEX_BR0.md`，结论见
> `../../docs/BIREN_BR0_RECHECK_AND_BASELINE_20261230.md`。
> ⏸ 2026-12-21「年底不要求接入 ⇒ 挂起」口径不变；本目录只是证据完整性与机器可读性补正。

## 1. 坐标

| 项 | 值 |
|---|---|
| 机器 / 容器 | `Biren-1` = 123.159.196.74:38022；`dc-biren-hliu553`（`-e BIREN_VISIBLE_DEVICES=5,7`、host 网络、shm 32 GiB、`privileged=false`、不传 `--device`） |
| 定档镜像 | `birensupa-smartinfer-vllm:26.07.09-py310-pt2.8.0-vllm0.21.0-c066s001t001b24145-br1xx`；image id `sha256:081634a335d4…`；`RepoDigests=[]` |
| 宿主组件 | `biren.ko 1.12.0`（`/lib/modules/5.15.0-119-generic/updates/dkms/biren.ko`）、BIRENSUPA Driver `1.12.0.0.rc1`（Build ID 25313 / T200P001B25313，安装 2026-08-03）、container-toolkit `2.1.0` |
| 容器内 SDK | 注入 `/usr/local/birensupa/sdk/1.10.0.0-24145.lkg`，`torch 2.8.0+cpu` / `torch_br 1.8.7.20800+br1xx` / `triton 3.6.0` / Python 3.10.12 |
| 被测原型 | 协作仓 `dev-1.0` 的 `dev/device-context/prototype`（`__component_version__=0.5.0`），经 `/tmp/dc_proto_20261230.tgz` 同步进容器 `/tmp/dc_proto_20261230/prototype`；手册纪律 20 已核 `__file__` 与 `_KNOWN_BACKENDS`。`/work/dc/prototype` 的 v0.3.0 旧副本未用 |
| 收尾坐标 A | 现有容器 `dc-biren-hliu553`，`BIREN_VISIBLE_DEVICES=5,7`（`SUPA_COUNT=2`），环境注入用追加模式、工具为修后 5 文件 |
| 收尾坐标 B | 临时容器 `dc-biren-closeout2-20261230`（同镜像、同网络/shm 参数、`devices=[]`、`-e BIREN_VISIBLE_DEVICES=5` 单卡、`SUPA_COUNT=1`），跑完即 `docker rm -f`；既有容器未停、未重建 |
| 时间 | 上午初期探测 10:47–11:16；恢复后复验 14:15–14:46；收尾 A/B 16:30–16:50（CST） |
| 宿主工作区 | `/home/hliu553/dc_probe_20261230/`（完整日志与脚本）；容器内输出 `/tmp/dc_proto_20261230/out_recheck_20261230/`、`out_closeout_20261230/` |

## 2. 复现入口（宿主侧脚本，均在宿主工作区）

| 脚本 | 作用 |
|---|---|
| `preflight_env.sh` | 手册第 0 步环境普查（`OUT=…/preflight bash … --vendor biren`） |
| `stack_and_card.sh` | 手册第 1/2 步厂商栈判别、依赖链、最小算子 |
| `verify_conformance.sh` | 离线自检、smoke、conformance 13 例、推理 6 例 |
| `recheck_p1.sh` / `recheck_p2.sh` / `recheck_p3.sh` | 复验批 1/2/3（批 3 只在 /tmp 副本改工具兼容判断，两仓未改） |
| `recheck_ab.sh` / `pp_ab.sh` / `closeout_in.sh` | C5 与多流 A/B 交替、PYTHONPATH 覆盖/追加对照、收尾批执行体 |

**环境注入纪律**：容器内必须先 `source /usr/local/birensupa/br_container_tools/brsw_set_env.sh --not-set-env-if-already-set`，
它注入的 `PYTHONPATH` 含 SDK 的 `sulib/lib`（`br_generator` 所在目录）等四项：
`tensor-engine/python`、`tensor-engine/python/tvm/python`、`sulib/lib`、`python`（均在
`/usr/local/birensupa/sdk/1.10.0.0-24145.lkg/` 下）。
设原型路径时须**追加**而非覆盖（`export PYTHONPATH=<prototype>:$PYTHONPATH`），
否则 `import br_generator` 报 `ModuleNotFoundError`，SUDNN 编译期报
`Failed to init python` → `[Kernel] FAILED to compile` → `SudnnPlanBuilder.h:667 ErrorCode: 6`。
**但 A/B 交替显示覆盖/追加不是稳定因果**（C5 `FAIL→OK→OK→OK`、多流 `8/8→7/8` 不单调），
故只把「追加」记为正确的执行参数，不把「覆盖」记为唯一根因；详见报告 §4。

## 3. 文件命名与留档纪律

- `confinfer6.*` 与 `stack_survey_20261230.log` 是为对齐证据矩阵文件名正则的**逐字副本**，
  原名 `conf6.*` / `stack_and_card_20261230.log` 同时保留；内容未改动任何判定。
- 失败轮原样留档：上午 420s 超时日志、no device 原文、工具侧 py3.10 失败轮，均不删除、不覆盖。
- 只改执行参数（`-u` 不缓冲、命令时限、PYTHONPATH 追加）与工具兼容判断，**不改判据**。
- `*.log` 由 `../.gitignore`（`BR0/probes/.gitignore`）的 `!*.log` 例外纳入版本库。
