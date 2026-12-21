#!/usr/bin/env bash
# 昇腾 910C 训练固化镜像验收：池生命周期（FlagMemory test_pool_realcard.py，11 用例）。
# 运行环境：dev/images/ascend-train-comm/v4/env/v0；环境装配 FlagCX。固化包版本读镜像基线。
# 外部依赖：容器内缺 pytest 时从 PyPI 按需安装；作为发版证据的验收，FlagMemory 组件仓检出须等于该组件的发布提交。
# FLAGMEMORY_TEST_REPO 可指定现有 FlagMemory 工作副本，样例只读挂载。
# TRAIN_DIE_A/B 必填，执行前核对两 die 无计算占用，容器内设备 0 对应 TRAIN_DIE_A。
# 退出码 0：11/11 通过、零失败错误跳过且加载断言通过；1：判据未通过；2：环境不满足。
# 完整执行日志留在远端 /tmp/pool-ascend910c-*/，机器可判结果生成在 evidence/summary.json。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$HERE/../lib/run_ascend_baked.sh" pool-ascend910c 11 "$HERE/scripts/run_pool_realcard.sh"
