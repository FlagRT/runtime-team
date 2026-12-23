# 910C · v4 训练镜像 / v2 推理镜像真机功能验收 + FlagGems 复测（2026-12-23）

> 收尾清单 **T2 / T3 / T6** 收口。证据目录：`910C/probes/baked_wheel_v4_v2_20261223_out/`（`MANIFEST.md` + 原始 log）。

## 0 结论

| 项 | 结果 | 读数 | 判据 |
|---|---|---|---|
| **T2** · v4 训练镜像固化 `flagos-device-context 0.4.0` 真卡功能用例 | ✅ **通过** | 最小功能用例 **8 通过 / 0 失败**（rc=0）；`up.sh --strict` 基线 PASS；镜像 `sha256:9d3b597d60b6…` | 日志有 `PASS` 且 rc=0 |
| **T3** · v2 推理镜像同款功能用例 | ✅ **通过** | 同款用例 **8 通过 / 0 失败**（rc=0）；`--strict` PASS；镜像 `sha256:69db39d9e82f…` | 同上 |
| **T6** · 910C 算子库·替代（FlagGems 系）复测 | ✅ **可替换（改判）** | v4 容器启用 `flag_gems.enable()` 后真实前向 **OK**（`last_hidden[0,0,0]=1.812500`，= vendor 同值）；逐算子对照 **304 条重放：PASS 228 / FAIL 0 / SKIP 76**；`triu` 与 `silu` 独立复验 **OK** | 11-05 的两处失败（缺 `shmem`、`triu` 编译失败）均消失 ⇒ 矩阵 910C 替代库格 **🟡→✅**（v0.14） |

## 1 背景：三条为什么等镜像

- **T2**：`docs/基座发版说明-20261218-昇腾训练.md` 已知限制「设备执行上下文与框架接入缺少功能验收」→ 解除条件＝**在 v4 训练镜像上补 ≥1 条 device-context 真卡功能用例并通过**。
- **T3**：`docs/基座发版说明-20261219-昇腾推理.md`「验收覆盖·未覆盖」：「设备执行上下文与框架接入…两个组件各自的功能用例未在本腿单列」→ **在 v2 推理镜像上补同款用例**。
- **T6**：910C 算子库·替代（FlagGems 系）🟡 的依据句在 11-04 写「启用后真实前向编译期失败（缺 `shmem`；`triu` 可独立复现）⇒ 当前不可替换」；12-21 查明 v3 血统镜像才缺 shmem，**v4 训练镜像（12-18 固化）已带 `cann-shmem 1.6.0`**，结论须 v4 上机复测。
- **前置解除**：12-23 09:55–09:57 用 `xliu969` 新口令经 `sshpass -e` 从 `npu1-11`（10.120.72.11）直传 `docker save | docker load`（1 分 51 秒，`PIPE_RC_SAVE=0 LOAD_RC=0`），910C 上现在有 v4 / v2 两镜像（此前只有 v3 血统 `e13a15d0d02b…`）。

## 2 环境（实测）

| 项 | 值 |
|---|---|
| 宿主 | `npu1-27`（`ssh 910C`，10.120.72.27）；`Linux 5.10.0-216.0.0.115.oe2203sp4.aarch64`；Docker `20.10.8`；`/mnt/raid` 1.4T 可用 |
| 镜像 | v4：`flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64`（`sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc`，31.1GB）<br>v2：`flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64`（`sha256:69db39d9e82f68708edf7e0422f6eccca9648cf2457b151cf8e9a57cb9483581`，18GB） |
| 工作区 | 910C 宿主 `/tmp/dc_verify_20261223`：`dev/` = 协作仓 `dev-1.0` 的 `dev/`（含 `dev/lib/up.sh`、`dev/images/ascend-train-comm/v4/env/v0`、`dev/images/ascend-infer-vllm/v2/env/v0`）；`FlagCX/` = 干净克隆 `git@github.com:FlagRT/FlagCX.git` @ `62fe6153852658f17e729a06be4da1c766201ef7`（`dirty=false`） |
| 选卡 | 运行前 `npu-smi info` 进程段：NPU 0 / 6 / 7 有活跃进程，**NPU 1–5 全空**；取 **die6**（NPU3 chip0），v4 第二张取 **die7**（同卡另一 die，空）；两臂完成后宿主 5 张 NPU 空 |
| 容器内 | python `3.11.15`；`torch 2.10.0+cpu`；`torch_npu 2.10.0`；`pip show flagos-device-context` → **`Version: 0.4.0`**；`runtime.__file__=/usr/local/python3.11.15/lib/python3.11/site-packages/runtime/__init__.py`、`runtime.__component_version__=0.4.0`、接口轴 `0.1.0` |
| ⚠️ 设备门槛 | 910C 非 `--privileged` 容器 `torch.npu.device_count()=0`（`set_device(0)` 报 `507899`）—— 与 12-21 T4 同一事实。按 12-23 用户口径，**每个容器都加 `--privileged`**（用 compose override 只加 `privileged: true`，其余映射与 tracked compose 一致）；加 override 前后 `baseline.py check` 均 PASS |
| 单 die 约束 | 容器 exec 时带 `ASCEND_RT_VISIBLE_DEVICES=6` ⇒ `runtime.device_count()=1`（只碰 die6） |

