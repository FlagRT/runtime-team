# kunlun-operator-runtime v3 · env/v0 装置自证的四项判据。
# 判据、输出格式与退出码自 v2 的 env/v1 verify-env.sh 原样移植，一项未改、一项未减；
# 固化物口径的加载位置断言在外层 baked_origins.py 完成（被测的是镜像内 site-packages
# 的三个固化包，不是挂载进来的源码）。
# 由 verify-env.sh 经 baked_origins.py 以目标解释器运行，不单独执行。
import os, sys

fails = []

# 1. enable 的环境变量
for k in ("KLX_USE_AUTOTUNE", "XMLIR_MATMUL_FAST_MODE", "XPU_SDNN_PRESERVE_TTXIR_ERRORS"):
    print(f"[1] {k}={os.environ.get(k, '<未设>')}")
    if os.environ.get(k) != "0" and k == "KLX_USE_AUTOTUNE":
        fails.append(k)
    if os.environ.get(k) not in ("0", "1"):
        fails.append(k)

# 2+3. import gemm_compat（内部完成版本锁校验 + 副本生成 + 进程内挂载，
#       SHA 漂移会抛 RuntimeError）
import gemm_compat

# 4. flag_gems 取到补丁版
import flag_gems
where = flag_gems.__file__
print(f"[4] flag_gems -> {where}")
if not where.startswith("/workspace/FlagGems/src"):
    fails.append(f"flag_gems 路径异常: {where}")

if fails:
    print(f"[FAIL] {fails}")
    sys.exit(1)
print("[PASS] env/v0 装置自证 4 项全过（enable / 版本锁 / 副本挂载 / 补丁版 FlagGems）")
