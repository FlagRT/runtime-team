# baked-20261227 —— 昆仑芯推理腿固化后真卡验收读数

- **机器 / 卡**：P800-C，宿主卡 7（与固化前对照 `../../../v1/evidence/pre-baked-20261227/` 同机同卡，
  **全程未换卡**；选卡依据：`xpu-smi` 实测 0MiB / 0%，容器内设备探针实测可枚举、可分配、
  `/dev/xpu7` 可打开，见 [`m3-connector/device-probe.txt`](m3-connector/device-probe.txt)）。
- **环境**：`../../env/v0`，`dev/lib/up.sh --strict` 启动，装前 / 装后两轮核对均 `[PASS]`，rc=0
  （[`m3-connector/up-strict.log`](m3-connector/up-strict.log)）。
- **被测对象**：镜像内 `site-packages` 的三个固化包与镜像内 `/workspace/vllm-plugin-FL`，
  **不是挂载进来的源码**。

## 固化物口径（每个 `docker exec` 都带 `PYTHONSAFEPATH=1` 与空 `PYTHONPATH`）

- 目标解释器为 **Python 3.10.18，无 `safe_path` 标志**（3.11 起才有）。按训练腿同一口径，
  `safe_path` 如实记为 `false`、`safe_path_supported` 记为 `false`，搜索路径收紧用 `-s`
  （关用户站点目录）+ 空 `PYTHONPATH` + 脚本目录不含任何同名顶层模块；在进程内确已生效由
  `imports-*.json` 的 `search_path_guarded` / `no_user_site` / `cwd_on_sys_path` /
  `shadow_paths` 四个字段自证。`PYTHONSAFEPATH` 环境变量实测值记在 `pythonsafepath` 字段（`"1"`）。
- 加载位置断言脚本 `baked_origins.py` 自训练腿
  `dev/images/kunlun-operator-runtime/v3/env/v0/baked_origins.py` **逐字移植**（md5 `1155dcd2…`
  两边一致，未改一行；该腿与本腿的三个固化包同名同模块）。
- 两个必需时点（**收集前 `before_import`** / **用例执行前 `before_checks`**）在每一次运行里都
  断言通过：三个包都来自镜像内 `site-packages`、都由发行包记录拥有、`shadow_paths: []`。

### 判据与 import 路径的互斥（**分两段跑、都落档，判据一字未改**）

FlagMemory 判据套件自己的 `tests/conftest.py` 有一行
`sys.path.insert(0, str(REPO_ROOT))`（"允许在未 pip install -e . 的情况下直接 pytest"），
它在 **collection 阶段** 把 FlagMemory 仓根放进 `sys.path`。这就是 ENV-SPEC 意义上的同名遮蔽路径，
与"全程 `shadow_paths: []`"互斥，**不是本次固化引入的**，也不能靠改判据消除。

| 段 | 文件 | `PYTHONPATH` | 三个时点 |
|---|---|---|---|
| **A 段（固化物纯净口径）** | [`m3-connector/imports-baked-only.json`](m3-connector/imports-baked-only.json)、`baked-only.rc`（rc=0） | 真·空 | 两个时点全绿，`shadow_paths: []` |
| **A+B 段（判据执行口径）** | `m3-connector/imports-{offload,backend,tiermgr}.json` | 真·空（本环境 `mounted_repos: {}`，无任何必需激活项） | `before_import` / `before_checks` 全绿且 `shadow_paths: []`；`after_checks` 记到判据自己 conftest 插入的 `/case-src/FlagMemory` 一条 |

A+B 段 `after_checks` 这一条即便存在，三个包的 `origin` / `loaded_file` 仍逐字是镜像内
`site-packages`：判据运行期用的是固化包。关键次序也可自证 —— `before_checks` 时点已经
`import flagmemory` 完毕（来自镜像），conftest 那行插入发生在其后，`sys.modules` 里已是固化包。

## 内容

### `m3-connector/` —— M3 · KV 卸载五判据（ADR-0038 §3.5）

- 判据三件逐字沿用样例容器侧执行体的 pytest 形态
  （`-m realcard -p no:cacheprovider <文件> [-k xpu] -v --junitxml=…`，
  见 `dev/memory/cases/connector-kunlunxin/scripts/run_connector_realcard.sh`）；
  判据文件取自 FlagMemory 挂载锚声明的 commit `58e60a94929e`（`docker cp` 进 `/case-src`，
  **不挂进 `/workspace`**，以免遮蔽镜像自带的已打补丁插件树）。
- `rc-offload.txt` / `rc-backend.txt` / `rc-tiermgr.txt`：三件判据各自的 **pytest 退出码，全为 0**。
  包裹进程退出码为 1，来源**只**是上表 `after_checks` 那一条，不是判据失败。
