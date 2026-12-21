# 910C · 12-16 共享层改动后的真机 T1-re 复跑证据（2026-12-21，收尾清单 T4）

**结论**：**零回归**（与 10-14 / 10-27 基线逐项一致）—— 离线自检 **92 / 0 / 2** · smoke **52 / 0** · 契约不变式 **4/4 且 `rc=0`**（`CONTRACT_INVARIANTS_PASS`）· 职责审计 78 项 **OK 73 / FAIL 0 / SKIP 5**（`DUTY_RESPONSE_PASS`，C13 = 10.755 ms）· 扩展键探针 **`HANDLE_EXT_PROBE_PASS 5/5`**。

## 1 时间与环境（实测）

| 项 | 值 |
|---|---|
| 时间 | 2026-12-21 15:47–15:53 CST（`npu1-27`，10.120.72.27；SSH 别名 `910C`；本次为用户通知「已恢复 910C 网络连接」后的第一轮） |
| 连通性 | 五台 22 端口均 open（10.120.72.23/25/27/31/32）；本轮只用 `npu1-27`（10.120.72.27）。其他四台以本地 key SSH 仍 `Permission denied`（未使用其他四台） |
| 镜像（910C 上现有） | `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-arm64`，image id **`sha256:e13a15d0d02b…`**（与 10-27 / 11-03 同一发布物；**v4 / v2 新镜像不在本机**，见 §5） |
| 解释器 | 容器内 `python3` = **3.11.15**，torch **2.10.0+cpu**，torch_npu **2.10.0** |
| 代码 | 本地协作仓 `kistich/device-context` HEAD `53023b3`（= `dev-1.0` `1406550` 同树，含 12-16 共享层改动）打成 `/tmp/dc_proto_910c_20261221.tgz` → 910C 宿主 `/home/hliu553/dc_t1re_20261221/prototype`（tar 解包时 `LIBARCHIVE.xattr` 警告无害） |
| 版本自证 | `sha256(base.py)` 前 16 位 = **`3b67f2ae5ff71af4`** · `_ledger_put` 命中 **7** · `cid is not None` **3** · `_o=native_stream` **2** · 审计 `@item(` **78** · `_KNOWN_BACKENDS = ("ascend", "kunlun", "cambricon", "ppu", "biren")` · `HANDLE_EXT_KEYS = ("usage_label", "owning_stream")` |
| 容器 | `dc-t1re-20261221`：`--privileged`、`--network host`、`--shm-size 64g`、挂 `/dev/davinci6` `/dev/davinci7` + manager/svm/hdc、挂 `/usr/local/Ascend/driver` rw、`-v /home/hliu553/dc_t1re_20261221:/workspace`、`TORCH_DEVICE_BACKEND_AUTOLOAD=0` |
| 选卡 | 运行前 `npu-smi info` 进程段：**NPU 0/1/2/6/7 有他人 `rayRayWorkerP`**（NPU0 chip1 另有 `java`）、**NPU 3/4/5 `No running processes found`** ⇒ 取 davinci6（NPU3 chip0）。`ASCEND_RT_VISIBLE_DEVICES=6` 时容器内 `torch.npu.device_count()=1`、`get_device_name(0)=Ascend910_9382` |

## 2 复现步骤

```bash
# 宿主（npu1-27）
mkdir -p /home/hliu553/dc_t1re_20261221 && tar xzf dc_proto_910c_20261221.tgz   # prototype/
IMG=flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-arm64
docker run -dit --name dc-t1re-20261221 --privileged --network host --shm-size 64g \
  --security-opt label=disable -v /usr/local/Ascend/driver:/usr/local/Ascend/driver:rw \
  -v /home/hliu553/dc_t1re_20261221:/workspace \
  --device /dev/davinci6 --device /dev/davinci7 \
  --device /dev/davinci_manager --device /dev/devmm_svm --device /dev/hisi_hdc \
  -e TORCH_DEVICE_BACKEND_AUTOLOAD=0 $IMG sleep infinity
docker exec -i -e DEV=6 -e PYTHONDONTWRITEBYTECODE=1 dc-t1re-20261221 bash -s < t1re_910c_20261221_in.sh
# 脚本内各段（cwd=/workspace/prototype，环境 DC_BACKEND=ascend DC_ROOT=/workspace/prototype DC_OUT_DIR=/workspace/out ASCEND_RT_VISIBLE_DEVICES=6）：
#  [0b] python3 -u scripts/backend_offline_check.py --backend ascend
#  [1b] python3 -u runtime/smoke_runtime.py --backend ascend
#  [2]  python3 -u runtime/conformance/runner.py --backend ascend --cases contract_invariants --out out/t1_coninvariants_ascend_20261221.json
#  [3]  python3 -u scripts/duty_response_audit.py --backend ascend --out out/t1_duty_ascend_20261221.json
#  [4]  python3 -u probes/probe_handle_ext_keys.py
```

### 2.1 ⚠️ 本轮踩到的环境事实：非 `--privileged` 容器拿不到设备（11-03 已登记，今日复现）

