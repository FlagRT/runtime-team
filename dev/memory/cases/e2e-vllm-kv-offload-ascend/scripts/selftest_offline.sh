#!/usr/bin/env bash
# e2e-vllm-kv-offload-ascend 离线自测：不占卡、不起容器、不碰任何进程。
#
# 覆盖的是「不需要 die 也能验」的部分。第 1–6 步里真正要卡的环节（up.sh、aclInit、vLLM 启动、
# connector 在 worker 侧注册、收尾释放）不在这里，只能真跑 run.sh——本自测通过不等于样例通过。
#   A 门禁：PATH 垫片顶替 npu-smi / docker，以 E2E_GATE_ONLY=1 跑 run.sh 第 0 步的 10 个场景
#     （含 RUNBOOK §3 的三种形态：原文无 kv_role / 已含 kv_role / 两者都不含）
#   B 起服务参数链：PATH 垫片顶替 vllm / pkill / curl / npu-smi，跑 launch_in_container.sh → 真实
#     serve_standard.sh，截获它交给 `vllm serve` 的 argv，核对下发的 kv-transfer-config（RUNBOOK §3 原文
#     + kv_role）原样到达，并核对 run.sh 内置的「原文」「下发串」两串的关系
#   C 请求腿 + 汇总：本机 mock 一个 OpenAI 接口跑 e2e_requests.sh，再用合成的日志目录跑
#     make_summary.py 的 PASS 路径与截选生成；检查点 4 逐条口径的正反向用例（content_ok=false 只记录、
#     不判 FAIL；finish_reason 不合法 / HTTP 非 200 才判 FAIL）；缺检查点 1 判 FAIL
# 用法（仓根执行；从别的 worktree 运行时把含 FlagMemory/ 的仓根作为第一个参数）：
#   bash dev/memory/cases/e2e-vllm-kv-offload-ascend/scripts/selftest_offline.sh [仓根]
# 退出码 0 = 全部符合预期。所有产物只落 mktemp 目录、测完即删；这里的响应全是假的，不写 evidence/。
set -uo pipefail

SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CASE="$(cd "$SCRIPTS/.." && pwd)"
ROOT="$(cd "$CASE/../../../.." && pwd)"
FM_WS="${1:-$ROOT}"       # 含 FlagMemory/ 的仓根（run.sh 的 0d 要读 RUNBOOK）
ORIG_PATH="$PATH"
T="$(mktemp -d /tmp/e2e-selftest.XXXXXX)"
PASS_N=0; FAIL_N=0

ok()   { PASS_N=$((PASS_N + 1)); echo "  [OK]   $*"; }
bad()  { FAIL_N=$((FAIL_N + 1)); echo "  [BAD]  $*"; }
check() { local want="$1" got="$2"; shift 2; [ "$got" = "$want" ] && ok "$*（$got）" || bad "$*：期望 $want，实际 $got"; }
free_port() { python3 -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])"; }

cleanup() {
  rm -rf "$T"
  if [ "$FAIL_N" = 0 ]; then echo "selftest: PASS（符合预期 $PASS_N 项）"; exit 0; fi
  echo "selftest: FAIL（符合预期 $PASS_N 项，不符 $FAIL_N 项）"; exit 1
}
trap cleanup EXIT

