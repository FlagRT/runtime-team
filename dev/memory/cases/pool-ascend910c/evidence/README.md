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
