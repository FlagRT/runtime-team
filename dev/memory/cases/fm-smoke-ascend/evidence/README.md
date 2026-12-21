# 验收证据

当前归档的训练固化镜像池冒烟记录为 **PASS（3/3）**，失败、错误、跳过均为 0。
[机器可判结果](summary.json)记录该次验收使用的运行环境和镜像基线。

原始产物完整保留。[JUnit](junit.xml)记录逐条用例，[pytest 日志](pytest.log)记录测试输出，
[加载位置证据](imports.json)记录收集前与用例执行前两次核对。验收范围见[样例报告](../REPORT.md)。

原始文件按字节全量归档。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| [junit.xml](junit.xml) | 599 | `824a71ab12e20b6b8b0b321a24b2d671b0feb97adc68b7f201394fec713cd22d` |
| [pytest.log](pytest.log) | 7712 | `d28bb6cf48e11b9beef3140c400014fc285a5e16e5a3693044446b0c8e294027` |
| [imports.json](imports.json) | 7500 | `b893c968001ceabb488169413120e32636ff6c3f11a83c862ce55e00bd6fa68b` |

## 宿主侧原始记录

本节原件来自 910c-11 的 `/tmp/fm-smoke-ascend-20261218-213942-wzZOCO`。源目录的三份 pytest 产物与上述仓内文件逐字节一致，
两组证据属于同一次运行。宿主文件按字节全量归档。完整入口日志记录 `docker inspect --format`
提取的样例容器实际镜像 ID 和原始判定行 `overall: PASS`。挂载记录保留同一容器的格式化
`docker inspect` 输出。本次运行保存的 inspect 细节止于镜像 ID 和挂载目标、读写属性。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| [完整宿主入口日志](host/run.log) | 11298 | `79fa110a17227cf8af72d7c149b9e736fa00c0d5cb3123f4ce6a2842192ff501` |
| [样例容器挂载目标与读写属性](host/mounts.txt) | 122 | `b3983dc244c6f2f70bc7c9a992cf6a694b69e69f2d4f9827fddd76d3346065e3` |
| [die 2 开设备探针](host/device-probe-die-2.log) | 81 | `62a15a7eb521fdee06d76bd956b1eef5792cfb1df02c26ca47e00e5c564e6812` |
| [die 7 开设备探针](host/device-probe-die-7.log) | 81 | `ed5feeb19a136cf1214f7d165f59960e15a84e5be84a3fae545ce0e27b7f8c86` |
| [执行前宿主设备读数](host/npu-smi-before.txt) | 8541 | `c9b36399cb0f590560cddcaf81125f08364152cff90e90e307feaba54497d622` |
| [清理后宿主设备读数](host/npu-smi-after.txt) | 8541 | `0214a2535436dd7727461e7b52d1c1f53bc984136e69615035bdbbb286f6eb91` |
| [执行前容器 ID 与名称快照](host/docker-before.json) | 982 | `f7febe7adaeb17f4b40470ed32afdbe39854a971346875909d4698854a1af257` |
| [本次样例启动的 Compose 叠加配置](host/compose.case.yml) | 304 | `c29a878bf88d0d526f410b838dbd122d21da49b1526cc1e2ac83db2bc192a073` |

## 发布提交门禁复核

使用同一固化镜像、运行环境与原功能判据在 die 2 和 die 7 复跑。错误提交在设备探针前拒绝执行，退出码为 2，
见[拒绝日志](source-gate/wrong-release.log)。正确发布提交的入口退出码为 0，判定行 `overall: PASS`。
运行结果为 3/3，失败、错误、跳过均为 0。见[结果](source-gate/summary.json)、[入口日志](source-gate/run.log)、
[容器实际镜像 ID 与挂载](source-gate/container-inspect.json)及[原始产物校验值](source-gate/SHA256SUMS)。
本节的独立复跑记录与上文的原始验收各自成套。
