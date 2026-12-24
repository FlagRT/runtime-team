#!/usr/bin/env bash
# e2e-vllm-kv-offload-ascend 容器内执行体：向已就绪的 vLLM 服务发真实请求。
#
# 用法（由 run.sh 在容器内调用；任何有 python3 的地方也能跑，便于不起服务做离线自测）：
#   e2e_requests.sh <工作目录> <host:port> [单请求超时秒]
# 请求体 = <工作目录>/requests/<endpoint>-<名字>.json（endpoint ∈ completions | chat），原样 POST 到
#   /v1/completions 或 /v1/chat/completions（路径见 PATH_OF；2026-12-10 真机首跑时 chat 被拼成
#   /v1/chat 而 404，离线 mock 又对任意路径都应答，没拦住——现在 mock 对未登记路径回 404）。
#   内容期望 = requests/expectations.json（名字 → 输出应包含的子串，不区分大小写；
#   未列出的只要求输出非空）。每份原始响应整份落盘到 <工作目录>/responses/<请求体文件名>.response.json，
#   末行输出 REQUESTS_JSON::<汇总> 供 scripts/make_summary.py 读取。
# 退出码：全部 HTTP 200 且输出非空 ⇒ 0；否则 1。内容期望不达标只记 content_ok=false，
#   是否判 FAIL 由 make_summary.py 决定。
# 只用 python3 标准库（urllib），直连 127.0.0.1，不走任何代理。
set -uo pipefail
OUT="${1:?usage: e2e_requests.sh <out dir> <host:port> [timeout_s]}"
BASE="${2:?usage: e2e_requests.sh <out dir> <host:port> [timeout_s]}"
TIMEOUT_S="${3:-300}"
exec python3 - "$OUT" "$BASE" "$TIMEOUT_S" <<'PY'
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request

out, base, timeout_s = sys.argv[1], sys.argv[2], float(sys.argv[3])
req_dir = os.path.join(out, "requests")
resp_dir = os.path.join(out, "responses")
os.makedirs(resp_dir, exist_ok=True)

expects = {}
exp_path = os.path.join(req_dir, "expectations.json")
if os.path.exists(exp_path):
    with open(exp_path, encoding="utf-8") as f:
        expects = json.load(f)

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# 请求体文件名的 endpoint 段 → 服务路径（/v1 之后）。未登记的 endpoint 直接判为脚本用法错误。
PATH_OF = {"completions": "completions", "chat": "chat/completions"}


def prompt_of(endpoint, body):
    if endpoint == "chat":
        return body["messages"][-1]["content"]
    return body.get("prompt")


def text_of(endpoint, resp):
    choice = resp["choices"][0]
    if endpoint == "chat":
        return choice["message"].get("content")
    return choice.get("text")


results, all_ok = [], True
for path in sorted(glob.glob(os.path.join(req_dir, "*.json"))):
    req_file = os.path.basename(path)   # 请求体文件名，如 chat-chat1.json
    if req_file == "expectations.json":
        continue
    name = req_file[:-len(".json")]
    endpoint, sep, tag = name.partition("-")
    assert sep, f"请求体文件名须为 <endpoint>-<名字>.json：{name}"
    assert endpoint in PATH_OF, f"未知 endpoint {endpoint!r}（须为 {sorted(PATH_OF)}）：{name}"
    with open(path, "rb") as f:
        payload = f.read()
    body = json.loads(payload)
    prompt = prompt_of(endpoint, body) or ""
    api_path = f"/v1/{PATH_OF[endpoint]}"
    url = f"http://{base}{api_path}"
    rec = {
        "name": tag, "endpoint": api_path, "request_file": req_file, "expect_contains": expects.get(tag),
        "prompt": prompt if len(prompt) <= 240 else prompt[:240] + "…", "prompt_chars": len(prompt),
        "http_code": None, "elapsed_s": None, "text": None, "prompt_tokens": 0,
        "completion_tokens": 0, "finish_reason": None, "error": None,
        "ok": False, "content_ok": None,
    }
    t0 = time.time()
    raw = b""
    try:
        req = urllib.request.Request(
            url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with opener.open(req, timeout=timeout_s) as resp:
            rec["http_code"] = resp.status
            raw = resp.read()
    except urllib.error.HTTPError as e:
        rec["http_code"] = e.code
        raw = e.read()
        rec["error"] = f"HTTPError {e.code}"
    except Exception as e:  # 超时 / 连接失败等
        rec["error"] = f"{type(e).__name__}: {e}"
    rec["elapsed_s"] = round(time.time() - t0, 2)
    with open(os.path.join(resp_dir, f"{req_file}.response.json"), "wb") as f:
        f.write(raw)
    try:
        data = json.loads(raw) if raw else {}
        if rec["http_code"] == 200:
            text = text_of(endpoint, data)
            usage = data.get("usage") or {}
            rec["text"] = text
            rec["prompt_tokens"] = usage.get("prompt_tokens", 0)
            rec["completion_tokens"] = usage.get("completion_tokens", 0)
            rec["finish_reason"] = data["choices"][0].get("finish_reason")
        else:
            rec["error"] = json.dumps(data, ensure_ascii=False)[:400]
    except Exception as e:
        rec["error"] = f"响应解析失败 {type(e).__name__}: {e}"
    text = rec["text"] or ""
    rec["ok"] = bool(rec["http_code"] == 200 and text.strip() and rec["completion_tokens"] > 0)
    if rec["ok"] and rec["expect_contains"]:
        rec["content_ok"] = rec["expect_contains"].lower() in text.lower()
    all_ok = all_ok and rec["ok"]
    results.append(rec)
    shown = " ".join(text.split())[:100]
    print(f"[{'PASS' if rec['ok'] else 'FAIL'}] {tag} {rec['endpoint']} http={rec['http_code']} "
          f"prompt_tokens={rec['prompt_tokens']} completion_tokens={rec['completion_tokens']} "
          f"finish={rec['finish_reason']} {rec['elapsed_s']}s "
          f"content_ok={rec['content_ok']} text={shown!r}")

if not results:
    all_ok = False
    print(f"[FAIL] {req_dir} 下没有请求体文件")
print("REQUESTS_JSON::" + json.dumps(results, ensure_ascii=False))
sys.exit(0 if all_ok else 1)
PY
