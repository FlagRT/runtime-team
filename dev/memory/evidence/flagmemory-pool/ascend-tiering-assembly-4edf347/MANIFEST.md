# 装配层真卡验收证据（昇腾 910C，2027-01-01）

环境锚：910c-11（npu1-11）；目标 die 3（`/dev/davinci3`，NPU1/Chip1）；FlagMemory 提交
`4edf347c6938682c1dfc2ae69f165b0822469cd4`（分支 `xliu969/assembly-tiered-pool-20270101`）；
容器镜像 = 910C 现行训练腿镜像 v4 实例（image id `sha256:9d3b597d…cc`，版本事实以
runtime-team 现行锁定声明为准）；`FLAGMEMORY_REALCARD_DEVICE=3`（容器内逻辑号 3 = 物理 davinci3）。

用卡纪律：与他人空闲占位容器共存（die 3 已被 `nano-pd-link` 显式映射，未停任何他人容器）；
自己的容器一次性 `--rm`，用完删净、die 显存回落。910c-11 十六张 die 全被他人运行中容器
显式映射时，非特权 `--device` 容器 aclInit 报 507899、`device_count()==0`
（`nonprivileged-acl-507899.log`、`baseline-npu-tier-manager.log`），故取证用
`--privileged` 一次性容器点名 die 3（不加 `ASCEND_RT_VISIBLE_DEVICES`，改由
`FLAGMEMORY_REALCARD_DEVICE` 点名）。

## 结论

| 套件 | 结果 |
|---|---|
| `tests/tiering/test_npu_tier_manager_realcard.py`（既有管理器 E2E 异步轨，3 用例） | **3 passed**（17.74s） |
| `tests/assembly/test_tiered_pool_ascend_realcard.py`（装配层 E2E，2 用例） | **2 passed**（连续两轮，18.04s / 18.11s） |
| `pool.query_capability().backend_name`（设备上下文真机后端 `AscendBackend`） | `"ascend"` |

## 文件

| 文件 | 内容 | 采集命令 |
|---|---|---|
| npu-smi-before-run.txt / npu-smi-after-run.txt | 跑前 / 跑后全机占卡快照 | `npu-smi info` |
| containers-before.txt / containers-after.txt | 跑前 / 跑后运行中容器清单（9 个，逐行一致：他人容器一个未动） | `docker ps --format '{{.Names}} {{.Status}}'` |
| baseline-npu-tier-manager-privileged.log | 既有管理器 E2E 真卡套件原样输出（3 passed） | 容器内 `python -m pytest -m realcard -p no:cacheprovider tests/tiering/test_npu_tier_manager_realcard.py -v` |
| assembly-realcard-run2.log / assembly-realcard-run3.log | 装配层 E2E 两轮原样输出（2 passed，`-s` 含实测值） | 容器内 `python -m pytest -m realcard -p no:cacheprovider -s tests/assembly/test_tiered_pool_ascend_realcard.py -v` |
| probe-backend-name.log | 设备上下文真机后端建池后 `pool.query_capability().backend_name` 实读 `"ascend"` | 容器内探针：加载冻结设备包（manifest sha256 `70c0077f…`）→ `AscendBackend` → `make_ascend_profile` → `create_pool` → 读 `query_capability().backend_name` |
| baseline-npu-tier-manager.log | 非特权 `--device /dev/davinci3` 首试（3 skipped，device_count=0） | 同上，去掉 `--privileged` |
| nonprivileged-acl-507899.log | 非特权容器 aclInit 报错原文（error code 507899） | 容器内 `torch.npu.set_device(0)` |

## 占用对照（die 3 HBM，MB）

| 时点 | HBM-Usage |
|---|---|
| 开跑前（npu-smi-before-run.txt） | 2881 / 65536 |
| 既有套件基线跑后 | 2882 |
| 装配层两轮跑前 / 跑后 | 2881 / 2881 |
| 清理后（容器已删净） | 2881 |

（9 个他人容器与四个宿主进程 PID 未受影响：containers-before.txt 与 containers-after.txt 逐行一致。）

## 泄漏核查（IP / 主机名与家目录 / 账号形态 / 口令与密钥形态）

四类均零命中（日志内路径为容器内 `/ws`，无宿主家目录、无内网地址、无账号口令形态）。