首轮用非 privileged 容器（同样只挂 davinci6/7，与 10-27 容器同配置）跑：`acl.init rc=500000`、`acl.rt.get_device_count()=(0, 507899)`、`torch.npu.device_count()=0`，`get_device_name(0)` 抛 `AssertionError: Invalid device id`（日志 `Failed to obtain the console log level … Different containers share the same device`）。

- 与 **11-03 `weakref_check` MANIFEST §E** 同一事实：宿主 10-24 21:41 重建设备节点后，**非 privileged 容器拿不到 910C 设备**（报错形态酷似「卡坏了/被占」）。
- 处置：重建容器加 `--privileged` ⇒ `acl.init=0`、`get_device_count()=(16, 0)`；`ASCEND_RT_VISIBLE_DEVICES=6` 后 `torch.npu.device_count()=1`（只绑到 die6）⇒ 名额口径不变（只挂/只用自己那张 die）。

## 3 判据读数（与 10-27 / 10-14 对照）

| 段 | 判据 | 本轮 12-21 | 10-27 基线 | 10-14 T1-re 基线 | 结论 |
|---|---|---|---|---|---|
| [0b] | 离线契约自检 | **92 通过 / 0 失败 / 2 跳过**（rc=0） | 92 / 0 / 2 | 92 / 0 / 2 | 同 |
| [1] | smoke | **52 通过 / 0 失败**（rc=0） | 52 / 0 | — | 同 |
| [2] | 契约不变式 I1–I4 | **4/4 通过**，`CONTRACT_INVARIANTS_PASS`，**rc=0**（i1 入口覆盖 16/17） | 4/4 · rc=0 | 4/4 | 同 |
| [3] | 职责响应审计 78 项 | **OK 73 / FAIL 0 / SKIP 5**，`DUTY_RESPONSE_PASS`，rc=0；C13 = `elapsed_time=10.755 ms` · L1–L4 全 `OK` · L5 `SKIP`（未声明 `stream_priority_control`） | 73 / 0 / 5 · C13 10.474 ms | 73 / 0 / 5 | 同 |
| [4] | 扩展键探针 | **`HANDLE_EXT_PROBE_PASS 5/5`**（rc=0） | —（P800 12-21 5/5） | — | 同 |

- 未跑：推理腿 / 训练腿（本轮 T4 口径只要求 T1-re 四段；且模型资产在 `/mnt/raid/hliu553` 已随 RAID 重建清空，干净副本在 `/tgm_rent_data/data/hliu553/migrate_20261021/raid_hliu553/models/Qwen3-Embedding-0.6B`，需要时再挂）。
- 附注（判据之外）：`env_probe_20261221.log` 记录容器 / 版本自证 / `npu-smi` 进程表原文（指令 `npu-smi info` 在容器内不可用，是正常的「can not use command」）。

## 4 文件索引

| 文件 | 内容 |
|---|---|
| `offline.log` | 离线自检全量（末行 `离线自检结果: 92 通过 / 0 失败 / 2 跳过`） |
| `smoke.log` | smoke 全量（`=== 结果: 52 通过 / 0 失败 ===`） |
| `t1_coninvariants_ascend_20261221.{log,json}` | 契约不变式 I1–I4（`=== 汇总: 4/4 通过 ===` · `结论: CONTRACT_INVARIANTS_PASS`） |
| `t1_duty_ascend_20261221.{log,json}` | 职责审计 78 项（`OK 73 / FAIL 0 / SKIP 5` · `DUTY_RESPONSE_PASS` · C13 行） |
| `probe_handle_ext_keys.log` | `HANDLE_EXT_KEYS` 探针 P1–P5（`HANDLE_EXT_PROBE_PASS 5/5`） |
| `env_probe_20261221.log` | 时间 / 容器 inspect / python+torch 版本 / 版本自证 / `npu-smi` 进程表 |

## 5 ⚠️ 未做项与阻塞（如实）

- **T2（v4 训练镜像功能用例）／T3（v2 推理镜像功能用例）／T6（FlagGems 复测）未做**：**本机 docker images 内没有 `v4` / `v2` 镜像**（`docker images --no-trunc` 查 image id `9d3b597d…` / `69db39d9…` 均无命中；本机只有 v3 血统的 `e13a15d0d02b` = 上述镜像）。两镜像的离线归档在构建机 `910c-11`（`npu1-11`，10.120.72.11；`/mnt/raid/user_cache/xliu969/ascend-infer-vllm-v2-archive/` 等），**本机无外网**（harbor / github / hf-mirror 全部 `http=000`），且从 `npu1-27` 或本地 ssh `hliu553@10.120.72.11` 也 `Permission denied`。
- **T6 文档依据句待改**：`docs/CHIP_COMPAT_MATRIX_20261104.md` §3.1d 的 910C 替代库格仍写「启用后真实前向编译期失败（缺 `shmem`）」—— v4 训练镜像已固化 `cann-shmem 1.6.0`，该依据过期；按清单先只改依据句、**不擅自改 ✅/🟡**，实测待镜像。
- 本机现有镜像的 `shmem` 仍缺（`find_spec('shmem')=None`；`flag_gems 0.0.0+f7ae8e6b934a`、`flagtree 0.6.0+ascend.git15ec1a6c`），故 T6 复测无法在本镜像上做。
