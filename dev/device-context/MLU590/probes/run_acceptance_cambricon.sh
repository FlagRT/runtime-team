#!/bin/bash
# =============================================================================
# 寒武纪 MLU590 全量验收 · 单入口（第三实例）—— 在宿主（HWJ_1 / Mlu-2）上执行
#
# 为什么要这个脚本（2026-12-26 用户裁定「补 s10 建单入口」）：
#   寒武纪此前是**三份分轮脚本**拼起来跑的（11-03 九段 / 12-16 十二段 / 12-17 四段），
#   而平头哥 PPU 早有单入口 `PPU/probes/run_acceptance_ppu.sh`。本脚本把寒武纪的
#   **全量验收**收成一个入口，逐段同时记 rc 与 verdict，供「基线复跑零回归」类判据直接引用。
#   服务对象：任务卡 **T-066（寒武纪训练腿镜像固化发版）**、决策 **ADR-0044（底座跟进
#   NEUWARE 4.7.2）**。两者的登记处见 `tasks/`（控制台）与 `decisions/ADR-0044-*`（控制台）。
#
# ##########################################################################
# ## ⚠️⚠️ 段号与 `run_acceptance_ppu.sh` **不兼容** —— 对照时不得按段号直接比 ##
# ##########################################################################
#   本脚本沿用**寒武纪自己的段号含义**（11-03 / 12-16 / 12-17 三轮既有口径）：
#     · 本脚本 `s07` = **多流语义 8 项**（单卡）；PPU 的 `s07` = **训练腿双卡 50 步**。
#     · 本脚本的两条腿在 `l1`（训练 50 步 + 推理 13/13 合跑）；PPU 拆成 `s07`+`s08`。
#     · 本脚本服务化在 `sv1`/`sv2`；PPU 合在 `s09`（委派 run_t3）。
#     · 只有 `s01`–`s06`、`s10`–`s13` 四段组与 PPU 同义。
#   ⇒ 跨芯片对照**必须按段名（中文含义）比，不能按段号比**。
#
# 段集（共 17 段，2026-12-26 用户定档）
#   来自 12-16（12 段）
#     s01  离线契约自检（无设备）
#     s02  跨后端对称性自检（**显式限四家**，见下「两处必改 ①」）
#     s03  真机 smoke
#     s04  conformance 13 例
#     s05  conformance 推理 6 例
#     s06  契约不变式 I1–I4
#     s07  多流语义 8 项（单卡）
#     s11  图捕获（4/4）
#     s12  流配额（3/3）
#     s13  职责响应审计（78 项）
#     c01  能力矩阵探针（厂商扫描 + 统一 API 面）
#     c02  B/C 契约探针
#   来自 12-17（4 段）
#     s07b 多流语义（**双可见卡**；S13 多设备流绑定只有双卡才真行使）
#     l1   两腿 DC_MODEL 口径（训练 50 步 + 推理 13/13，核心脚本 run_legparity_dcmodel.sh）
#     sv1  服务标品 SERVE_STANDARD_PASS
#     sv2  消费方腿 SERVE_LEG_PASS 10/10
#   本轮新增（1 段）
#     s10  错误闭环 + 多流 8 项 + 调度效果（= PPU 单入口 s10 的 T4/T5/T6 三子项；
#          寒武纪此前只在 2026-09/10 分散取过数，从未进单入口 —— 见下「s10 的来历」）
#
# s10 的来历与三子项（**先查了寒武纪自己的取数方式再写，不照抄 PPU 的委派脚本**）
#   PPU 版 `s10` 是把宿主脚本 `run_t456_ppu_20261014.sh` 整个委派出去（T4/T5/T6）；
#   寒武纪**没有对应的分项驱动脚本**，三子项历史上是各自单跑的：
#     T4 错误闭环   `runtime/proto/proto_error_recovery_loop.py --backend cambricon`
#                   历史读数：2026-09-28 `MLU590/probes/accept_errorloop_cambricon_20260928.log`
#                   = `ERROR_RECOVERY_LOOP_PASS | 闭环 5 / 跳过 0 / 失败 0`；
#                   09-29 复跑 `regress_errorloop_cambricon_20260929.json` 同为 5/0/0 PASS。
#     T5 多流 8 项  `probes/probe_stream_semantics_full.py`（PPU 版带 `--rounds 5`，
#                   而该参数 **default 已经是 5**，显式给出只为与 PPU 日志逐字可比）
#     T6 调度效果   `probes/probe_stream_priority_sched_effect.py --dev 0`
#                   历史读数：2026-10-08 `MLU590/probes/run_mlu590_d2_20261008.sh` →
#                   `d2_20261008_out/d2_sched_effect_mlu590.log` = `STREAM_PRIORITY_SCHED_EFFECT_PASS`
#                   （场景 B 净效应 5.3–8.1 ms；报告 `prototype/docs/STREAM_PRIORITY_SCHED_EFFECT_20261008.md`）
#   ⇒ 本脚本的 s10 **不委派**，在一个「独占卡窗口」内把三子项连跑（三项都要独占设备，
#     这是 PPU 版把它们绑在一段里的原因，不是巧合）。
#   ⚠️ **没有子项在 MLU 上不适用**：三子项寒武纪都真跑过并出过 PASS（上列证据）。
#      特别是 T6：P800 与 910C 是 `NOT_APPLICABLE`（优先级区间退化为单点 / 未声明
#      `stream_priority_control`），**MLU590 不是** —— 它是三家里唯一出了实质效应的。
#      若将来某次 s10 的 T6 回读成 `NOT_APPLICABLE`，按本脚本判据**算失败**，须人工裁定
#      是设备属性变了还是探针坏了，**不许反向把判据调松**。
#   ⚠️ **与 s07/s07b 的重叠（如实写明，不静默）**：s10 的 T5 与 s07/s07b 跑的是同一个探针。
#      保留重叠的理由 = 三子项必须在同一次独占卡窗口内连跑才可比（PPU 口径）；
#      不想重复时用 `S10_T5=0` 关掉该子项（关掉会在 verdict 里留 `T5=skipped(by-flag)` 的痕迹）。
#      ⚠️ 单卡口径下 S13「多设备流绑定」判**不适用** ⇒ 整体回读 `STREAM_SEMANTICS_PARTIAL`
#      （12-16 实测即如此）。因此 s10 的 T5 默认用 **双可见卡 $DEV2**，与 s07b 同口径。
#
# 固化物口径（`R=baked`，2026-12-27 补齐；平头哥 `run_acceptance_ppu.sh` 的同名能力）
#   发版验收必须验**镜像里的制品**，不是仓内源码副本。缺这一层，验的是 /workspace 下的
#   `prototype/runtime/`，与镜像内 `site-packages/runtime` 无关 —— 发布形态 ≠ 验证形态。
#   用法：`R=baked bash run_acceptance_cambricon.sh`（也可 `R=<容器内 runtime 包绝对路径>`）。
#   `R=baked` 时脚本在容器内实读目标解释器的 purelib，解析出 `<site-packages>/runtime`。
#   三处随之改变（与 PPU 同口径）：
#     · `DC_ROOT` 由 `$P`（仓内 prototype）改为 `<site-packages>` ⇒ 组件包从镜像内取。
#     · 每个 docker exec 追加 `PYTHONSAFEPATH=1` 与 `PYTHONPATH=` ⇒ 工作目录与仓内副本
#       都不进搜索路径（即便 `cd $P` 也不会把 `$P/runtime` 挂上来）。
#     · `s01`/`s02` 两个无设备段改经 `MLU590/probes/baked_acceptance.py` 跑
#       `backend_offline_check.py --installed`：先断言三个包都来自镜像内 site-packages、
#       无同名遮蔽路径，再跑契约检查，加载证据落 `$O/<段>-imports.json`。
#   ⚠️ 探针脚本本身（`probes/*.py`、`scripts/*.py`）仍来自仓内 —— 固化的是被测组件，
#      不是判据代码；判据代码必须与历史轮次同源才可比。
#
# 两处必改（2026-12-26 硬要求）
#   ① `s02` **显式传 `--backends ascend kunlun cambricon ppu`**。
#      现行寒武纪两份脚本写的是 `backend_offline_check.py --all`，而 `_STUBS` 自 2026-11-11
#      起含**壁仞 biren**（`scripts/backend_offline_check.py:549-558`）⇒ `--all` 会加载壁仞桩
#      并把它的失败计入**硬判据**。平头哥腿踩过这个坑。
#      历史基线：寒武纪 s02 = **7 通过 / 0 失败**（`MLU590/docs/CAMBRICON_MLU_RERUN_20261103.md:27`），
#      与平头哥在四家固化物上实测的 7/0 **逐字相同** ⇒ 限四家后**期望值仍是 7/0**。
#   ② 段号沿用寒武纪自己的含义（见上方警示框）。
#
# 基线登记（供后续发版说明引用，**不要在这里改数**）
#   · `s13` 职责审计 MLU590 历史基线 = **68/0/10**（共 78 项，2026-12-16 取数）。
#     对照口径：**78 项总数 + FAIL=0 是硬判据**；68/10 只作逐项状态对照。
#     出口数 46→47 之后若 OK/SKIP 分布变化，**须逐项解释是哪条能力键转向**，
#     **不许反向调判据**（同 ADR-0005 的「不许为了好看改口径」）。
#   · `s02` 对称性 = 7/0（四家口径，见上）。
#   · `s10`：错误闭环 5/0/0 · 调度效果 PASS（场景 B 有实质效应）· 多流 8 项双卡口径。
#
# 设计要点（骨架照搬 PPU 单入口）
#   · 分段可续跑：`--only s04,s13` / `--list` 列段名
#   · 逐段**同时**记 rc 与 verdict：⚠️「判据通过 ≠ 进程干净退出」（PPU 退出期段错误曾表现为 rc=139）
#   · 证据按 run-id 分目录，历史批次永久保留（**不** rm -rf 旧证据）
#   · 路径纪律：宿主视角 HO 由容器视角 O **按容器挂载反推**（`map_host()`），**不手写**
#   · `overall` 同时查 rc 与 verdict：`FAIL`/`PARTIAL`/`no-verdict`/`not-ready`/
#     `NOT_APPLICABLE`/「N 失败（N≥1）」/缺 `PASS|通过` 一律判失败
#   · 产出 `summary.tsv`
#
# 选卡（每次跑前必须 `cnmon` 当次复核，见接入手册 §12）
#   2026-12-26 11:xx 实测：**卡 3 / 卡 4 有他人作业**（99%/100% util · 2050 MiB，
#   他人 elasticsearch 检索作业）⇒ **禁用 3/4**；卡 0/1/2/5/6/7 空闲（0 MiB / 0%）。
#   默认 `DEV=6`（单卡段 / 服务化）、`DEV2=6,7`（两腿 / 双卡流语义），与 12-17 收口轮一致。
#
# 容器与挂载（按寒武纪**现行 env 目录**的实际写法，不照抄 PPU）
#   运行时：`dev/images/cambricon-mlu-runtime/v1/env/v1/docker-compose.yml`
#           容器 `flagrt-mlu-v1-env-v1-mlu2`；挂载 `${WORKSPACE_ROOT}:/workspace`（仓根整体）
#           + `/usr/bin/cnmon:/usr/bin/cnmon:ro`
#   服务化：`dev/images/cambricon-infer-vllm/v1/env/v1/docker-compose.yml`
#           容器 `flagrt-mlu-infer-v1-env-v1-mlu2`；额外挂 `${MLU_MODELS_DIR}:/root/models:ro`
#   ⚠️ env 目录头注写着「**待 HWJ_1 VPN 真机验证后转现行**（现行仍以 demo 计）」⇒ 若本轮要
#      按 demo 口径跑，把 `C=flagrt-mlu-v1-demo-mlu2 CV=flagrt-mlu-infer-v1-demo-mlu2` 传进来。
#   ⚠️ 选卡变量是 `MLU_VISIBLE_DEVICES`（不是 CUDA_/ASCEND_RT_）；容器内核对一律走
#      `bash -lc`（镜像 `BASH_ENV=/etc/bash_env.sh` 才把 /opt/triton 放进 PYTHONPATH）。
#   ⚠️ **运行时容器没有模型挂载**（env compose 只挂仓根与 cnmon）⇒ `l1` 两腿需要
#      `MODEL=` 指到容器内可见的模型目录；缺了就**如实记 `(model-missing)` 并判失败，不静默跳过**。
#      宿主上模型在 `/srv/hf_cache/models/models--Qwen--Qwen3-Embedding-0.6B/snapshots/97b0c614…`
#      （snapshot hash 与 `run_legparity_dcmodel.sh` 的 `REAL_HASH` 逐字一致）。
#
# 用法（宿主上跑，脚本自己 docker exec）
#   bash run_acceptance_cambricon.sh                  # 全部 17 段
#   bash run_acceptance_cambricon.sh --list           # 列段名
#   bash run_acceptance_cambricon.sh --only s04,s13   # 只跑指定段
#   RUNID=myrun DEV=5 DEV2=5,7 bash run_acceptance_cambricon.sh
# =============================================================================
set -u