## 3 T2：v4 训练镜像上的固化 0.4.0 真卡功能用例

### 3.1 步骤

```bash
# 宿主（910C，/tmp/dc_verify_20261223）
TRAIN_DIE_A=6 TRAIN_DIE_B=7 \
  bash dev/lib/up.sh dev/images/ascend-train-comm/v4/env/v0 --strict      # -> UP_RC=0
# 因 910C 非特权容器开不了设备，用 override 重建（不改 tracked 文件）：
WORKSPACE_ROOT=/tmp/dc_verify_20261223 TRAIN_DIE_A=6 TRAIN_DIE_B=7 \
  docker compose -f dev/images/ascend-train-comm/v4/env/v0/docker-compose.yml \
                 -f /tmp/dc_verify_20261223/override_v4_priv.yml up -d --force-recreate
# 等 healthy（10:06:56），容器内不挂源码、不设 PYTHONPATH：
docker cp probe_baked_wheel_functional.py flagrt-train-v4-env-v0-910c:/tmp/probe_baked_wheel_functional.py
docker exec -e ASCEND_RT_VISIBLE_DEVICES=6 -e PYTHONDONTWRITEBYTECODE=1 \
  flagrt-train-v4-env-v0-910c python3 -u /tmp/probe_baked_wheel_functional.py   # rc=0
```

- `--strict` 核对：`[PASS] image: …v4-arm64 -> sha256:9d3b597d60b6…`；`[PASS] FlagCX: commit=62fe61538526`；`[INFO] FlagCX: 覆盖镜像内固化版本 4e0e0cbcbf72，生效方式 pip-editable`；容器 healthy（装配 `pip install -e /workspace/FlagCX` 成功）。
- 容器 inspect：`Image` 指向 `sha256:9d3b597d60b6…`，`Privileged=true`，设备 `/dev/davinci6 /dev/davinci7 /dev/davinci_manager /dev/devmm_svm /dev/hisi_hdc`，绑定 `/tmp/dc_verify_20261223/FlagCX:/workspace/FlagCX:rw` 与 `/usr/local/Ascend/driver`（ro）。

### 3.2 读数（`v4/probe_v4_run.log`）

| 项 | 读数 | 结果 |
|---|---|---|
| P0 包来源与版本 | `site-packages/runtime/__init__.py`；dist `0.4.0`、comp `0.4.0`、接口 `0.1.0`；`PYTHONPATH` 仅镜像自带 CANN 路径（不含 `/workspace` / `prototype`） | PASS |
| P1 后端与设备数 | `runtime.use("ascend")` → `current_name=ascend`；`device_count()=1` | PASS |
| P2 `set_device` / 显存读数 | `set_device(0)` → `torch.npu.current_device()=0`；`memory_stats(0)` 键 `allocated_mb/free_mb/total_mb/used_mb` | PASS |
| P3 流 + 事件 | `create_stream()` + `create_event()`；`event.record(stream)` → `synchronize()` → `event.query()=True` | PASS |
| P4 内存句柄 | `allocate(4MB, ordinal=0)` → 键 `['backend','handle_id','kind','ordinal','size_bytes']`、`handle_id=1`、`ordinal=0` | PASS |
| P5 跨流保护 | `Stream.record_stream(tensor)` 不抛错；`degradations` 前后 `{'total': 0, 'by_kind': {}}`（ascend 声明能力 → 原生路径） | PASS |
| P6 释放 | `memory_handle_count()`：`0 → 1 → 0`；`synchronize(0)` 正常 | PASS |
| P7 负向反证 | `allocate(-1)` → `ValueError: size_bytes 必须为正整数，收到 -1`；重复 `free` → `ValueError: 内存句柄 1 不属于本后端或**已被释放**…`；句柄数不变 | PASS |
| P8（边界，INFO） | `allocate(usage_label=…, owning_stream=…)` → `TypeError: allocate() got an unexpected keyword argument 'usage_label'`；`hasattr(runtime,"HANDLE_EXT_KEYS")=False` | 不计入通过数 |

