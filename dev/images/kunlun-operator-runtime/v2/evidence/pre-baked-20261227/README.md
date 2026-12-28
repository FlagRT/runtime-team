# pre-baked-20261227 —— 训练腿固化前同机同卡对照读数

- **机器 / 卡**：P800-C，宿主卡 7（选卡依据：xpu_smi 实测 0MiB / 0%，设备探针实测可枚举可分配）。
- **环境**：`../../env/v1`，`dev/lib/up.sh --strict` 启动（装前/装后两轮核对均全绿）。
- **内容**
  - `verify-env.log` / `verify-env.rc`：`env/v1/verify-env.sh` 装置自证四项，退出码 0，四项全 PASS。
  - `pkg-surface.log`：容器内目标解释器实测包面（解释器绝对路径 + purelib + 各组件版本与落点）。
  - `up-strict.last-check.json`：该次严格启动的机器可判核对结果。
  - `xpu-smi-at-run.txt`：取数时刻的整机卡占用读数。
- **不在本目录**：`dev/device-context/P800/probes/verify_battery.sh` 的四组对照未取到
  （该脚本硬编码 cards=6,7，本机卡 6 当时为他人进程占用 37364MiB / 86%，按用卡纪律未执行，
  亦未改脚本）。
