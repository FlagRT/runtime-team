# 宿主属主与权限对照（跑前 / 跑后）

| 快照 | 文件 | 采集时间 |
|---|---|---|
| 跑前 | `/tmp/stage6-round2-20261219/ownership-before-realcard.txt` | 2026-12-19T10:17:32+0800 |
| 跑后 | `/tmp/stage6-round2-20261219/ownership-after-realcard.txt` | 2026-12-19T10:23:42+0800 |

执行机 `npu1-11`，账号 `uid=5005 gid=5005`。条目格式与判据见 `ownership_snapshot.py` 模块说明。

快照原件归档为[跑前快照](before.tsv.gz)和[跑后快照](after.tsv.gz)，每条含类型、UID、GID、权限位和
当前登录账号可读性。采集覆盖本方开卡探针、严格启动和两项真卡样例；日志目录在采集前创建。
公共 Git 目录新增的 10 条均为非 root 条目，既有条目权限和属主逐条一致。

## 结论

RESULT: PASS

| 路径 | 宿主路径 | 条目 前→后 | root 属主 前→后 | 登录账号不可读 前→后 | 新增 | 删除 | 变更 | 判定 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| tree:协作仓工作树 | `/home/xliu969/runtime-team-ascend-bake-infer-20261219` | 5758 → 5760 | 0 → 0 | 0 → 0 | 2 | 0 | 0 | PASS |
| git:本工作树元数据 | `/home/xliu969/runtime-team/.git/worktrees/runtime-team-ascend-bake-infer-20261219` | 9 → 9 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| git:主检出公共目录 | `/home/xliu969/runtime-team/.git` | 2883 → 2893 | 0 → 0 | 0 → 0 | 10 | 0 | 0 | PASS |
| comp:显存组件仓 | `/home/xliu969/runtime-team/FlagMemory` | 1755 → 1755 | 23 → 23 | 0 → 0 | 0 | 0 | 0 | PASS |
| mount:宿主模型目录 | `/tgm_rent_data/data/xliu969/home-migration/910c-11/models` | 53 → 53 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| mount:宿主驱动目录 | `/usr/local/Ascend/driver` | 134 → 134 | 119 → 119 | 24 → 24 | 0 | 0 | 0 | PASS |
| log:connector-ascend-20261124-155133 | `/tmp/connector-ascend-20261124-155133` | 1 → 1 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:connector-ascend-stage6-round2 | `/tmp/connector-ascend-stage6-round2` | 1 → 11 | 0 → 0 | 0 → 0 | 10 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261208-095727 | `/tmp/e2e-vllm-kv-offload-ascend-20261208-095727` | 11 → 11 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-084046 | `/tmp/e2e-vllm-kv-offload-ascend-20261210-084046` | 11 → 11 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-084101 | `/tmp/e2e-vllm-kv-offload-ascend-20261210-084101` | 32 → 32 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-084101.launch.out | `/tmp/e2e-vllm-kv-offload-ascend-20261210-084101.launch.out` | 1 → 1 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-084957 | `/tmp/e2e-vllm-kv-offload-ascend-20261210-084957` | 44 → 44 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-084957.launch.out | `/tmp/e2e-vllm-kv-offload-ascend-20261210-084957.launch.out` | 1 → 1 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-145229 | `/tmp/e2e-vllm-kv-offload-ascend-20261210-145229` | 11 → 11 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-223119 | `/tmp/e2e-vllm-kv-offload-ascend-20261210-223119` | 48 → 48 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-20261210-occupancy | `/tmp/e2e-vllm-kv-offload-ascend-20261210-occupancy` | 36 → 36 | 0 → 0 | 0 → 0 | 0 | 0 | 0 | PASS |
| log:e2e-vllm-kv-offload-ascend-stage6-round2 | `/tmp/e2e-vllm-kv-offload-ascend-stage6-round2` | 1 → 64 | 0 → 0 | 0 → 0 | 63 | 0 | 0 | PASS |