echo "== A 门禁（E2E_GATE_ONLY=1，npu-smi 与 docker 为垫片）"
EVIDENCE_BEFORE="$(ls -la --time-style=+%s "$CASE/evidence" 2>&1)"
mkdir -p "$T/binA"
# 假 npu-smi，取真实 3 格版式：die 0、3 空闲；die 1 一个进程；die 2 两个进程
cat > "$T/npu.txt" <<'EOF'
+---------------------------+---------------+----------------------------------------------------------------------+
| NPU   Name                | Health        | Power(W)             Temp(C)                 Hugepages-Usage(page)   |
| Chip  Phy-ID              | Bus-Id        | AICore(%)            Memory-Usage(MB)        HBM-Usage(MB)           |
+===========================+===============+======================================================================+
| 0     Ascend910           | OK            | 199.4                33                      0    / 0                |
| 0     0                   | 0000:9D:00.0  | 0                    0    / 0                25000/ 65536            |
+------------------------------------------------------------------------------------------------------------------+
| 0     Ascend910           | OK            | -                    | 33                      0    / 0                |
| 1     1                   | 0000:9F:00.0  | 71                   0    / 0                25777/ 65536            |
+===========================+===============+======================================================================+
| 1     Ascend910           | OK            | 233.3                33                      0    / 0                |
| 0     2                   | 0000:99:00.0  | -                    0    / 0                26918/ 65536            |
+------------------------------------------------------------------------------------------------------------------+
| 1     Ascend910           | OK            | -                    | 32                      0    / 0                |
| 1     3                   | 0000:9B:00.0  | 44                   0    / 0                25000/ 65536            |
+===========================+===============+======================================================================+
+---------------------------+---------------+----------------------------------------------------------------------+
| NPU     Chip              | Process id    | Process name       | Process memory(MB)    | Process id in container |
+===========================+===============+======================================================================+
| 0       1                 | 1509170       | python             | 22939                 | NA                      |
| 1       0                 | 1509171       | python             | 23841                 | NA                      |
| 1       0                 | 1509400       | python             | 12                    | NA                      |
+===========================+===============+======================================================================+
EOF
cat > "$T/binA/npu-smi" <<EOF
#!/usr/bin/env bash
cat "$T/npu.txt"
EOF
cat > "$T/binA/docker" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  "ps -q") [ "${SHIM_HAS_CONTAINER:-0}" = 1 ] && echo deadbeef0000 ;;
  "ps --format "*|"ps -a --format "*|"stats"*) : ;;
  "image inspect "*"--format {{.Id}}")
    echo sha256:2e56022ae5b39930e6df12cbd69cece9156adf2a2a1136952f87c1ef0960315f ;;
  "inspect "*) printf '/someone-else\tfalse\t/dev/davinci0 /dev/davinci1\n' ;;
  *) echo "[shim docker] 未预期的调用: $*" >&2 ;;
esac
EOF
chmod +x "$T/binA/"*
PORT_A="$(free_port)"
gate() {  # $1=标签  其余=传给 run.sh 的 KEY=VAL；打印判定行并核对退出码。GATE_WS 可换掉含 FlagMemory/ 的仓根
  local label="$1" want_rc="$2"; shift 2
  PATH="$T/binA:$ORIG_PATH" env E2E_GATE_ONLY=1 E2E_WORKSPACE_ROOT="${GATE_WS:-$FM_WS}" PORT="$PORT_A" \
    E2E_CASE_LOG_DIR="$T/logA-$label" "$@" bash "$CASE/run.sh" > "$T/outA.txt" 2>&1
  local rc=$?
  grep -E '^\[ERROR\]|选用 die|^gate:' "$T/outA.txt" | sed 's/^/         /'
  check "$want_rc" "$rc" "A/$label"
}
fact_of() { awk -F'\t' -v k="$2" '$1 == k { print $2 }' "$T/logA-$1/facts.tsv"; }

echo "  -- A1 自动挑空闲 die（期望 PASS、选 die 0）"
gate a1 0
grep -q "选用 die=0" "$T/outA.txt" && ok "A/a1 选了 die 0" || bad "A/a1 没选 die 0"
case "$(fact_of a1 runbook_kv_transfer_config_form)" in
  verbatim|with_kv_role) ok "A/a1 记录了 RUNBOOK §3 形态（$(fact_of a1 runbook_kv_transfer_config_form)）" ;;
  *) bad "A/a1 没有记录 RUNBOOK §3 形态：$(tail -3 "$T/logA-a1/run.log")" ;;
