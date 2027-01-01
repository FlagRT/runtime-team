# 对照口径

沿用 910C 对应功能和判据。昆仑芯的事件分类、时钟和设备计数器由自身适配器解释，计数仅在同组输入与相同采集配置下核对。

## F01 单卡推理 Profiling

与 910C 一样，核查模型、三次前向、完整采集、有效时长、关联原因、离线恢复及白名单命中。P800-C 两组均有计算事件且覆盖 28 层，经 `FlagPerf 2bd521ff` 修复最终前向窗口与模块作用域兜底归因后，上层归因率达到 98.22% / 98.25%（按时长 98.72% / 98.85%），`<root>.forward` 内 28 层内核全部已关联。原生与组件组的设备时长按记录累加，可能含重叠，两组所用团队基座也不同，不能据此推断加速比。[结果与判据](../../cases/profile-kunlunxin/REPORT.md)

## F02 逐层精度

沿用 910C 跨精度对照与 BF16 白名单开关对照的完整配对判据。P800-C 跨精度组采用 `runner.numerics: reference`，配对全部 145 个张量与 31 个层边界，`FlagPerf 2bd521ff` 原生将跨精度浮点 `aten::to.dtype` 转换与同源无操作转换来源纳入预期语义，总体与算子面板均为 `comparable` / `ok`，104 行标为 `replay_cross_precision`（与同精度算子隔离回放明确区分）；组件组完整配对 194 个张量与 31 个层边界，余弦相似度用于描述差异幅度。[结果与判据](../../cases/oracle-kunlunxin/REPORT.md)

## F03 停滞诊断与重放

沿用 910C 的正常组、9 秒暂停组、1 秒采样与 3 秒无进展阈值。P800-C 通过兼容管理库关联设备，按同一任务时间轴核对状态转换。检测及解除的读数包含采样等待时间。[结果与判据](../../cases/runtime-diagnosis-kunlunxin/REPORT.md)

## F04 双卡通信

P800-A 采用 `BKCL_INFERENCE=1`，沿用 910C 对模型调用、控制调用和双端设备计时的分开核验。BKCL 与 FlagCX 均为 `linked`，两端按模型通信组及序号逐次对齐。每次取两端设备耗时的绝对差，再对 168 次取中位数，前向均值单列。[结果与判据](../../cases/comm-tp2-kunlunxin/REPORT.md)

## F05 设备遥测

按 910C 的跨容器采集方法，使用进程身份、设备 UUID 和时间窗口交叉核对。P800-A 的计数器取自昆仑芯兼容管理库，标签沿用产品中的原始字段名。[结果与判据](../../cases/telemetry-kunlunxin/REPORT.md)

## F06 组件对照与算子重放

与 910C 一样按性能对照、精度对照、固定输入重放三步验证，核对重放调用键与两侧性能记录。P800-A 在 pow 上观测到同输入差异，softmax 的同输入结果一致。[结果与判据](../../cases/components-replay-kunlunxin/REPORT.md)

## B1 Base Benchmark

与 910C 同样分别核验适用项、静态跳过、测量读数和监控工件。P800 的 10 项适用测量均有正值、正确性证据与监控 SVG 图，原生综合结果与监控状态均为 10/10 `passed`（其中 MPI 与 P2P 执行 `qualification` 规模，容量探测采用 0.1 s 采样并要求 ≥ 1 条窗口重叠有效样本；容量使用十进制 GB，按原始 MiB 数复核释放）。团队 v3 声明原生内置，零临时补丁。[结果与判据](../../cases/base-benchmark-kunlunxin/REPORT.md)

## B2 厂商 Toolkit

沿用 910C 的厂商原生工具、测量正确性、健康观测和报告核验。P800 使用 XRE、XBLAS 及 `xpu-smi`，诊断结论以回读、契约覆盖和运行前后健康记录为准。该工具链未提供 DMI 式阈值诊断。本轮沿用 `18fa059e` 真机证据。[结果与判据](../../cases/toolkit-kunlunxin/REPORT.md)

## O1 Operation

沿用 910C 的目录、代表样本、时间线、合并门禁、诊断重放和全矩阵。P800 的 52 个算子均有通过组合，原生 PyTorch 154/154 全通；本地三次诊断均原生 `passed`，18 项设备错误全部精确归类（零未分类），团队 v3 声明原生内置零补丁。代表样本因 FlagGems 路径 2 项失败未全过，因此本格部分达标。全量结果按适用任务和原始容差统计，保留所有失败项；27 项 FlagGems 路径失败均已确认源于团队算子栈（FlagGems / XPyTorch）自身问题，并非 FlagPerf 缺陷。[结果与判据](../../cases/operation-kunlunxin/REPORT.md)
