# flagmemory-pool · 显存池真卡实测证据（昇腾 910C）

> 本目录 = 显存池组件（FlagMemory）在昇腾 910C 单芯片受控配置下的实测证据**脱敏副本**；原始证据私有保留，不随本目录公开。环境与版本事实见 [env.baseline.yaml](env.baseline.yaml)（字段依 [ENV-SPEC](../../../ENV-SPEC.md) §3.2 mounted_repos 口径）；逐文件「私有原件 / 公开副本」sha256 对照与脱敏分类计数见 [checksums.json](checksums.json)。
> 入仓前泄漏核查（IP / 主机名与家目录 / 账号形态 / 口令与密钥形态四类）：本批命中仅自家家目录与账号名，已按占位符脱敏（`/home/<user>`、`<user>`）；无 IP、无主机名、无密钥形态命中。
> （2026-11-06 追加集 `ppu-tier-closeout-536bf3b/`：前 5 件四类零命中；ab-* 3 件含真机内网 IP / 主机名 / 账号共 7 处，已占位符脱敏（`<host-ip>`/`<host>`/`<user>`），环回与绑定通配地址 `127.0.0.1`/`0.0.0.0` 为服务日志通用形态、非机器标识，保留。）
> （2026-11-06 追加集 `ppu-tier-closeout-536bf3b/` 泄漏核查四类零命中，无脱敏动作，原件与公开副本逐字节一致。）
> （2027-01-01 追加集 `ascend-budget-arbiter-b735479/`：泄漏核查命中 1 处自家家目录与账号名（`check-layering-final.log` 的仓根路径），已按占位符脱敏为 `/home/<user>`；无 IP、无主机名、无口令与密钥形态命中。）
> （2027-01-02 追加集 `ascend-fragmentation-529c29f/`：泄漏核查命中 1 处自家家目录与账号名（`check-layering-final.log` 的仓根路径），已按占位符脱敏为 `/home/<user>`；无 IP、无主机名、无口令与密钥形态命中。）

## 证据集

| 集 | 日期 | 池代码（FlagMemory commit） | 结论 |
|---|---|---|---|
| `ascend-pool-lifecycle-3de6d5a/` | 2026-11-04 | `3de6d5a69d8a35ed12a88bd974e746a5fb0c81d5` | 单芯片受控配置下：设备映射、4096 字节健康读写、三生命周期用例 3 通过 0 跳过 |
| `onerec-input-consume-4967c6aa/` | 2026-11-04 | `4967c6aa07df419eae54ea0e66f0863b8ac14c17` | OneRec-8B 单输入：普通输入与池输入各一次前向，末 token logits 最大绝对差 0、argmax 一致；复用 / 归还 / 销毁完成 |
| `ppu-tier-closeout-536bf3b/` | 2026-11-06 | `536bf3bb7a2b26abf4fffb2f907b4674e3fe069e` | 平头哥 PPU 真卡收尾三件：manager 端到端编排（T-8 负例 + 注册探测 + 分类 + 换出换入全链路）与真卡全套 15 通过 0 跳过；真模型 A/B（Qwen2.5-0.5B，A 基线 27.2 tok/s / B 开卸载 17.3 tok/s、store 398 块 + load 召回 DMA 实锤、**卸载往返后重放输出与首放逐字一致**）；主机回归 10 失败均环境性（ascend_profile 于正规环境 25/25 过） |
| `ppu-tier-closeout-536bf3b/` | 2026-11-06 | `536bf3bb7a2b26abf4fffb2f907b4674e3fe069e` | 平头哥 PPU 真卡收尾：manager 端到端编排（T-8 负例 + 注册探测 + 分类 + 换出换入全链路）与真卡全套 15 通过 0 跳过；泄漏核查四类零命中（无脱敏）；主机回归 10 失败均环境性（ascend_profile 于正规环境 25/25 过） |
| `ascend-tiering-assembly-4edf347/` | 2027-01-01 | `4edf347c6938682c1dfc2ae69f165b0822469cd4` | 910C die 3 真卡：分层存储管理器 E2E 异步轨套件 3 通过；装配层（池压力回收 → 管理器 → 真卡搬运）E2E 套件 2 通过（连续两轮一致）；`pool.query_capability().backend_name` 实读 `ascend`；die 3 占用 2881 → 2881 MB（与他人容器共存，未停他人容器）；泄漏核查四类零命中（无脱敏） |
| `ascend-budget-arbiter-b735479/` | 2027-01-01 | `b735479f794ec447d2e001a4f02b2502ca9b152b` | 910C die 3 真卡：预算仲裁套件 3 通过（提交终态连续两轮一致）；带 `budget_policy` 装配成功且 `.budget` 非 None、不给策略为 None；`report()` 经 `query_budget()` 取按用途在用字节（KV 4 块=8388608），`reusable_by_purpose` 六项全 None + 降级条目；按用途超支 4194304 → 按 `target_bytes` 够量即停（4 候选只换 2 块=4194304）；级二/审计对账 `evicted_bytes == tier_offloaded_bytes == 4194304`、`evicted_entries=2`、`copy_failures=0`；D2H 主机侧逐字节一致；未超支不调池不报成功；die 3 占用 2881 → 2881 MB（与他人容器共存，未停他人容器）；泄漏核查命中 1 处家目录已脱敏，余三类零命中 |
| `ascend-fragmentation-529c29f/` | 2027-01-02 | `529c29fa1c8df9693e88170646f9ff1e9fb2a994` | 910C die 3 真卡：碎片整理套件 4 通过（提交终态连续两轮一致）；带 `compact_policy` 装配成功且 `.compactor` 非 None、不给策略为 None；同请求先 `CapacityExhausted`（4194304 档无空闲块）→ `compact()` 交回 1 块 2097152 → 底座在管字节降 2097152（设备 `memory_allocated` 扣除每张量 512 记账开销后同额）→ 同请求成功可取回；二次整理 `action="none"` / `improved False` / note 含「无改善」；在用块 `block_view` 前后逐字段相等、待回收块前后计数不变（`pending_depth=1`、`pool_pending=4194304`）；`keep_reusable_bytes` 按整档保留（交回 8388608 档 1 块、整档留 2097152 档 2 块=4194304）并带 `keep_line_per_tier_granularity` 降级条目；die 3 占用 2881 → 2882 MB（与他人容器共存，未停他人容器）；泄漏核查命中 1 处家目录已脱敏，余三类零命中 |

## 已验范围声明（不冒充）

仅覆盖**单芯片受控路径与单模型输入缓冲**：不表示权重 / KV / 激活接管、多卡多 rank、生产业务负载或性能收益经过验证。主机测试不充抵芯片实测。验证叙事与配置细节见组件仓 `docs/validation/2026-11-04-ascend-pool-onerec.md`（FlagMemory dev-1.0）。

## 排除项

源码快照（`source.tar` 与 `*.py` 运行脚本）不入本目录——源码事实以组件仓提交为准；模型权重不入公开仓。