esac
echo "  -- A2 指定的 die 有进程（期望 FAIL）"
gate a2 2 INFER_DIE=2
grep -q "INFER_DIE=2 不是空闲 die" "$T/outA.txt" && ok "A/a2 报出 die 2 被占" || bad "A/a2 没报 die 2 被占"
echo "  -- A3 指定空闲 die（期望 PASS、选 die 3）"
gate a3 0 INFER_DIE=3
grep -q "选用 die=3" "$T/outA.txt" && ok "A/a3 选了 die 3" || bad "A/a3 没选 die 3"
echo "  -- A4 指定的 die 不存在（期望 FAIL）"
gate a4 2 INFER_DIE=99
echo "  -- A5 机器已有带卡容器（期望 FAIL，且仍打印各 die 占用）"
gate a5 2 SHIM_HAS_CONTAINER=1
grep -q "机器已有带卡容器在跑" "$T/outA.txt" && ok "A/a5 报出带卡容器" || bad "A/a5 没报带卡容器"
grep -q "^  die 3 " "$T/outA.txt" && ok "A/a5 打印了各 die 占用" || bad "A/a5 没打印各 die 占用"
echo "  -- A6 带卡容器 + 指定的 die 被占（期望 FAIL，两条原因都报）"
gate a6 2 SHIM_HAS_CONTAINER=1 INFER_DIE=1
[ "$(grep -c '^\[ERROR\]' "$T/outA.txt")" = 2 ] && ok "A/a6 报了两条原因" || bad "A/a6 的 [ERROR] 行数不是 2"
echo "  -- A7 一张空闲 die 都没有（期望 FAIL）"
cp "$T/npu.txt" "$T/npu-idle.txt"
printf '| 0       0                 | 1509999       | python             | 100                   | NA                      |\n| 1       1                 | 1509998       | python             | 100                   | NA                      |\n' >> "$T/npu.txt"
gate a7 2
grep -q "没有空闲 die：4 张 die 全部有进程占用" "$T/outA.txt" && ok "A/a7 报出无空闲 die" || bad "A/a7 没报无空闲 die"
cp "$T/npu-idle.txt" "$T/npu.txt"   # 恢复成有空闲 die，下一场景才能走到端口检查
echo "  -- A8 端口上已有服务（期望 FAIL）"
python3 - "$T/port.txt" > /dev/null 2>&1 <<'PY' &
import socket, sys, time
s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1)
open(sys.argv[1], "w").write(str(s.getsockname()[1])); time.sleep(30)
PY
LISTENER_PID=$!
for _ in $(seq 1 50); do [ -s "$T/port.txt" ] && break; sleep 0.2; done
PATH="$T/binA:$ORIG_PATH" env E2E_GATE_ONLY=1 E2E_WORKSPACE_ROOT="$FM_WS" PORT="$(cat "$T/port.txt")" \
  E2E_CASE_LOG_DIR="$T/logA-a8" bash "$CASE/run.sh" > "$T/outA.txt" 2>&1
check 2 "$?" "A/a8"
grep -q "已有服务在监听" "$T/outA.txt" && ok "A/a8 报出端口被占" || bad "A/a8 没报端口被占"
kill "$LISTENER_PID" 2>/dev/null; wait "$LISTENER_PID" 2>/dev/null
# run.sh 内置的两串：原文（RUNBOOK §3 照抄，无 kv_role）与下发串（原文 + kv_role=kv_both）
RUNBOOK_KV="$(sed -n "s/^RUNBOOK_KV_TRANSFER_CONFIG='\(.*\)'$/\1/p" "$CASE/run.sh")"
EFFECTIVE_KV="$(sed -n "s/^KV_TRANSFER_CONFIG='\(.*\)'$/\1/p" "$CASE/run.sh")"
echo "  -- A9 RUNBOOK §3 既不含原文、也不含下发串（期望 ERROR runbook_drift）"
mkdir -p "$T/fm9/FlagMemory/flagmemory/tiering/offload/npu"
cat > "$T/fm9/FlagMemory/flagmemory/tiering/offload/npu/RUNBOOK.md" <<EOF
vllm serve /model \\
  --kv-transfer-config '{"kv_connector":"SomethingElse"}'
EOF
GATE_WS="$T/fm9" gate a9 2
check runbook_drift "$(fact_of a9 error_stage)" "A/a9 中止阶段"
grep -q "RUNBOOK §3 既不含原文" "$T/outA.txt" && ok "A/a9 报出 RUNBOOK 漂移" || bad "A/a9 没报 RUNBOOK 漂移"
echo "  -- A10 RUNBOOK §3 已含带 kv_role 的下发串（期望 PASS，形态 with_kv_role）"
mkdir -p "$T/fm10/FlagMemory/flagmemory/tiering/offload/npu"
cat > "$T/fm10/FlagMemory/flagmemory/tiering/offload/npu/RUNBOOK.md" <<EOF
vllm serve /model \\
  --kv-transfer-config '$EFFECTIVE_KV'
EOF
GATE_WS="$T/fm10" gate a10 0
check with_kv_role "$(fact_of a10 runbook_kv_transfer_config_form)" "A/a10 记录的 RUNBOOK 形态"
[ "$EVIDENCE_BEFORE" = "$(ls -la --time-style=+%s "$CASE/evidence" 2>&1)" ] \
  && ok "A 预检模式没有改动 evidence/" || bad "A 预检模式改动了 evidence/"

