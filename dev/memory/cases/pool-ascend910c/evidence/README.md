# 验收证据

当前归档的训练固化镜像池生命周期记录为 **PASS（11/11）**，失败、错误、跳过均为 0。
[机器可判结果](summary.json)记录该次验收使用的运行环境和镜像基线。

原始产物完整保留。[JUnit](junit.xml)记录逐条用例，[pytest 日志](pytest.log)记录测试输出，
[加载位置证据](imports.json)记录收集前与用例执行前两次核对。验收范围见[样例报告](../REPORT.md)。

原始文件按字节全量归档。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| [junit.xml](junit.xml) | 1675 | `064dff823b6d9abacb953acf4a34c7c263a2672e51ee6bb912e856e4a088925a` |
| [pytest.log](pytest.log) | 7713 | `d9a965aa00f07e94ad1587fc20e9d536e3ddbeb54a602650387ad2fcf793bb48` |
| [imports.json](imports.json) | 7500 | `b893c968001ceabb488169413120e32636ff6c3f11a83c862ce55e00bd6fa68b` |

## 宿主侧原始记录

本节原件来自 910c-11 的 `/tmp/pool-ascend910c-20261218-213829-v5qCgd`。源目录的三份 pytest 产物与上述仓内文件逐字节一致，
两组证据属于同一次运行。宿主文件按字节全量归档。完整入口日志记录 `docker inspect --format`
提取的样例容器实际镜像 ID 和原始判定行 `overall: PASS`。挂载记录保留同一容器的格式化
`docker inspect` 输出。本次运行保存的 inspect 细节止于镜像 ID 和挂载目标、读写属性。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| [完整宿主入口日志](host/run.log) | 11301 | `8742228828b8f88a1ee1a8013dcba6bdb7b6527abda9da0d26a1b9783c59df2b` |
| [样例容器挂载目标与读写属性](host/mounts.txt) | 122 | `04369bd90a572e3e8a8ebbc78894e49cd07050ebd20f0efb32f65d9ac23f8eef` |
| [die 2 开设备探针](host/device-probe-die-2.log) | 81 | `62a15a7eb521fdee06d76bd956b1eef5792cfb1df02c26ca47e00e5c564e6812` |
| [die 7 开设备探针](host/device-probe-die-7.log) | 81 | `ed5feeb19a136cf1214f7d165f59960e15a84e5be84a3fae545ce0e27b7f8c86` |
| [执行前宿主设备读数](host/npu-smi-before.txt) | 8541 | `5d5b1c6e9bf6119602a78becedffa554f871a8d0ca59cbbb69846cc4598831ef` |
| [清理后宿主设备读数](host/npu-smi-after.txt) | 8541 | `7dea183ac1bb0811eeb336e48c8e490cabe9fe6b42340886bf4c1abd310120b6` |
| [执行前容器 ID 与名称快照](host/docker-before.json) | 982 | `f7febe7adaeb17f4b40470ed32afdbe39854a971346875909d4698854a1af257` |
| [本次样例启动的 Compose 叠加配置](host/compose.case.yml) | 304 | `c29a878bf88d0d526f410b838dbd122d21da49b1526cc1e2ac83db2bc192a073` |

## 发布提交门禁复核

使用同一固化镜像、运行环境与原功能判据在 die 2 和 die 7 复跑。错误提交在设备探针前拒绝执行，退出码为 2，
见[拒绝日志](source-gate/wrong-release.log)。正确发布提交的入口退出码为 0，判定行 `overall: PASS`。
运行结果为 11/11，失败、错误、跳过均为 0。见[结果](source-gate/summary.json)、[入口日志](source-gate/run.log)、
[容器实际镜像 ID 与挂载](source-gate/container-inspect.json)及[原始产物校验值](source-gate/SHA256SUMS)。
本节的独立复跑记录与上文的原始验收各自成套。