- `junit-*.xml` / `pytest-*.log`：机器可判结果与原始日志。
- [`summary.json`](m3-connector/summary.json)：由样例自带 `scripts/junit_to_summary.py`
  **原样**生成，`result: PASS`、`counts 5/5`、`flagmemory_installed: 0.3.0`、
  `image.id` 为新镜像 `sha256:672ec5d0…`。
  ⚠️ 该脚本把 `env.dir` 写死成 `dev/images/kunlun-infer-vllm/v1/env/v1` 字面量；本次实际环境是
  `v2/env/v0`（同一文件里的 `image.id` 与 `mounted_repos: {}` 即可分辨）。未改脚本。
- `pkg-surface.log`：容器内目标解释器实测包面（解释器绝对路径、`purelib`、各组件版本、
  `vllm_fl` 解析到 `/workspace/vllm-plugin-FL/vllm_fl/__init__.py`）。
- `fm-version.txt`：空 `PYTHONPATH` 下 `import flagmemory` 实读 `0.3.0`（固化包，非挂载源码）。
- `up-strict.log` / `.rc` / `.last-check.json`、`device-probe.txt`、
  `xpu-smi-before.txt` / `xpu-smi-at-run.txt`、`docker-ps-before.txt`。

### `pooling-fix/` —— 池化修复的功能级验证（本轮新增）

依据缺陷包 `dev/issues/vllm-plugin-fl-pooling-dispatch/` 自带的复现脚本
`assets/minirepro_pooling_dispatch.py`（宿主侧单入口 `run.sh`），**未另造判据**。

| 对象 | 怎么跑 | 结果 |
|---|---|---|
| **新镜像** `sha256:672ec5d0…` + `v2/env/v0` | 容器侧执行体逐字照搬（同样的三个回环变量 `export` + 同样的 `--model` 实参），脚本 `docker cp` 落盘后执行 | rc=0，`repro: NOT_REPRODUCED - EMBED_OK, dim= 1024`，`overall: PASS` |
| **父镜像** `sha256:e180a0dd…` + `v1/env/v1` | 缺陷包**自己的宿主侧单入口** `run.sh` 原样执行（`XPU_CARD=7`） | rc=1，`repro: CONFIRMED`，`overall: FAIL`，报错栈帧逐字命中 `worker.py", line 852, in execute_model` / `assert isinstance(output, IntermediateTensors)` |

两边同机（P800-C）同卡（7）、同一份模型目录
（`/data2/xliu969/scratch-bugverify/Qwen3-Embedding-0.6B`，缺陷包 README 登记的既有副本）。
缺陷包自身的 `assets/evidence/` 未被改动：`run.sh` 本轮新写出的 `summary.json` 已另存为本目录的
[`pooling-fix/parent-image-summary.json`](pooling-fix/parent-image-summary.json)，
缺陷包目录已还原到提交态。

### `m4-e2e/` —— M4 真实 vLLM 服务端到端：**未执行，停在模型权重门**

见 [`m4-e2e/entry-and-model-probe.txt`](m4-e2e/entry-and-model-probe.txt)。入口实查确认存在：
`dev/memory/cases/e2e-vllm-kv-offload-kunlunxin/run.sh`（唯一单入口，经 `scripts/host.py`）。
入口声明的 Qwen2.5-1.5B 权重**不在 P800-C**，在 **P800-D** `/data2/xliu969/models/Qwen2.5-1.5B`
（2.9G，九个文件齐全）。本轮未取权重、未下载模型，M4 未跑。

## 与固化前对照（`../../../v1/evidence/pre-baked-20261227/`）

| 项 | 固化前（父镜像 + `v1/env/v1`，挂载源码） | 固化后（新镜像 + `v2/env/v0`，镜像内固化包） |
|---|---|---|
| 判据三件总数 / 通过 | 5 / 5 | 5 / 5 |
| `overall` | PASS | PASS（`summary.json` `result: PASS`） |
| `flagmemory` | 0.3.0（挂载锚 `58e60a9` 的 `PYTHONPATH` 源码） | 0.3.0（镜像内 `site-packages` 发行包） |
| 五个用例名 | 逐字同名，全 pass | 逐字同名，全 pass |
| 池化缺陷 | 仍命中（`E2-pooling-grep.log` 为 grep 实证） | **不再复现**（本轮升级为功能级实证：`EMBED_OK, dim= 1024`） |

<!-- changelog
2026-12-27  新建：推理腿固化后真卡验收第一轮（R7）。M3 五判据 5/5、池化修复功能级双向实证
            （新镜像不复现 / 父镜像仍崩）；M4 端到端因 P800-C 无 Qwen2.5-1.5B 权重未执行。
-->