echo "== B 起服务参数链（launch_in_container.sh → 真实 serve_standard.sh，vllm 为垫片）"
mkdir -p "$T/binB" "$T/outB"
cat > "$T/binB/vllm" <<EOF
#!/usr/bin/env bash
python3 -c 'import json,sys; print(json.dumps(sys.argv[1:], ensure_ascii=False))' "\$@" > "$T/argv.json"
EOF
printf '#!/usr/bin/env bash\nexit 0\n' > "$T/binB/pkill"      # serve_standard.sh 的 cleanup() 不许真杀任何进程
printf '#!/usr/bin/env bash\nprintf 000\n' > "$T/binB/curl"    # 就绪探测永远不 200，垫片 vllm 退出后脚本即结束
printf '#!/usr/bin/env bash\nexit 0\n' > "$T/binB/npu-smi"
chmod +x "$T/binB/"*
KV="$EFFECTIVE_KV"
python3 - "$RUNBOOK_KV" "$EFFECTIVE_KV" <<'PY' && ok "B/run.sh 内置的「原文」「下发串」关系正确（下发串 = 原文 + kv_role=kv_both，原文无 kv_role）" \
  || bad "B/run.sh 内置的 RUNBOOK_KV_TRANSFER_CONFIG / KV_TRANSFER_CONFIG 关系不对（或 sed 没取到）"
import json
import sys

runbook, effective = (json.loads(a) for a in sys.argv[1:3])
want = dict(runbook)
want["kv_role"] = "kv_both"
assert "kv_role" not in runbook and effective == want, (runbook, effective)
PY
PATH="$T/binB:$ORIG_PATH" E2E_MODELS_CONTAINER_ROOT="$FM_WS/models" E2E_FM_CONTAINER_ROOT="$FM_WS/FlagMemory" \
  bash "$SCRIPTS/launch_in_container.sh" "$ROOT/dev/device-context/prototype/scripts/serve_standard.sh" \
  Qwen2.5-1.5B qwen2.5-1.5b 18123 5 "$KV" "$T/outB" > "$T/outB.txt" 2>&1
check 0 "$?" "B/launch 退出码"
python3 - "$T/argv.json" "$KV" <<'PY' && echo "rc=0" > "$T/b.rc" || echo "rc=1" > "$T/b.rc"
import json
import sys

argv = json.load(open(sys.argv[1]))
want_text = sys.argv[2]
want = json.loads(want_text)
i = argv.index("--kv-transfer-config")
assert argv[0] == "serve", argv
assert argv[i + 1] == want_text and json.loads(argv[i + 1]) == want, argv[i + 1]
assert argv[i - 1] == "--enable-prefix-caching", argv
assert "--enforce-eager" in argv and "--tensor-parallel-size" in argv, argv
assert argv[1].endswith("/Qwen2.5-1.5B") and argv[argv.index("--served-model-name") + 1] == "qwen2.5-1.5b", argv
PY
[ "$(cat "$T/b.rc")" = "rc=0" ] && ok "B/vllm serve 收到的 --kv-transfer-config 与 run.sh 下发串（RUNBOOK §3 原文 + kv_role）的 JSON 逐字相等（单个 argv 元素）" \
  || { bad "B/argv 不符：$(cat "$T/argv.json" 2>/dev/null)"; cat "$T/outB.txt"; }
grep -q "PYTHONPATH 首项=$FM_WS/FlagMemory" "$T/outB.txt" && ok "B/PYTHONPATH 首项是 FlagMemory 仓根" || bad "B/PYTHONPATH 首项不对"
grep -q "\[launch\] 取证钩子=on" "$T/outB.txt" && ok "B/取证钩子默认 on" || bad "B/取证钩子默认没有打开"
PATH="$T/binB:$ORIG_PATH" E2E_CONNECTOR_LOG_HOOK=0 E2E_MODELS_CONTAINER_ROOT="$FM_WS/models" E2E_FM_CONTAINER_ROOT="$FM_WS/FlagMemory" \
  bash "$SCRIPTS/launch_in_container.sh" "$ROOT/dev/device-context/prototype/scripts/serve_standard.sh" \
  Qwen2.5-1.5B qwen2.5-1.5b 18124 5 "$KV" "$T/outB-off" > "$T/outB-off.txt" 2>&1
check 0 "$?" "B/取证钩子 off 时 launch 退出码"
grep -q "\[launch\] 取证钩子=off" "$T/outB-off.txt" && ok "B/E2E_CONNECTOR_LOG_HOOK=0 时取证钩子 off" || bad "B/关不掉取证钩子"
# 宿主侧的开关必须显式传进容器（docker exec 不继承宿主环境变量），否则宿主设 0 时容器内仍是 on、
# summary.json 却记 connector_log_hook=false。第 1 步之后要占卡，离线自测到不了，这里做静态核对。
grep -q 'docker exec -e E2E_CONNECTOR_LOG_HOOK="\$LOG_HOOK" ' "$CASE/run.sh" \
  && ok "B/run.sh 把 E2E_CONNECTOR_LOG_HOOK 显式传给容器内的 launch" \
  || bad "B/run.sh 没有把 E2E_CONNECTOR_LOG_HOOK 传进容器"
