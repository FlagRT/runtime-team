# 910C · v4 训练镜像 / v2 推理镜像真机功能验收与 FlagGems 复测证据（2026-12-23）

> 对应收尾清单 **T2**（v4 训练镜像固化 `flagos-device-context 0.4.0` 真卡功能用例）、**T3**（v2 推理镜像同款）、
> **T6**（910C 算子库·替代 FlagGems 系复测）。正文见 `910C/docs/ASCEND_910C_BAKED_WHEEL_VERIFY_20261223.md`。

## 1 结论（全部实测）

| 项 | 读数 | 判据 |
|---|---|---|
| T2 · v4 训练镜像 | 固化 0.4.0 真卡最小功能用例 **8 通过 / 0 失败**（rc=0） | 日志有 PASS 且 rc=0 |
| T3 · v2 推理镜像 | 同款用例 **8 通过 / 0 失败**（rc=0） | 同上 |
| T6 · FlagGems 复测（v4） | `flag_gems.enable()` + Qwen3-Embedding-0.6B 真实前向 **OK**（`last_hidden[0,0,0]=1.812500`，与 vendor 路径同值）；逐算子对照 **304 条重放 PASS 228 / FAIL 0 / SKIP 76**（SKIP 仅 `lift_fresh` 56 条空张量探针 + `npu_fusion_attention_v3` 20 条未覆盖）；`triu` / `silu` 独立复验 **OK** | 11-05 失败项（缺 `shmem`、`triu` 编译失败）不再出现 ⇒ 910C 替代库格 🟡→✅ |

## 2 环境（实测）

- 宿主：`npu1-27`（10.120.72.27，`ssh 910C`），`Linux 5.10.0-216.0.0.115.oe2203sp4.aarch64`，Docker 20.10.8。
- 镜像（12-23 09:55–09:57 从构建机 `npu1-11` 直传 `docker save | docker load` 取回）：
  - v4：`flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64` → `sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc`（31.1GB）
  - v2：`flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64` → `sha256:69db39d9e82f68708edf7e0422f6eccca9648cf2457b151cf8e9a57cb9483581`（18GB）
- 选卡（`npu-smi info` 进程段，运行前）：NPU 0 / 6 / 7 有活跃进程；**NPU 1–5 全空** ⇒ 用 **die6**（NPU3 chip0；v4 另一张 `TRAIN_DIE_B=7` 同属 NPU3 另一 die，亦空）。运行后容器已移除，5 张 NPU 仍空。
- 工作区（910C 宿主 `/tmp/dc_verify_20261223`）：`dev/` 取自协作仓 `dev-1.0`（`git archive FETCH_HEAD dev`，含 `dev/lib/up.sh` 与 v4/v2 env），`FlagCX/` 为干净克隆（`git@github.com:FlagRT/FlagCX.git`，commit `62fe6153852658f17e729a06be4da1c766201ef7`、`dirty=false`）。
- ⚠️ **910C 设备门槛**：非 privileged 容器 `torch.npu.device_count()=0`、`acl.init` 报 `507899`（12-21 已登记同一事实）⇒ 按用户 12-23 口径，环境容器另行加 `--privileged`（compose override `override_v4_priv.yml` / `override_v2_priv.yml`，均只加 `privileged: true`，其余映射与 tracked compose 一致）。`up.sh --strict` 的基线核对在加 override 前后均 PASS。
- 容器内（两镜像同）：python `3.11.15`、torch `2.10.0+cpu`、torch_npu `2.10.0`、`flagos-device-context 0.4.0`（接口轴 `0.1.0`，`runtime.__file__` 在 `site-packages/runtime/__init__.py`，`pip show Version: 0.4.0`）。

## 3 文件

| 路径 | 内容 |
|---|---|
| `probe_baked_wheel_functional.py` | T2/T3 真卡最小功能用例本体（P0–P8，含负向反证与 0.4.0 扩参边界记录） |
| `v4/up_v4_strict.log` | `TRAIN_DIE_A=6 TRAIN_DIE_B=7 bash dev/lib/up.sh dev/images/ascend-train-comm/v4/env/v0 --strict` 输出（PASS image + PASS FlagCX commit） |
| `v4/baseline_check_after_priv.log` | 加 `--privileged` 后 `baseline.py check` 复核 PASS |
| `v4/pip_show_v4.log` | 容器内 `pip show flagos-device-context`（0.4.0） |
| `v4/probe_v4_run.log` | v4 容器内 `ASCEND_RT_VISIBLE_DEVICES=6 python3 /tmp/probe_baked_wheel_functional.py` 全文（8 通过 / 0 失败） |
| `v4/docker_inspect_v4.json` | 容器 inspect（Image id、Privileged=true、设备映射 davinci6/7、绑定） |
| `v4/override_v4_priv.yml` | 仅加 `privileged: true` 的 compose override |
| `v2/up_v2_strict.log` | `INFER_DIE=6 FLAGRT_MODELS_DIR=… bash dev/lib/up.sh dev/images/ascend-infer-vllm/v2/env/v0 --strict` 输出（PASS image） |
| `v2/baseline_check_after_priv.log` | 加 `--privileged` 后 `baseline.py check` 复核 PASS |
| `v2/pip_show_v2.log` | 容器内 `pip show`（0.4.0） |
| `v2/probe_v2_run.log` | v2 容器内同款用例全文（8 通过 / 0 失败） |
| `v2/docker_inspect_v2.json` | 容器 inspect（v2 镜像 id、Privileged=true、davinci6、模型只读挂载） |
| `v2/override_v2_priv.yml` | 同上 override |
| `t6/dc_t6_gems_forward_v4.log` | 启用 FlagGems 后真实前向（`gems_forward.py`）全文：`[gems-forward] OK last_hidden[0,0]=1.812500` |
| `t6/dc_t6_op_min_v4.log` | `op_min.py`（vendor 与 gems 的 silu/triu/lift_fresh/matmul/add）全文 |
| `t6/dc_t6_op_parity_v4.log` | `op_parity_ascend.py` 控制台（`executed=27 replayed=304 covered=179 PASS=228 FAIL=0 SKIP=76`） |
| `t6/op_parity.tsv` · `t6/summary.json` | 逐算子逐条结果与机读摘要 |
| `host_env.log` | 宿主、Docker、两镜像 id 与空闲 NPU 数（收尾时 5） |

## 4 边界（未做 / 不能宣称）

- **固化 wheel 是 0.4.0**：`allocate(size_bytes, ordinal=0)`，无 `HANDLE_EXT_KEYS`（`usage_label` / `owning_stream`），调用 `allocate(usage_label=…)` 抛 `TypeError`（日志 `[boundary]` 已记）；该项属 v0.5.0 接口，不在本镜像判据内。
- **非 privileged 失败**属 910C 环境门槛（非本镜像缺陷）；本轮加 override 达到设备可用，已在正文写明形态。
- T3 可选的「同卡跨流（`serve_standard.sh` 服务进程与探针同 die）」**未跑**。
- T6 的 vendor 基线前向读数 `1.812500` 为同一容器内实时结果（同会话控制台），未单独落盘；`gems-forward` 同值在 `dc_t6_gems_forward_v4.log` 内。
- `op_parity` 的 SKIP 76 条 = `lift_fresh` 空张量重放 56（探针姿态）+ `npu_fusion_attention_v3` 20（flag_gems 未覆盖，属预期），**不含缺陷**。
