# baked-20261227 —— 训练腿固化后真卡验收读数

- **机器 / 卡**：P800-C，宿主卡 7（与固化前对照同机同卡；选卡依据：`xpu_smi` 实测 0MiB / 0%，
  容器内设备探针实测可枚举、可分配、`/dev/xpu7` 可打开）。
- **环境**：`../../env/v0`，`dev/lib/up.sh --strict` 启动（装前 / 装后两轮核对均全绿，rc=0）。
- **被测对象**：镜像内 `site-packages` 的三个固化包，不是挂载进来的源码；加载位置、发行包记录
  拥有关系、无同名遮蔽三项在收集前 / 执行前 / 执行后三个时点各断言一次。
- **内容**
  - `verify-env.log` / `verify-env.rc`：`env/v0/verify-env.sh` 装置自证四项（判据自 v2 的
    `env/v1/verify-env.sh` 原样移植）+ 固化物加载位置断言，退出码 0，四项全 PASS。
  - `verify-env-baked-only.log` / `.rc`：固化形态纯净口径（空 `PYTHONPATH`、不启用 GEMM compat），
    退出码 0。
  - `imports.json` / `imports-baked-only.json`：两次运行的机器可判加载证据（三个时点）。
  - `pkg-surface.log`：容器内目标解释器实测包面（解释器绝对路径 + purelib + 各组件版本）。
  - `up-strict.last-check.json`：该次严格启动的机器可判核对结果。
  - `xpu-smi-at-run.txt`：取数时刻的整机卡占用读数。
- **搜索路径收紧的等效办法**：目标解释器为 Python 3.10，无 `PYTHONSAFEPATH` / `-P`（3.11 起才有）。
  等效办法为 `-s`（关用户站点目录）+ `PYTHONPATH` 只含本环境的两个激活项 + 脚本目录不含任何同名
  顶层模块；其在进程内确已生效由 `imports.json` 的 `search_path_guarded`、`no_user_site`、
  `cwd_on_sys_path`、`shadow_paths` 四个字段自证（`safe_path` 字段如实记为 `false`，
  `safe_path_supported` 记为 `false`）。
- **与固化前对照（`../../../v2/evidence/pre-baked-20261227/`）**：装置自证四项固化前 4/4 PASS、
  固化后 4/4 PASS；compiler 版本锁 `installed_compiler=7133710c0153…` 与副本
  `copy_sha256=ba58858fa8f86023ff6c6c61a44142b833545163424fb97485236c6e9614e8d3` 两轮逐字一致。
- **不在本目录**：`dev/device-context/P800/probes/verify_battery.sh` 的四组对照未取到（该脚本硬编码
  cards=6,7，本机卡 6 为他人进程占用，按用卡纪律未执行，亦未改脚本）—— 与固化前对照同一缺口，
  两轮同样未取，不影响四项判据的逐条对照。