python3 - "$SCRIPTS/pyhook" <<'PY' && ok "B/sitecustomize 只给 flagmemory logger 挂 handler（vllm.*、根 logger、其他第三方 logger 都不动）" \
  || bad "B/sitecustomize 副作用超出 flagmemory 这棵树"
import logging
import sys

sys.path.insert(0, sys.argv[1])
root, vllm, other = logging.getLogger(), logging.getLogger("vllm"), logging.getLogger("transformers")
before = (list(root.handlers), root.level, list(vllm.handlers), vllm.level, vllm.propagate, list(other.handlers))
import sitecustomize

fm = logging.getLogger("flagmemory.tiering.offload.npu.npu_worker")
assert len(logging.getLogger("flagmemory").handlers) == 1 and logging.getLogger("flagmemory").level == logging.INFO
assert (list(root.handlers), root.level, list(vllm.handlers), vllm.level, vllm.propagate, list(other.handlers)) == before
PY
PATH="$T/binB:$ORIG_PATH" bash "$SCRIPTS/launch_in_container.sh" x m s 1 1 '{"kv_connector": "X"}' "$T/outB" > /dev/null 2>&1
check 2 "$?" "B/JSON 含空白时拒绝启动"
PATH="$T/binB:$ORIG_PATH" bash "$SCRIPTS/launch_in_container.sh" x > /dev/null 2>&1
check 2 "$?" "B/参数个数不对时拒绝启动"

echo "== C 请求腿 + 汇总（mock OpenAI 接口；响应是假的）"
W="$T/work"; L="$T/logdir"; mkdir -p "$W" "$L/container"
cp -r "$SCRIPTS/requests" "$W/requests"
rm -f "$T/portC.txt" "$T/mock-paths.txt"
# mock 只认 /v1/completions 与 /v1/chat/completions，其余路径照真实 vLLM 回 404（2026-12-10 真机首跑时
# chat 被拼成 /v1/chat 而 404，旧 mock 对任意路径都应答，没拦住）；命中的路径逐条记进 mock-paths.txt
python3 - "$T/portC.txt" "$T/mock-paths.txt" > "$T/mock.log" 2>&1 <<'PY' &
import json, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

