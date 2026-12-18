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