## tree:协作仓工作树（`/home/xliu969/runtime-team-ascend-bake-infer-20261219`）
### 新增条目（非 root）（2 条）
- `dev/memory/cases/connector-ascend/evidence/imports.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `dev/memory/cases/e2e-vllm-kv-offload-ascend/evidence/imports.json`：f uid=5005 gid=5005 mode=0664 可读=1
## git:本工作树元数据（`/home/xliu969/runtime-team/.git/worktrees/runtime-team-ascend-bake-infer-20261219`）
前后逐项一致。
## git:主检出公共目录（`/home/xliu969/runtime-team/.git`）
### 新增条目（非 root）（10 条）
- `objects/17/96f324f78d592bd4f9f47c81ef586b8e3b5005`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/28/2a14ae54b5bfdd71b712b4e0ca9d6726b5a8a8`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/36/e39a8220a74ad75e298133050b708db2b60a58`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/4b/36f8410140cc0548842e438b2488775ad497d7`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/65/3e82c4fc6fdafd77d3d636ff17977cd698216b`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/8a/4427c8b1ab3e7ba3888f8bac24349a11f47bdf`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/ae/fd943d87751f27cd6566d861b25bebcfe3fc9e`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/c9/aef79d4a8905c41699218292bbb13191318033`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/ca/cec0bf5474e6107b90b8ce72e6712afcce9fda`：f uid=5005 gid=5005 mode=0444 可读=1
- `objects/f3/b003fd1b7e7a06758e57f4b53b24c2862e6df6`：f uid=5005 gid=5005 mode=0444 可读=1
## comp:显存组件仓（`/home/xliu969/runtime-team/FlagMemory`）
前后逐项一致。
## mount:宿主模型目录（`/tgm_rent_data/data/xliu969/home-migration/910c-11/models`）
前后逐项一致。
## mount:宿主驱动目录（`/usr/local/Ascend/driver`）
前后逐项一致。
## log:connector-ascend-20261124-155133（`/tmp/connector-ascend-20261124-155133`）
前后逐项一致。
## log:connector-ascend-stage6-round2（`/tmp/connector-ascend-stage6-round2`）
### 新增条目（非 root）（10 条）
- `container-device-map-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `container-inspect.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `device-probe-die-2.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `docker-ps-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `imports.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `mounts.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `npu-smi-after.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `npu-smi-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `probe.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `run.log`：f uid=5005 gid=5005 mode=0664 可读=1
## log:e2e-vllm-kv-offload-ascend-20261208-095727（`/tmp/e2e-vllm-kv-offload-ascend-20261208-095727`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-084046（`/tmp/e2e-vllm-kv-offload-ascend-20261210-084046`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-084101（`/tmp/e2e-vllm-kv-offload-ascend-20261210-084101`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-084101.launch.out（`/tmp/e2e-vllm-kv-offload-ascend-20261210-084101.launch.out`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-084957（`/tmp/e2e-vllm-kv-offload-ascend-20261210-084957`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-084957.launch.out（`/tmp/e2e-vllm-kv-offload-ascend-20261210-084957.launch.out`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-145229（`/tmp/e2e-vllm-kv-offload-ascend-20261210-145229`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-223119（`/tmp/e2e-vllm-kv-offload-ascend-20261210-223119`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-20261210-occupancy（`/tmp/e2e-vllm-kv-offload-ascend-20261210-occupancy`）
前后逐项一致。
## log:e2e-vllm-kv-offload-ascend-stage6-round2（`/tmp/e2e-vllm-kv-offload-ascend-stage6-round2`）
### 新增条目（非 root）（63 条）
- `full`：d uid=5005 gid=5005 mode=0775 可读=1
- `full/container`：d uid=5005 gid=5005 mode=0755 可读=1
- `full/container-inspect.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container-who-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/case`：d uid=5005 gid=5005 mode=0755 可读=1
- `full/container/case/baked_provenance.py`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/e2e_requests.sh`：f uid=5005 gid=5005 mode=0775 可读=1
- `full/container/imports.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/launch_in_container.sh`：f uid=5005 gid=5005 mode=0775 可读=1
- `full/container/pyhook`：d uid=5005 gid=5005 mode=0755 可读=1
- `full/container/pyhook/sitecustomize.py`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests`：d uid=5005 gid=5005 mode=0775 可读=1
- `full/container/requests/chat-chat1.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests/chat-chat2.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests/completions-c1.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests/completions-c1b.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests/completions-c2.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests/completions-long-a.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests/completions-long-b.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/requests/expectations.json`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/container/responses`：d uid=5005 gid=5005 mode=0755 可读=1
- `full/container/responses/chat-chat1.json.response.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/responses/chat-chat2.json.response.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/responses/completions-c1.json.response.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/responses/completions-c1b.json.response.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/responses/completions-c2.json.response.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/responses/completions-long-a.json.response.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/responses/completions-long-b.json.response.json`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/serve_standard.log`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/serve_standard.pid`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/container/serve_standard.sh`：f uid=5005 gid=5005 mode=0775 可读=1
- `full/container/vllm_serve.log`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/device-probe-die-2.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/die-table-after.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/die-table-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/docker-ps-after.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/docker-ps-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/docker-top-before-stop.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/facts.tsv`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/mounts.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/npu-smi-after.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/npu-smi-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/npu-who-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/probe-aclinit.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/probe-import.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/requests.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/run.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `full/w2_marker_diag.txt`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/w2_marker_register.txt`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/w2_marker_swap.txt`：f uid=5005 gid=5005 mode=0644 可读=1
- `full/w2_marker_transfers.txt`：f uid=5005 gid=5005 mode=0644 可读=1
- `gate`：d uid=5005 gid=5005 mode=0775 可读=1
- `gate/container-who-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/device-probe-die-2.log`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/die-table-after.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/die-table-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/docker-ps-after.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/docker-ps-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/facts.tsv`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/npu-smi-after.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/npu-smi-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/npu-who-before.txt`：f uid=5005 gid=5005 mode=0664 可读=1
- `gate/run.log`：f uid=5005 gid=5005 mode=0664 可读=1
