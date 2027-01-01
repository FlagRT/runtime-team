# pre-baked-20261227 —— 推理腿固化前同机同卡对照读数

- **机器 / 卡**：P800-C，宿主卡 7（`XPU_CARD=7`；选卡依据同训练腿）。
- **环境**：`../../env/v1`，`dev/lib/up.sh --strict`；挂载锚 FlagMemory 由
  `dev/lib/baseline.py load` 切回基线声明的 58e60a94929e（未改基线锚）。
- **内容**
  - `connector-case-run.log` / `connector-case.rc` / `connector-case-summary.json`：
    `dev/memory/cases/connector-kunlunxin/run.sh` 单入口整轮，退出码 0，`overall: PASS`，判据三件 5/5。
    summary 为该次运行产出的副本（样例目录内的历史 summary.json 未被改动）。
  - `junit-*.xml` / `pytest-*.log` / `fm-version.txt`：判据三件的机器可判结果与原始日志。
  - `pkg-surface.log` / `pip-list.txt`：容器内目标解释器实测包面。
  - `E2-pooling-grep.log`：池化缺陷实证 grep 原始命中（`AsyncGPUPoolingModelRunnerOutput`）。
  - `enoexec-probes.log`：该镜像四次最小启动探针的原始退出码与 stderr。
  - `up-strict.log` / `up-strict.last-check.json`：严格启动过程与机器可判核对结果。
  - `xpu-smi-before.txt` / `xpu-smi-after.txt`：样例自带的用卡前后读数。
