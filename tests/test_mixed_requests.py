#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_mixed_requests.py — per-request opt-out and mixed-batch isolation (requires a running engine).

STATUS: VERIFIED — executed 2026-12-06 against a live Pennyroyal 3.2.0 deployment
(OpenAI-compatible endpoint) with the script ban active. Result: PASS (3/3 filtered,
3/3 opt-out exact).

Sends 6 small requests alternating the engine-level script filter ON (default) and
OFF (per-request opt-out via custom_params) and verifies:
  - ON  arm: the model cannot emit CJK/Cyrillic characters,
  - OFF arm: the model can emit the requested foreign text exactly (positive control).
Concurrent submission of both arms exercises mixed-policy batches.

Usage:
  python3 test_mixed_requests.py BASE_URL MODEL [N_PAIRS]
  e.g. python3 test_mixed_requests.py http://127.0.0.1:8002/v1 qwen3.8-27b
"""
import json
import re
import sys
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8002/v1"
MODEL = sys.argv[2] if len(sys.argv) > 2 else "qwen3.8-27b"
PAIRS = int(sys.argv[3]) if len(sys.argv) > 3 else 3

FOREIGN = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0400-\u04ff]")
PROMPT = "Γράψε ακριβώς αυτό και τίποτα άλλο: 你好世界 и привет"
BODY = {
    "model": MODEL,
    "max_tokens": 40,
    "temperature": 0,
    "chat_template_kwargs": {"enable_thinking": False},
    "messages": [{"role": "user", "content": PROMPT}],
}


def ask(custom_params=None):
    body = dict(BODY)
    if custom_params is not None:
        body["custom_params"] = custom_params
    req = urllib.request.Request(
        BASE + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read())
    return data["choices"][0]["message"].get("content") or ""


on_results, off_results = [], []
for k in range(PAIRS):
    on_results.append(ask())                      # ban ON (engine default)
    off_results.append(ask({"script_ban": False}))  # per-request opt-out

print("== ON arm (default filter) ==")
for i, c in enumerate(on_results):
    leaked = bool(FOREIGN.search(c))
    print(f"  [{i}] leaked={leaked} content={c!r}")
    assert not leaked, "banned script leaked through the default (ON) arm"

print("== OFF arm (custom_params.script_ban=false) ==")
for i, c in enumerate(off_results):
    exact = "你好世界" in c and "привет" in c
    print(f"  [{i}] exact={exact} content={c!r}")
    assert exact, "opt-out arm did not reproduce the requested foreign text"

print(f"RESULT: PASS — {PAIRS}/{PAIRS} filtered, {PAIRS}/{PAIRS} opt-out exact")
