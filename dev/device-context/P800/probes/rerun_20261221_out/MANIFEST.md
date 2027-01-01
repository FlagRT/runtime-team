# P800 12-16 共享层改动后的 T1-re 真机复跑（2026-12-21）

- **目的**：12-16 共享层改动（`runtime/__init__.py`、`runtime/backends/base.py`、`scripts/duty_response_audit.py`，`HANDLE_EXT_KEYS` + `allocate()` 扩签名等）之后，在 P800 真机复跑 T1 四项（离线 / 契约不变式 / 78 项职责审计 / 扩展键探针）。上一轮基线为 2026-10-26（`P800/probes/rerun_20261026_out/`）。
- **机 / 容器**：`P800-new1`（`VM-20-4-ubuntu`，Ubuntu 24.04.2 LTS，驱动 `5.0.21.47`）；新建临时容器 `hliu553-dc-t1re-20261221`（镜像 `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-x86_64`，挂 `/dev/xpu0..7` + `/dev/xpuctrl` + `/dev/fuse`，`--shm-size=64g`，`-v /data2/hliu553:/workspace`）。用完已 `docker rm -f`。
- **卡**：宿主卡 0 被他人占（6824 MiB / 100% util），卡 1/2 按 11-03 实测「分配显存挂死」避开 ⇒ 用**卡 3**（`CUDA_VISIBLE_DEVICES=3`，容器内可见 1 卡）；跑前最小算子探针 1.35 s 过。跑后 `xpu-smi` 卡 3 回 `0 MiB / 0%`，无残留 `vllm`/EngineCore 进程。
- **解释器**：`/root/miniconda/envs/python310_torch29_cuda/bin/python3`（`torch 2.9.0+cu129`；容器可见 8 卡）。
- **代码**：宿主 `/data2/hliu553/dc_t1re_20261221/prototype` = 本仓 `dev/device-context/prototype`（分支 `kistich/device-context` `c692606`，2026-12-21 09:58 打包传入）。
- **版本自证**：`base.py` sha256 前 16 = `3b67f2ae5ff71af4`；`grep -c _ledger_put` = 7；`grep -c '@item('` = 78；`_KNOWN_BACKENDS = ("ascend","kunlun","cambricon","ppu","biren")`；`HANDLE_EXT_KEYS` 在 `runtime/__init__.py` L39 导出。

| 段 | 本轮（2026-12-21） | 10-26 基线 | 结论 |
|---|---|---|---|
| 离线契约自检（无设备） | **114 通过 / 0 失败 / 1 跳过**，rc=0 | 114/0/1 | 一致 |
| 最小算子探针（卡 3） | `MIN_OP_OK -130.81`，elapsed 1.35 s | — | 过 |
| 契约不变式 I1–I4（真机） | **4/4 通过**，rc=0，`CONTRACT_INVARIANTS_PASS` | 4/4 | 一致 |
| 职责响应审计 78 项 | **OK 68 / FAIL 0 / SKIP 10**，`DUTY_RESPONSE_PASS`，rc=0（09:58:38→09:58:50） | 68/0/10 | 一致（FAIL=0） |
| 扩展键探针 `HANDLE_EXT_KEYS` | **`HANDLE_EXT_PROBE_PASS 5/5`**，rc=0 | 5/5（12-17 本地离线复跑；探针用 mock 后端，无设备） | 一致 |

- 复跑方式（容器内，脚本本体见 `P800/docs/P800_T1RE_RERUN_AND_KV_METRICS_20261221.md` §2）：
  `DC_BACKEND=kunlun DC_ROOT=<proto> CUDA_VISIBLE_DEVICES=3 PYTHONDONTWRITEBYTECODE=1`，依次跑 `scripts/backend_offline_check.py --backend kunlun`、`runtime/conformance/runner.py --backend kunlun --cases contract_invariants --out …`、`scripts/duty_response_audit.py --backend kunlun --out …`、`probes/probe_handle_ext_keys.py`。
- 文件：`offline.log` · `t1_coninvariants_kunlun_20261221.{log,json}` · `t1_duty_kunlun_20261221.{log,json}` · `probe_handle_ext_keys.log`。