**合计：`=== 结果: 8 通过 / 0 失败 ===`，rc=0。**

> ⚠️ 清单 T2 步骤 ③ 原写 `allocate(usage_label=…, owning_stream=…)` —— 那是 **v0.5.0** 的扩签名；镜像固化的是 **v0.4.0**（`allocate(size_bytes, ordinal=0)`，无 `HANDLE_EXT_KEYS`）。本轮按 0.4.0 实际接口执行，并把扩参缺失作为边界记录，不冒充已验证。

## 4 T3：v2 推理镜像上的同款用例

```bash
INFER_DIE=6 FLAGRT_MODELS_DIR=/tgm_rent_data/data/hliu553/migrate_20261021/raid_hliu553/models \
  bash dev/lib/up.sh dev/images/ascend-infer-vllm/v2/env/v0 --strict         # -> UP_V2_RC=0
WORKSPACE_ROOT=/tmp/dc_verify_20261223 INFER_DIE=6 FLAGRT_MODELS_DIR=… \
  docker compose -f dev/images/ascend-infer-vllm/v2/env/v0/docker-compose.yml \
                 -f /tmp/dc_verify_20261223/override_v2_priv.yml up -d --force-recreate
docker cp probe_baked_wheel_functional.py flagrt-infer-v2-env-v0-910c:/tmp/probe.py
docker exec -e ASCEND_RT_VISIBLE_DEVICES=6 -e PYTHONDONTWRITEBYTECODE=1 \
  flagrt-infer-v2-env-v0-910c python3 -u /tmp/probe.py                      # rc=0
```

- `--strict` PASS：`[PASS] image: flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64 -> sha256:69db39d9e82f…`；容器 healthy（10:16:30），挂载 `/workspace/models`（ro，宿主模型目录，含 `Qwen3-Embedding-0.6B`）。
- 容器 inspect：`Image` `sha256:69db39d9e82f…`，`Privileged=true`，设备 `/dev/davinci6 /dev/davinci_manager /dev/devmm_svm /dev/hisi_hdc`。
- 用例读数：与 T2 **逐项一致**，`=== 结果: 8 通过 / 0 失败 ===`（rc=0）；同样记录 `allocate(usage_label=…)`→TypeError 的 0.4.0 边界。
- 可选「同卡跨流（`serve_standard.sh` 服务进程 + 探针同 die）」**未做**（本轮 T3 判据只要求同款用法用例通过）。

## 5 T6：v4 容器里的 FlagGems 复测

均在 v4 容器（die6，`ASCEND_RT_VISIBLE_DEVICES=6`）内跑，模型 `Qwen3-Embedding-0.6B`（从宿主拷入 `/workspace/models/`）。

| 步骤 | 脚本 | 结果 |
|---|---|---|
| 环境核对 | `pip list` | `cann-shmem 1.6.0`（site-packages 有 `shmem/`）、`flag_gems 0.0.0+f7ae8e6b934a`、`triton 3.5.1`、`flagtree 0.6.0+ascend.git15ec1a6c` |
| vendor 基线前向 | 同 `gems_forward.py` 逻辑但不 `enable()` | `[vendor-forward] OK last_hidden[0,0,0]=1.812500` |
| 启用 FlagGems 真实前向 | `910C/probes/op_parity_20261104/gems_forward.py` | `[gems-forward] OK last_hidden[0,0]=1.812500`，rc=0（11-04 此处为 `CompilationError … No module named 'shmem'`） |
| 独立最小复验 | `…/op_parity_20261104/op_min.py` | vendor `silu/triu/lift_fresh.empty` 全 OK；gems 同 5 项（`silu` `triu` `lift_fresh.empty` `matmul` `add`）全 **OK**（11-04 `gems.triu` 为 `CompilationError`） |
| 逐算子对照 | `…/op_parity_20261104/op_parity_ascend.py` | `executed=27 unique, replayed=304, covered=179, PASS=228, FAIL=0, SKIP=76`，rc=0 |

