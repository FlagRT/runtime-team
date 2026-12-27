# evidence —— kunlun-infer-vllm v2 固化与首发环境的原始证据

机器：P800-C（昆仑芯 P800 共享机）。记录日期 2026-12-27。本目录只新增不覆盖。

| 文件 | 是什么 |
|---|---|
| `build-log.txt` | 镜像构建全程日志，含构建期自检的输出（父镜像身份、补丁生效、三个包的版本与加载位置） |
| `baseline-export.txt` / `baseline-check.txt` | 首次镜像基线导出与核对（未给 `--env-current` 的那轮） |
| `env-image-baseline-export.txt` / `env-image-baseline-check.txt` | 声明 `env_current` 后的镜像基线导出与核对 |
| `env-baseline-export.txt` / `env-baseline-check.txt` | 运行环境基线导出（`--require-clean`）与核对 |
| `env-strict-start.txt` | `up.sh env/v0 --strict` 的装前 / 装后两轮核对与启动 |
| `env-incontainer-imports.txt` | 运行环境内按固化物口径（`PYTHONPATH` 置空 + `-I`）实读三个固化包的版本与加载位置 |
| `env-incontainer-plugin-line.txt` | 运行环境内实读插件补丁那一行的原文 |
| `summary.json` / `imports.json` / `smoke-log.txt` | 固化形态冒烟（无设备、无挂载、无网络）的机器可判结果、加载证据与原始日志，含父镜像对照 |
| `host-owners-before.txt` / `host-owners-after.txt` | 宿主工作副本内非本人属主条目的跑前 / 跑后对照快照 |
| `entrypoint-126-probe.txt` | 镜像 `Entrypoint=["/bin/bash"]` 不带 `-c` 时退出码 126 的三态实证（不给 `-c` / 给 `-c` / 显式覆盖 entrypoint），父镜像与本镜像各一组 |
| `xpu-smi-after.txt` | 收尾后的卡状态全文 |

卡：本轮无真卡负载（固化形态冒烟无设备映射，首发环境只跑生命周期进程）。卡 7 在开工与收尾两次读数
都是 0 MiB / 0%，为下一轮真卡验收保留。`xpu-smi-after.txt` 里另有两张卡上的他人进程，与本轮无关。

真卡全量验收（KV 卸载五判据重跑、真实 vLLM 服务端到端）本版本尚未进行，届时另落
`../evidence/baked-<日期>/`。