C=${C:-flagrt-mlu-v1-env-v1-mlu2}          # 运行时容器（env/v1）
CV=${CV:-flagrt-mlu-infer-v1-env-v1-mlu2}  # 服务化容器（vLLM 应用镜像，env/v1）
PY=${PY:-python3}                          # 官方镜像自带；必须经 bash -lc 启动
P=${P:-/workspace/dev/device-context/prototype}   # 代码（容器视角；仓根 = /workspace）
R=${R:-runtime}                            # 包目录；固化物口径见文件头「固化物口径」
# 固化物口径：R=baked 时在容器内实读目标解释器的 purelib，得到 <site-packages>/runtime。
DC_ROOT=$P
PYTHON_FLAGS=()
BAKED=0
if [ "$R" != runtime ]; then
  BAKED=1
  if [ "$R" = baked ]; then
    R=$(docker exec "$C" bash -lc "$PY -c 'import sysconfig,pathlib;print(pathlib.Path(sysconfig.get_path(\"purelib\")).resolve() / \"runtime\")'" 2>/dev/null | tr -d '\r')
    [ -n "$R" ] || { echo "❌ R=baked：容器 $C 内解析 site-packages 失败" >&2; exit 2; }
  fi
  DC_ROOT=$(dirname "$R")
  # 工作目录与仓内副本都不进搜索路径（ENV-SPEC §3.4 第二条：加载位置断言这一头）
  PYTHON_FLAGS=(-e PYTHONSAFEPATH=1 -e PYTHONPATH=)