**对照 11-04（v3 血统）与 12-23（v4）：**

| 读数 | 11-04 v3 血统 | **12-23 v4** | 变化 |
|---|---|---|---|
| 唯一 aten 算子 / 重放条数 | 27 / 304 | 27 / 304 | 同 |
| covered_by_flag_gems | 179 | 179 | 同 |
| PASS | 184 | **228** | **+44** |
| FAIL | 0 | 0 | 同 |
| SKIP | 120（`lift_fresh` 56 + `silu` 22 + `triu` 21 + `npu_fusion_attention_v3` 20 + `pow` 1） | **76**（`lift_fresh` 56 + `npu_fusion_attention_v3` 20） | `silu` 22 + `triu` 21 + `pow` 1 转 PASS |
| 端到端真实前向 | FAILED（缺 `shmem`） | **OK**（1.812500 = vendor 同值） | 修复 |

- 剩余 SKIP 76 条**非缺陷**：`aten.lift_fresh.default` 56 条为空张量重放探针姿态（`RuntimeError: max(): Expected reduction dim … numel()==0`），`npu.npu_fusion_attention_v3.default` 20 条为 flag_gems 未覆盖的厂商融合算子（回落 vendor，属预期）。
- 结论：910C 上 v4 训练镜像（含 `cann-shmem 1.6.0`）的 FlagGems **可以承载我方模型前向**；矩阵 910C「算子库·替代（FlagGems 系）」**🟡→✅**（v0.14 计数：✅19→**20** / 🟡4→**3** / ⚪1 不变 / ⛔0，合计 24）。声明边界：这是**功能/数值一致**复测（`rel/allclose 1e-3` 口径沿用探针），**不声明性能**，仍不启用为默认路径（设计选择）。
- ⚠️ 11-04 的 8/9 dispatch / 4/9 执行失败是 **MLU590** 的口径；910C 用本节 27 算子 / 304 条重放口径。

## 6 边界与未做

- 固化 wheel 是 **0.4.0**：无 `HANDLE_EXT_KEYS` / 扩签名 `allocate`；`usage_label`/`owning_stream` 属 v0.5.0，需在 v0.5.0 镜像/新轮次另行验证。
- 910C **非 privileged 不能开设备**（`device_count()=0`）：本轮两个环境容器均按用户要求加 `--privileged`（compose override 只加该字段；tracked compose 未改，`baseline.py check` 仍 PASS）。
- T3 可选的「同卡跨流」未跑；T6 只做功能/一致性复测，**未测性能**。
- vendor 基线前向 `1.812500` 为同容器实时控制台读数（未单独存盘），gems 同值见 `dc_t6_gems_forward_v4.log`。
- 两容器测试完已 `docker compose down` 移除，宿主 NPU 1–5 恢复空（`host_env.log`：5 张 NPU `No running processes found`）。

## 7 证据索引

`910C/probes/baked_wheel_v4_v2_20261223_out/`（详 `MANIFEST.md`）：

- `probe_baked_wheel_functional.py` — 真卡最小用例（P0–P8）
- `v4/`：`up_v4_strict.log` · `baseline_check_after_priv.log` · `pip_show_v4.log` · `probe_v4_run.log` · `docker_inspect_v4.json` · `override_v4_priv.yml`
- `v2/`：`up_v2_strict.log` · `baseline_check_after_priv.log` · `pip_show_v2.log` · `probe_v2_run.log` · `docker_inspect_v2.json` · `override_v2_priv.yml`
- `t6/`：`dc_t6_gems_forward_v4.log` · `dc_t6_op_min_v4.log` · `dc_t6_op_parity_v4.log` · `op_parity.tsv` · `summary.json`
- `host_env.log`