free = socket.socket(); free.bind(("127.0.0.1", 0)); port = free.getsockname()[1]; free.close()
open(sys.argv[1], "w").write(str(port))

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _reply(self, code, out):
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_POST(self):
        with open(sys.argv[2], "a") as f:
            f.write(self.path + "\n")
        n = int(self.headers["Content-Length"])
        body = json.loads(self.rfile.read(n)) if n else {}
        if self.path == "/v1/completions":
            text = " Paris, the capital of France." if "France" in body["prompt"] else "The passage is about the history of telescopes."
            choice = {"text": text, "finish_reason": "stop", "index": 0}
            n_in = max(1, len(body["prompt"]) // 4)
        elif self.path == "/v1/chat/completions":
            q = body["messages"][-1]["content"]
            choice = {"message": {"role": "assistant", "content": "Tokyo" if "Japan" in q else "5"},
                      "finish_reason": "stop", "index": 0}
            n_in = 20
        else:
            self._reply(404, b'{"detail":"Not Found"}'); return
        out = json.dumps({"id": "mock", "object": "chat.completion", "model": body["model"], "choices": [choice],
                          "usage": {"prompt_tokens": n_in, "completion_tokens": 7, "total_tokens": n_in + 7}}).encode()
        self._reply(200, out)

srv = HTTPServer(("127.0.0.1", port), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(60)
PY
MOCK_PID=$!
for _ in $(seq 1 50); do [ -s "$T/portC.txt" ] && break; sleep 0.2; done
bash "$SCRIPTS/e2e_requests.sh" "$W" "127.0.0.1:$(cat "$T/portC.txt")" 30 > "$L/requests.log" 2>&1
check 0 "$?" "C/e2e_requests.sh 对 mock 全部 200"
[ "$(ls "$W/responses" | wc -l)" = 7 ] && ok "C/7 份原始响应落盘" || bad "C/响应文件数不是 7"
check "$(printf '/v1/chat/completions\n/v1/chat/completions\n/v1/completions\n/v1/completions\n/v1/completions\n/v1/completions\n/v1/completions')" \
  "$(sort "$T/mock-paths.txt")" "C/mock 实际被调用的路径（chat 必须是 /v1/chat/completions，不能是 /v1/chat）"
check "$(cd "$W/requests" && ls *.json | grep -v '^expectations.json$' | sed 's/$/.response.json/' | sort)" \
  "$(ls "$W/responses" | sort)" "C/响应文件名 = 请求体文件名.response.json"
kill "$MOCK_PID" 2>/dev/null; wait "$MOCK_PID" 2>/dev/null
mv "$W/responses" "$L/container/responses"
cat > "$L/container/vllm_serve.log" <<'EOF'
INFO 12-08 09:00:01 [llm_engine.py:000] non-default args: {'kv_transfer_config': KVTransferConfig(kv_connector='NpuSimpleCPUOffloadConnector', kv_role='kv_both', kv_connector_module_path='flagmemory.tiering.offload.npu', kv_connector_extra_config={'cpu_bytes_to_use': 8589934592}), 'enable_prefix_caching': True}
INFO 12-08 09:00:02 [factory.py:64] Creating v1 connector with name: NpuSimpleCPUOffloadConnector and engine_id: abc-0
INFO 12-08 09:00:02 [simple_cpu_offload_connector.py:89] SimpleCPUOffloadConnector: role=SCHEDULER, per_rank=8.00 GB, world_size=1, mode=eager
INFO 12-08 09:00:10 [gpu_model_runner.py:000] Available KV cache memory: 52.10 GiB
(EP0_PID123) INFO 12-08 09:00:11 [factory.py:64] Creating v1 connector with name: NpuSimpleCPUOffloadConnector and engine_id: abc-0
(EP0_PID123) INFO 12-08 09:00:12 [npu_worker.py:161] NpuSimpleCPUOffloadWorker: 56 unique GPU KV tensors, allocating 18724 CPU blocks (7.99 GB), per-layer page 0.44 MiB
(EP0_PID123) INFO 12-08 09:00:12 [npu_worker.py:179] NpuSimpleCPUOffloadWorker: host memory mode: pinned
EOF
printf '=========== 统一推理服务启动 开始 X ===========\n  ✅ 服务就绪 t=30s\n' > "$L/container/serve_standard.log"
printf 'swap done pid=123 handler=NpuSimpleCPUOffloadWorker\n' > "$L/w2_marker_swap.txt"
printf 'register entered pid=124 n_entries=28\ndedup done n_unique=56 total_bpb=458752 cpu_blocks=18724\nbackend init done pin_modes=[pinned]\nregister COMPLETED\n' > "$L/w2_marker_register.txt"
printf 'cpu_lookup req=a gpu_hit=0 req_hashes=40 -> ext=0 async=False\nmeta store_ev=0 n_store=3 (sampled)\nworker_meta received completed_store={0: 1}\ncpu_lookup req=b gpu_hit=512 req_hashes=4 -> ext=0 async=False\n' > "$L/w2_marker_diag.txt"
printf '1700000000.000 store n_blocks=4 event=0\n1700000001.500 store n_blocks=1 event=1\n1700000002.500 load n_blocks=2 event=2\n' > "$L/w2_marker_transfers.txt"
printf 'someone\tUp 15 hours\timg\n' > "$L/docker-ps-after.txt"
printf '8\t0\t2500\t0\t\n' > "$L/die-table-after.txt"
cp "$T/outA.txt" "$L/run.log"
printf '%s\t%s\n' case x started_at "2026-12-08T09:00:00+08:00" host fake log_dir "$L" \
  runtime_team_head 0000000000000000000000000000000000000000 runtime_team_branch x/y case_dir_uncommitted_files 1 \
  container flagrt-infer-v1-env-v1-910c die 8 image_ref quay.io/ascend/vllm-ascend:v0.20.2rc1-a3 image_id sha256:0000 \
  flagmemory_commit 1111111111111111111111111111111111111111 flagmemory_dirty_tracked_files 0 \
  runbook_kv_transfer_config_form verbatim kv_transfer_config_runbook "$RUNBOOK_KV" kv_transfer_config "$KV" \
  connector_log_hook true \
  serve_standard_sha256 deadbeef model_name Qwen2.5-1.5B model_num_hidden_layers 28 \
  env_up_strict true acl_init_probe true connector_import_probe true service_launch true service_ready true \
  container_removed true leftover_pids 0 die_procs_after 0 ended_at "2026-12-08T09:05:00+08:00" > "$L/facts.tsv"
python3 "$SCRIPTS/make_summary.py" "$L" "$T/summary.json" "$T/excerpt.txt" > "$T/ms.out" 2>&1
check 0 "$?" "C/make_summary.py 退出码"
grep -qx $'RESULT\tPASS' "$T/ms.out" && ok "C/合成的全通过日志目录 ⇒ RESULT PASS" || { bad "C/RESULT 不是 PASS"; cat "$T/ms.out"; }
python3 - "$T/summary.json" "$L" <<'PY'
import json, os, sys
d = json.load(open(sys.argv[1]))
c = d["criteria"]
assert all(v is True for v in c.values()), c
cp = d["checkpoints"]
assert cp["cp1_unique_gpu_kv_tensors"] == 56 and cp["cp1_cpu_blocks"] == 18724 and cp["cp2_host_memory_mode"] == "pinned", cp
assert cp["factory_create_line_count"] == 2 and len(d["requests"]) == 7, (cp, len(d["requests"]))
assert d["runbook_kv_transfer_config_form"] == "verbatim" and json.loads(d["kv_transfer_config"])["kv_role"] == "kv_both"
assert cp["server_args_kv_transfer"] == {"kv_connector": "NpuSimpleCPUOffloadConnector", "kv_role": "kv_both",
                                         "kv_connector_module_path": "flagmemory.tiering.offload.npu"}, cp["server_args_kv_transfer"]
assert all(r["ok"] and r["content_ok"] is not False for r in d["requests"])
assert isinstance(d["observational_connector_markers"]["swap_marker"], str)
m = d["observational_connector_markers"]
assert m["dma_store"] == {"batches": 2, "blocks_total": 5, "blocks_per_batch_max": 4,
                          "first_line": "1700000000.000 store n_blocks=4 event=0"}, m["dma_store"]
assert m["dma_load"]["batches"] == 1 and m["dma_load"]["blocks_total"] == 2, m["dma_load"]
assert m["worker_meta_completed_store_blocks_total"] == 1 and m["diag_cpu_lookup_gpu_hit_max"] == 512, m
assert d["connector_log_sink"] == "harness-sitecustomize-hook", d["connector_log_sink"]
assert sorted(r["endpoint"] for r in d["requests"]) == ["/v1/chat/completions"] * 2 + ["/v1/completions"] * 5
assert all(r["response_file"] == f"container/responses/{r['request_file']}.response.json" for r in d["requests"])
assert all(os.path.isfile(os.path.join(sys.argv[2], r["response_file"])) for r in d["requests"])
print("C-SUMMARY-OK")
PY
[ "$?" = 0 ] && ok "C/summary.json 判据全 true，检查点 1/2 的 N、M、mode 解析正确" || bad "C/summary.json 内容不符：$(cat "$T/ms.out")"
grep -q "NpuSimpleCPUOffloadWorker: 56 unique GPU KV tensors" "$T/excerpt.txt" && grep -q "## 收尾后机器状态" "$T/excerpt.txt" \
  && grep -q "## 下发的 kv-transfer-config 与 RUNBOOK §3 原文" "$T/excerpt.txt" \
  && ok "C/checkpoint-excerpt.txt 含检查点 1 原文、下发串与原文对照、收尾状态" || bad "C/excerpt 内容不符"
# 检查点 4 的逐条口径（make_summary.py 的 request_sane）：content_ok=false（回答没命中 expect_contains）只记录、
# 不判 FAIL；finish_reason 不合法 / HTTP 非 200 / completion_tokens=0 才判 FAIL。每个用例从原始 requests.log
# 出发改写末条 REQUESTS_JSON，再跑 make_summary.py，核对 result、两条请求判据与逐条 content_ok 的记录值。
cp "$L/requests.log" "$T/requests.log.orig"
read -r REQ_N FALSES < <(python3 - "$T/requests.log.orig" <<'PY'   # 末条 REQUESTS_JSON 里的请求条数；全部 content_ok=false 时的记录值
import json, sys

lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
i = max(i for i, ln in enumerate(lines) if ln.startswith("REQUESTS_JSON::"))
n = len(json.loads(lines[i][len("REQUESTS_JSON::"):]))
print(n, json.dumps([False] * n))
PY
)
req_case() {  # $1=标签  $2=说明  $3=期望（JSON：result / criteria 里要核对的项 / content_ok 逐条记录值）  其余=改写步骤
  local label="$1" desc="$2" want="$3" mut_rc rc; shift 3
  python3 - "$T/requests.log.orig" "$L/requests.log" "$@" <<'PY'
import json, sys

src, dst, steps = sys.argv[1], sys.argv[2], sys.argv[3:]
lines = open(src, encoding="utf-8").read().splitlines()
i = max(i for i, ln in enumerate(lines) if ln.startswith("REQUESTS_JSON::"))
reqs = json.loads(lines[i][len("REQUESTS_JSON::"):])
for step in steps:   # <all|条数N>:<字段>=<JSON 值>：按顺序套到全部（或前 N 条）请求上
    head, _, assign = step.partition(":")
    key, _, value = assign.partition("=")
    for r in (reqs if head == "all" else reqs[:int(head)]):
        r[key] = json.loads(value)
lines[i] = "REQUESTS_JSON::" + json.dumps(reqs, ensure_ascii=False)
open(dst, "w", encoding="utf-8").write("\n".join(lines) + "\n")
PY
  mut_rc=$?
  python3 "$SCRIPTS/make_summary.py" "$L" "$T/sumC-$label.json" "$T/exC-$label.txt" > "$T/msC-$label.out" 2>&1
  python3 - "$T/sumC-$label.json" "$want" <<'PY'
import json, sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
want = json.loads(sys.argv[2])
assert d["result"] == want["result"], (d["result"], d["criteria"])
for key, val in want["criteria"].items():
    assert d["criteria"][key] is val, (key, d["criteria"][key], val)
got = [r["content_ok"] for r in d["requests"]]
assert got == want["content_ok"], got
PY
  rc=$?
  [ "$mut_rc:$rc" = 0:0 ] && ok "C/$label：$desc" || { bad "C/$label 不符（改写 rc=$mut_rc，核对 rc=$rc）：$desc"; cat "$T/msC-$label.out"; }
}
req_case content-miss "$REQ_N 条 content_ok 全为 false ⇒ RESULT 仍 PASS，两条请求判据都 true，content_ok 照实记 false" \
  "{\"result\": \"PASS\", \"criteria\": {\"request_completed\": true, \"request_content_sane\": true}, \"content_ok\": $FALSES}" \
  'all:content_ok=false'
[ "$(grep -c 'content_ok=False' "$T/exC-content-miss.txt")" = "$REQ_N" ] \
  && ok "C/content-miss 的截选在请求摘要里逐条照实写 content_ok=False（$REQ_N 条）" || bad "C/content-miss 的截选没有照实写 content_ok=False"
req_case finish-abort "1 条 finish_reason=abort ⇒ request_content_sane=false、RESULT FAIL（request_completed 仍 true）" \
  "{\"result\": \"FAIL\", \"criteria\": {\"request_completed\": true, \"request_content_sane\": false}, \"content_ok\": $FALSES}" \
  'all:content_ok=false' '1:finish_reason="abort"'
req_case http-500 "1 条 HTTP 500（ok=false、error 非空）⇒ 两条请求判据都 false、RESULT FAIL" \
  "{\"result\": \"FAIL\", \"criteria\": {\"request_completed\": false, \"request_content_sane\": false}, \"content_ok\": $FALSES}" \
  'all:content_ok=false' '1:http_code=500' '1:ok=false' '1:error="HTTPError 500"'
req_case tokens-zero "1 条 completion_tokens=0（ok=false）⇒ 两条请求判据都 false、RESULT FAIL" \
  "{\"result\": \"FAIL\", \"criteria\": {\"request_completed\": false, \"request_content_sane\": false}, \"content_ok\": $FALSES}" \
  'all:content_ok=false' '1:completion_tokens=0' '1:ok=false'
cp "$T/requests.log.orig" "$L/requests.log"   # 还原，后面的用例从原始请求记录出发
# 反向：缺检查点 1 的日志 ⇒ FAIL，而不是 PASS
sed -i "/unique GPU KV tensors/d" "$L/container/vllm_serve.log"
python3 "$SCRIPTS/make_summary.py" "$L" "$T/summary2.json" "$T/excerpt2.txt" > "$T/ms2.out" 2>&1
grep -qx $'RESULT\tFAIL' "$T/ms2.out" && ok "C/日志里没有检查点 1 那一行 ⇒ RESULT FAIL" || { bad "C/缺检查点 1 时没有判 FAIL"; cat "$T/ms2.out"; }
grep -q "⚠ 检查点 1/2 的日志行缺失，但 connector marker 显示 worker 侧注册已完成" "$T/excerpt2.txt" \
  && ok "C/缺日志行而 marker 显示注册完成时，截选里给出原因说明" || bad "C/excerpt2 缺少日志行缺失的说明"