fi
O_BASE=${O_BASE:-/workspace/dev/device-context/MLU590/probes/acceptance_cambricon_out}
DEV=${DEV:-6}                              # 单卡段 / 服务化（宿主物理号；容器内映射为 0）
DEV2=${DEV2:-6,7}                          # 两腿 / 双卡流语义
PORT=${PORT:-8105}
S10_T5=${S10_T5:-1}                        # s10 的 T5 子项开关（见文件头「与 s07/s07b 的重叠」）
SV_MANAGE_CV=${SV_MANAGE_CV:-1}            # sv 段是否 start/stop **本组自己的** 服务容器
MODEL=${MODEL:-}                           # l1 两腿用（容器视角）；空 ⇒ l1 如实判失败
SV_MODEL=${SV_MODEL:-/root/models/models--Qwen--Qwen3-Embedding-0.6B/snapshots/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3}

ONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --list) sed -n 's/^# @step \([a-z0-9]*\) \(.*\)$/  \1  \2/p' "$0"; exit 0 ;;
    --only) ONLY="$2"; shift 2 ;;
    *) echo "未知参数 $1" >&2; exit 2 ;;
  esac
done

# ── 宿主视角路径：由容器挂载反推（不手写）────────────────────────────────────
map_host() {  # map_host <容器内路径> [容器名] → 宿主路径（取最长匹配的 Destination）
  local cpath="$1" cname="${2:-$C}" best_dst="" best_src="" dst src
  while IFS='|' read -r dst src; do
    [ -z "$dst" ] && continue
    case "$cpath" in
      "$dst"|"$dst"/*) if [ ${#dst} -gt ${#best_dst} ]; then best_dst="$dst"; best_src="$src"; fi ;;
    esac
  done <<MOUNTS
$(docker inspect -f '{{range .Mounts}}{{.Destination}}|{{.Source}}
{{end}}' "$cname" 2>/dev/null)
MOUNTS
  [ -z "$best_dst" ] && return 1
  printf '%s%s\n' "$best_src" "${cpath#"$best_dst"}"
}

docker inspect "$C" >/dev/null 2>&1 || {
  echo "❌ 容器 $C 不存在。先起环境（勿动他人容器）：" >&2
  echo "   WORKSPACE_ROOT=\$PWD dev/lib/up.sh dev/images/cambricon-mlu-runtime/v1/env/v1 --strict" >&2
  exit 2; }
[ "$(docker inspect -f '{{.State.Running}}' "$C" 2>/dev/null)" = true ] || {
  echo "❌ 容器 $C 未在运行（本脚本不替你起运行时容器）。" >&2; exit 2; }

RUNID=${RUNID:-$(date +%Y%m%d_%H%M%S)}
O="$O_BASE/run_$RUNID"
HO=$(map_host "$O") || { echo "❌ 反推宿主路径失败：$O 不在 $C 的任何挂载下" >&2; exit 2; }
HP=$(map_host "$P") || { echo "❌ 反推宿主路径失败：$P" >&2; exit 2; }
mkdir -p "$HO" || exit 2
SUMMARY="$HO/summary.tsv"
printf "step\trc\tverdict\n" > "$SUMMARY"

echo "############################################################"
echo "# 寒武纪 MLU590 全量验收 · 单入口  $(date '+%F %T')"
echo "# 容器=$C ｜ 服务容器=$CV ｜ 解释器=$PY ｜ RUNID=$RUNID"
echo "# 选卡：单卡段 MLU_VISIBLE_DEVICES=$DEV ｜ 两腿/双卡 $DEV2 ｜ 服务 PORT=$PORT"
echo "# 代码（容器）=$P ｜ 代码（宿主，反推）=$HP"
if [ "$BAKED" = 1 ]; then
  echo "# 口径=固化物（镜像内制品）｜ R=$R ｜ DC_ROOT=$DC_ROOT ｜ PYTHONSAFEPATH=1 且 PYTHONPATH 置空"
else
  echo "# 口径=仓内副本（R=runtime，相对 \$P）—— 发版验收须改用 R=baked，见文件头"
fi
echo "# 证据（容器）=$O"
echo "# 证据（宿主，反推）=$HO"
echo "############################################################"
docker ps --format '{{.Names}}|{{.Status}}' | grep -E "$C|$CV" || true
docker exec "$C" bash -lc "$PY -c \"import torch, torch_mlu; print('torch', torch.__version__, 'torch_mlu', torch_mlu.__version__, 'mlu_cnt', torch.mlu.device_count())\"" 2>&1 | sed 's/^/  /'
echo "--- cnmon 当次用卡复核（卡 3/4 为他人作业，禁用）---"
cnmon 2>&1 | sed -n '/^| Card/,$p' | head -28 | sed 's/^/  /'
echo

want() { [ -z "$ONLY" ] && return 0; case ",$ONLY," in *",$1,"*) return 0;; esac; return 1; }
rec()  { printf "%s\t%s\t%s\n" "$1" "$2" "$3" >> "$SUMMARY"; }
mark_of() { case "$1" in 0) echo "";; 139|134|11) echo "⚠️SIGSEGV";; *) echo "⚠️rc=$1";; esac; }

# 全部结论词（任一探针的 verdict 都要能被抓到；抓不到才落 (no-verdict)）
VPAT='MLU_CAPABILITY_MATRIX_(PASS|FAIL)[^:]*|CONFORMANCE_(PASS|FAIL)|CONTRACT_INVARIANTS_(PASS|FAIL)|GRAPH_CAPTURE_(PASS|FAIL)[^:]*|STREAM_QUOTA_(PASS|FAIL)[^:]*|STREAM_SEMANTICS_(PASS|PARTIAL|FAIL)[^:]*|STREAM_PRIORITY_SCHED_EFFECT_(PASS|FAIL|NOT_APPLICABLE)|ERROR_RECOVERY_LOOP_(PASS|PARTIAL|FAIL)[^:]*|DUTY_RESPONSE_(PASS|FAIL)|INFER_LEG_(PASS|FAIL)|TRAIN_LEG_(PASS|FAIL)|LEGPARITY_(PASS|FAIL)|SERVE_STANDARD_(PASS|FAIL)|SERVE_LEG_(PASS|FAIL)|SMOKE_[A-Z_]*PASS|[0-9]+ 通过 / [0-9]+ 失败[^|]*|"PASS": (true|false)'

# 跑一步：$1=段名 $2=日志名 $3=容器内命令 $4=可选的 MLU_VISIBLE_DEVICES（默认 $DEV）
step() {
  local id="$1" log="$2" cmd="$3" vis="${4:-$DEV}" rc v
  want "$id" || return 0
  echo "===== [$id] $(date '+%H:%M:%S')  (MLU_VISIBLE_DEVICES=$vis) ====="
  docker exec -e MLU_VISIBLE_DEVICES="$vis" -e DC_BACKEND=cambricon -e DC_ROOT="$DC_ROOT" \
      "${PYTHON_FLAGS[@]}" -e DC_OUT_DIR="$O" -e PYTHONDONTWRITEBYTECODE=1 "$C" \
      bash -lc "cd $P && $cmd" > "$HO/$id-$log.log" 2>&1
  rc=$?
  v=$(grep -aoE "$VPAT" "$HO/$id-$log.log" 2>/dev/null | tail -1)
  [ -z "$v" ] && v="(no-verdict)"
  rec "$id" "$rc$(mark_of $rc)" "$v"
  echo "  rc=$rc$(mark_of $rc)  verdict=$v  （日志 $id-$log.log）"
  grep -aE "汇总|结论|PASS|FAIL|通过|失败" "$HO/$id-$log.log" 2>/dev/null | tail -3 | sed 's/^/    /'
  echo
}

# ---------------------------------------------------------------- 无设备段
# 无设备段：固化物口径下改经 baked_acceptance.py（断言三个包都从镜像内 site-packages 加载，
# 再跑同一份 backend_offline_check.py --installed），仓内副本口径下保持原样。
offline_step() {
  local id="$1" log="$2"
  shift 2
  if [ "$BAKED" = 0 ]; then
    step "$id" "$log" "$PY scripts/backend_offline_check.py $*"
  else
    step "$id" "$log" "cd / && MLU_VISIBLE_DEVICES= TORCH_DEVICE_BACKEND_AUTOLOAD=0 $PY -P $P/../MLU590/probes/baked_acceptance.py $O/$id-imports.json --installed $*"
  fi
}

# @step s01 离线契约自检（无设备）
offline_step s01 offline --backend cambricon

# @step s02 跨后端对称性自检（**显式限四家**，期望 7 通过 / 0 失败）
# ⚠️ 必须显式 --backends：`--all` 会把壁仞桩算进硬判据（见文件头「两处必改 ①」）
offline_step s02 symmetry --all --backends ascend kunlun cambricon ppu

# ---------------------------------------------------------------- 能力 / 契约
# @step c01 能力矩阵探针（厂商扫描 + 统一 API 面）
step c01 capability_matrix "$PY -u probes/probe_capability_matrix_cambricon.py"

# @step c02 B/C 契约探针
step c02 bc_contract "$PY -u probes/probe_bc_contract.py --backend cambricon --out $O/c02_bc_contract.json"

# ---------------------------------------------------------------- 单卡段
# @step s03 真机 smoke
step s03 smoke "$PY -u $R/smoke_runtime.py --backend cambricon"

# @step s04 conformance 13 例
step s04 conf13 "$PY -u $R/conformance/runner.py --backend cambricon --out $O/s04_conf13.json"

# @step s05 conformance 推理 6 例
step s05 confinfer6 "$PY -u $R/conformance/runner.py --backend cambricon --cases infer_cases --out $O/s05_confinfer6.json"

# @step s06 契约不变式 I1–I4
step s06 invariants "$PY -u $R/conformance/runner.py --backend cambricon --cases contract_invariants --out $O/s06_invariants.json"

# ---------------------------------------------------------------- 多流语义
# @step s07 多流语义 8 项（单卡；S13 多设备流绑定在此判「不适用」⇒ 正常回读 PARTIAL）
step s07 stream_sem "$PY -u probes/probe_stream_semantics_full.py"

# @step s07b 多流语义（双可见卡 ⇒ S13 多设备流绑定真行使）
step s07b stream_sem_2card "$PY -u probes/probe_stream_semantics_full.py" "$DEV2"

# ---------------------------------------------------------------- s10（独占卡窗口：三子项连跑）
# @step s10 错误闭环 + 多流 8 项 + 调度效果（T4/T5/T6，PPU 同名段的寒武纪实现）
if want s10; then
  echo "===== [s10] $(date '+%H:%M:%S')  三子项连跑（T4/T5/T6 都要独占设备）====="
  mkdir -p "$HO/s10"
  s10_rc=0; s10_v=""
  # ── T4 错误闭环四类注入（历史基线：闭环 5 / 跳过 0 / 失败 0）
  docker exec -e MLU_VISIBLE_DEVICES="$DEV" -e DC_BACKEND=cambricon -e DC_ROOT="$DC_ROOT" \
      "${PYTHON_FLAGS[@]}" -e DC_OUT_DIR="$O/s10" -e PYTHONDONTWRITEBYTECODE=1 "$C" \
      bash -lc "cd $P && $PY -u $R/proto/proto_error_recovery_loop.py --backend cambricon --out $O/s10/t4_errorloop_cambricon.json" \
      > "$HO/s10-t4_errorloop.log" 2>&1
  rc=$?; [ "$rc" != 0 ] && s10_rc=$rc
  v=$(grep -aoE "ERROR_RECOVERY_LOOP_(PASS|PARTIAL|FAIL)[^:]*" "$HO/s10-t4_errorloop.log" | tail -1)
  s10_v="T4=${v:-(no-verdict)}"
  echo "  T4 错误闭环   rc=$rc  ${v:-(no-verdict)}"
  grep -aE "闭环|closed_loops|skipped|failed|如实跳过" "$HO/s10-t4_errorloop.log" 2>/dev/null | tail -3 | sed 's/^/      /'
  # ── T5 多流语义 8 项（默认双可见卡，理由见文件头；`--rounds 5` 与 PPU 日志逐字可比）
  if [ "$S10_T5" = 1 ]; then
    docker exec -e MLU_VISIBLE_DEVICES="$DEV2" -e DC_BACKEND=cambricon -e DC_ROOT="$DC_ROOT" \
        "${PYTHON_FLAGS[@]}" -e DC_OUT_DIR="$O/s10" -e DC_TAG=_cambricon -e PYTHONDONTWRITEBYTECODE=1 "$C" \
        bash -lc "cd $P && $PY -u probes/probe_stream_semantics_full.py --rounds 5" \
        > "$HO/s10-t5_stream_semantics.log" 2>&1
    rc=$?; [ "$rc" != 0 ] && s10_rc=$rc
    v=$(grep -aoE "STREAM_SEMANTICS_(PASS|PARTIAL|FAIL)[^:]*" "$HO/s10-t5_stream_semantics.log" | tail -1)
    s10_v="$s10_v T5=${v:-(no-verdict)}"
    echo "  T5 多流 8 项  rc=$rc  ${v:-(no-verdict)}  (MLU_VISIBLE_DEVICES=$DEV2)"
  else
    # ⚠️ 关掉也要留痕：overall 会因缺 PASS 判这段失败，提醒结论要去 s07/s07b 读
    s10_v="$s10_v T5=skipped(by-flag,见s07/s07b)"
    echo "  T5 多流 8 项  已按 S10_T5=0 关闭（结论见 s07/s07b）"
  fi
  # ── T6 流优先级「调度效果」（MLU590 是三家里唯一出实质效应的，NOT_APPLICABLE 算失败）
  docker exec -e MLU_VISIBLE_DEVICES="$DEV" -e DC_BACKEND=cambricon -e DC_ROOT="$DC_ROOT" \
      "${PYTHON_FLAGS[@]}" -e DC_OUT_DIR="$O/s10" -e PYTHONDONTWRITEBYTECODE=1 "$C" \
      bash -lc "cd $P && $PY -u probes/probe_stream_priority_sched_effect.py --dev 0 --out $O/s10/t6_sched_effect_cambricon.json" \
      > "$HO/s10-t6_sched_effect.log" 2>&1
  rc=$?; [ "$rc" != 0 ] && s10_rc=$rc
  v=$(grep -aoE "STREAM_PRIORITY_SCHED_EFFECT_(PASS|FAIL|NOT_APPLICABLE)" "$HO/s10-t6_sched_effect.log" | tail -1)
  s10_v="$s10_v T6=${v:-(no-verdict)}"
  echo "  T6 调度效果   rc=$rc  ${v:-(no-verdict)}"
  grep -aE "场景|净效应|结论|胜率|分辨力|正对照" "$HO/s10-t6_sched_effect.log" 2>/dev/null | tail -6 | sed 's/^/      /'
  # 三子项任一 verdict 不是 PASS，整段就不算 PASS（overall 规则里 PARTIAL/NOT_APPLICABLE/no-verdict 都失败）
  case "$s10_v" in *FAIL*|*PARTIAL*|*no-verdict*|*NOT_APPLICABLE*|*skipped*) : ;; *) s10_v="$s10_v ALL_PASS" ;; esac
  rec s10 "$s10_rc$(mark_of $s10_rc)" "$s10_v"
  echo "  → s10 汇总 rc=$s10_rc  verdict=$s10_v"
  echo
fi

# ---------------------------------------------------------------- 图捕获 / 配额 / 职责审计
# @step s11 图捕获（4/4）
step s11 graphcapture "$PY -u probes/probe_graph_capture_stream_v2.py"

# @step s12 流配额（3/3）
step s12 quota "$PY -u probes/probe_stream_quota.py"

# @step s13 职责响应审计（78 项；MLU590 历史基线 68/0/10 —— 口径见文件头）
step s13 duty "$PY scripts/duty_response_audit.py --backend cambricon --out $O/s13_duty.json"

# ---------------------------------------------------------------- l1 两腿
# @step l1 两腿 DC_MODEL 口径（训练 50 步 + 推理 13/13，委派 run_legparity_dcmodel.sh）
if want l1; then
  echo "===== [l1] $(date '+%H:%M:%S')  两腿（DEVS=$DEV2 · MAX_STEPS=50）====="
  if [ -z "$MODEL" ]; then
    # ⚠️ 如实判失败，不静默跳过：env/v1 运行时容器没有模型挂载（见文件头）
    rec l1 1 "(model-missing)"
    echo "  !! 未给 MODEL：env/v1 运行时容器只挂了仓根与 cnmon，容器内看不到模型。"
    echo "     要么给容器加模型挂载，要么传 MODEL=<容器内模型目录> 再跑本段。"
    echo "     宿主模型：/srv/hf_cache/models/models--Qwen--Qwen3-Embedding-0.6B/snapshots/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
  elif ! docker exec "$C" bash -lc "test -f '$MODEL/config.json'" 2>/dev/null; then
    rec l1 1 "(model-missing)"
    echo "  !! 容器内 $MODEL/config.json 不存在 ⇒ 本段如实判失败（不跑空）"
  else
    WK=${WK:-$O_BASE/work}                       # 容器视角工作区（两腿合成缓存 / 软链）
    HWK=$(map_host "$WK") || { echo "  !! 工作区反推失败：$WK"; }
    mkdir -p "$HWK"
    # ⚠️ 核心脚本在**宿主**上执行 ⇒ 必须给宿主视角路径（HP），不能用容器视角的 /workspace/…
    C="$C" PY="$PY" PROTO="$P" WORK="$WK" HOST_WORK="$HWK" MODEL="$MODEL" \
      R="$R" LEG_DC_ROOT="$DC_ROOT" \
      VIS_VAR=MLU_VISIBLE_DEVICES DC_BACKEND=cambricon DC_DIST_BT=cncl \
      DEVS="$DEV2" MAX_STEPS=50 RUNID="leg_$RUNID" \
      bash "$HP/scripts/run_legparity_dcmodel.sh" > "$HO/l1-legparity.log" 2>&1
    rc=$?
    v=$(grep -aoE "VERDICT: LEGPARITY_(PASS|FAIL)|LEGPARITY_(PASS|FAIL)|[0-9]+ 通过 / [0-9]+ 失败" "$HO/l1-legparity.log" | tail -1)
    rec l1 "$rc$(mark_of $rc)" "${v:-(no-verdict)}"
    echo "  rc=$rc$(mark_of $rc)  verdict=${v:-(no-verdict)}"
    grep -aE "INFER_LEG|TRAIN_LEG|\[PASS\]|\[FAIL\]|Δloss" "$HO/l1-legparity.log" | tail -14 | sed 's/^/    /'
    # 两腿原始产物并入本轮证据目录（宿主 cp；不动原目录）
    [ -d "$HWK/legparity_out/leg_$RUNID" ] && cp -r "$HWK/legparity_out/leg_$RUNID" "$HO/l1_legparity_run"
  fi
  echo
fi

# ---------------------------------------------------------------- 服务化（vLLM 应用容器）
# ⚠️ 只 start/stop **本组自己的** 服务容器 $CV；他人容器一个都不动。
cv_up() {
  [ "$SV_MANAGE_CV" = 1 ] || return 0
  docker inspect "$CV" >/dev/null 2>&1 || { echo "  !! 服务容器 $CV 不存在（先 up.sh 起 env/v1）"; return 1; }
  docker start "$CV" >/dev/null 2>&1 && echo "  docker start $CV OK"
  sleep 4
}

# @step sv1 服务标品 SERVE_STANDARD_PASS（STOP_AFTER=1 · 单卡 $DEV）
if want sv1; then
  echo "===== [sv1] $(date '+%H:%M:%S')  服务标品（STOP_AFTER=1 · 卡 $DEV · PORT=$PORT）====="
  if ! cv_up; then rec sv1 1 "(no-serve-container)"; else
    HSV=$(map_host "$O/sv1" "$CV") || HSV="$HO/sv1"
    mkdir -p "$HSV" 2>/dev/null || mkdir -p "$HO/sv1"
    docker exec "$CV" bash -lc "test -f '$SV_MODEL/config.json' && echo '  容器内模型目录 ✓' || echo '  ✗ 容器内模型不存在：$SV_MODEL'"
    docker exec -e DC_BACKEND=cambricon -e DEV="$DEV" -e STOP_AFTER=1 -e PORT="$PORT" \
      -e READY_BUDGET=900 -e SMOKE_TIMEOUT=600 -e MODEL="$SV_MODEL" -e DC_OUT_DIR="$O/sv1" \
      "$CV" bash -lc "cd $P && bash scripts/serve_standard.sh" > "$HO/sv1-serve_driver.log" 2>&1
    rc=$?
    v=$(grep -aoE "SERVE_STANDARD_(PASS|FAIL) \(ready=[01] smoke=[01]\)" \
          "$HSV/serve_standard.log" "$HO/sv1-serve_driver.log" 2>/dev/null | tail -1)
    rec sv1 "$rc$(mark_of $rc)" "${v:-(no-verdict)}"
    echo "  rc=$rc$(mark_of $rc)  verdict=${v:-(no-verdict)}"
    grep -aE "就绪|维度=|冒烟|verdict|用卡后|MiB/" "$HSV/serve_standard.log" 2>/dev/null | tail -8 | sed 's/^/    /'
  fi
  echo
fi

# @step sv2 消费方腿 SERVE_LEG_PASS 10/10（服务 STOP_AFTER=0 + 预热/计时各 5 轮 + 清理）
if want sv2; then
  echo "===== [sv2] $(date '+%H:%M:%S')  消费方腿（消费方同卡 $DEV）====="
  if ! cv_up; then rec sv2 1 "(no-serve-container)"; else
    HSV=$(map_host "$O/sv2" "$CV") || HSV="$HO/sv2"
    mkdir -p "$HSV" 2>/dev/null || mkdir -p "$HO/sv2"
    docker exec -d -e DC_BACKEND=cambricon -e DEV="$DEV" -e STOP_AFTER=0 -e PORT="$PORT" \
      -e READY_BUDGET=900 -e SMOKE_TIMEOUT=600 -e MODEL="$SV_MODEL" -e DC_OUT_DIR="$O/sv2" \
      "$CV" bash -lc "cd $P && bash scripts/serve_standard.sh"
    ready=0
    for i in $(seq 1 90); do
      sleep 10
      code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 "http://127.0.0.1:$PORT/v1/models" 2>/dev/null || echo 000)
      if [ "$code" = "200" ]; then ready=1; echo "  就绪：第 $((i*10)) s（http $code）"; break; fi
    done
    if [ "$ready" = 1 ]; then
      docker exec -e DC_BACKEND=cambricon -e SERVE_PORT="$PORT" -e MLU_VISIBLE_DEVICES="$DEV" \
        -e SERVE_REQ_TIMEOUT=600 "$CV" bash -lc \
        "cd $P && $PY -u $R/proto/proto_infer_serve.py --rounds 5 --out $O/sv2/consumer_warm.json" \
        > "$HO/sv2-consumer_warm.log" 2>&1
      echo "  预热轮 rc=$? $(grep -aoE 'SERVE_LEG_(PASS|FAIL) \| [0-9]+/[0-9]+' "$HO/sv2-consumer_warm.log" | tail -1)"
      docker exec -e DC_BACKEND=cambricon -e SERVE_PORT="$PORT" -e MLU_VISIBLE_DEVICES="$DEV" \
        -e SERVE_REQ_TIMEOUT=600 "$CV" bash -lc \
        "cd $P && $PY -u $R/proto/proto_infer_serve.py --rounds 5 --out $O/sv2/consumer_measured.json" \
        > "$HO/sv2-consumer.log" 2>&1
      rc=$?
      v=$(grep -aoE "SERVE_LEG_(PASS|FAIL) \| [0-9]+/[0-9]+" "$HO/sv2-consumer.log" | tail -1)
      rec sv2 "$rc$(mark_of $rc)" "${v:-(no-verdict)}"
      echo "  计时轮 rc=$rc$(mark_of $rc)  verdict=${v:-(no-verdict)}"
      grep -aE "吞吐|区分度|SERVE_LEG_" "$HO/sv2-consumer.log" | tail -12 | sed 's/^/    /'
    else
      rec sv2 1 "(not-ready)"
      echo "  !! 未在预算内就绪 —— vllm_serve.log 尾："
      tail -10 "$HSV/vllm_serve.log" 2>/dev/null | sed 's/^/    /'
    fi
    # 停机（大小写都要清：TP>1 时 vLLM 子进程名是大写 `VLLM::`；单卡同样清一遍）
    docker exec "$CV" bash -lc 'pkill -f "[s]erve_standard.sh" 2>/dev/null; sleep 1;
        pkill -9 -f "[v]llm serve" 2>/dev/null; pkill -9 -f "VLLM::" 2>/dev/null' || true
    left=99
    for _ in $(seq 1 18); do
      sleep 5
      left=$(docker exec "$CV" bash -lc 'ps -eo pid,stat,cmd | grep -aiE "[v]llm|[s]erve_standard" | grep -v defunct | wc -l' 2>/dev/null || echo 99)
      [ "$left" = 0 ] && break
    done
    echo "  清理后残留进程数=$left"
  fi
  echo
fi

# 收尾：把**本组自己的**服务容器恢复到进场前的 Exited
if [ "$SV_MANAGE_CV" = 1 ] && { want sv1 || want sv2; }; then
  docker stop "$CV" >/dev/null 2>&1 && echo "docker stop $CV OK（恢复进场前状态）"
fi

# 收尾复核：用卡回读（只读）
if [ -z "$ONLY" ] || want s10 || want l1 || want sv1 || want sv2; then
  echo "=== [cli] 收尾复核（卡 $DEV2 显存回读 + cnmon）==="
  docker exec -e MLU_VISIBLE_DEVICES="$DEV2" "$C" bash -lc "$PY -c \"
import torch, torch_mlu
for i in range(torch.mlu.device_count()):
    f, t = torch.mlu.mem_get_info(i)
    print('    dev%d free=%.2f GiB / total=%.2f GiB' % (i, f/2**30, t/2**30))
\"" 2>&1 | tail -3
  cnmon 2>&1 | sed -n '/^| Card/,$p' | head -6 | sed 's/^/  cnmon /'
  echo
fi

# ---------------------------------------------------------------- 汇总
echo "=========== 汇总（$SUMMARY）==========="
column -t -s $'\t' "$SUMMARY" 2>/dev/null || cat "$SUMMARY"
echo
# ⚠️ 失败判定必须**同时**看 rc 与 verdict（PPU 12-16 踩过：委派脚本恒 exit 0，
#    真失败只体现在 verdict 文本 ⇒ 旧写法误报 PASS）。在 PPU 规则基础上多两条：
#    · `NOT_APPLICABLE` 也算失败（寒武纪 T6 历史是 PASS；回读成不适用须人工裁定）
#    · 「N 失败」里 N≥1 也算失败（否则 `7 通过 / 3 失败` 会因含「通过」被放过）
sel_fail() {
  awk -F'\t' 'NR>1 && ($2+0 != 0 || $3 ~ /FAIL|PARTIAL|no-verdict|not-ready|NOT_APPLICABLE|model-missing|no-serve-container|skipped/ \
      || $3 ~ /[1-9][0-9]* 失败/ || $3 !~ /PASS|通过/)' "$SUMMARY"
}
n_fail=$(sel_fail | wc -l | tr -d ' ')
n_all=$(( $(wc -l < "$SUMMARY") - 1 ))
if [ "$n_fail" -eq 0 ]; then
  echo "overall: PASS（$n_all 段 rc=0 且 verdict 均为 PASS、无 FAIL/PARTIAL/no-verdict/NOT_APPLICABLE）"; exit 0
else
  echo "overall: FAIL（$n_fail/$n_all 段 rc≠0 或 verdict 含 FAIL/PARTIAL/no-verdict/not-ready/NOT_APPLICABLE 或缺 PASS）"
  sel_fail | sed 's/^/  /'; exit 1
fi
