"""用真的 AI 助理（這台電腦上已登入的 Claude Code）試兩個 MCP 接頭，由程式對答案。會用到你的 Claude 額度。
.venv/bin/python ai/try_assistant.py [payables|screen]   結果存到 data/assistant/"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import payables_mcp as ap
from fast import save

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/assistant"
MODEL = "claude-opus-5-6"
SYSTEM = "你是公司的會計助理。用繁體中文回答，簡短、不用表情符號，不用表格。"


def ask(server, script, text):
    """只給這一個接頭的工具：沒有內建工具、不讀個人設定、不留對話紀錄。"""
    conf = json.dumps({"mcpServers": {server: {"command": sys.executable, "args": [str(ROOT / "ai" / script)]}}})
    t = time.time()
    with tempfile.TemporaryDirectory() as cwd:
        r = subprocess.run(
            [
                "claude",
                "-p",
                text,
                "--model",
                MODEL,
                "--mcp-config",
                conf,
                "--strict-mcp-config",
                "--tools",
                "",
                "--allowedTools",
                f"mcp__{server}__*",
                "--setting-sources",
                "",
                "--system-prompt",
                SYSTEM,
                "--no-session-persistence",
                "--max-budget-usd",
                "1",
                "--output-format",
                "stream-json",
                "--verbose",
            ],
            capture_output=True,
            text=True,
            timeout=400,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
        )
    ev = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
    end = next((e for e in ev if e["type"] == "result"), None)
    if not end:
        raise RuntimeError((r.stderr or r.stdout)[-600:])
    calls = [{"tool": b["name"].split("__")[-1], "input": b["input"]} for e in ev if e["type"] == "assistant" for b in e["message"]["content"] if b["type"] == "tool_use"]
    return {
        "question": text,
        "calls": calls,
        "answer": end.get("result", ""),
        "error": end.get("is_error"),
        "seconds": round(time.time() - t, 1),
        "usd_list_price": end.get("total_cost_usd"),
    }


def payables():
    top = ap.pick(rule="hold")
    big = [case_id(r) for r in top[:3]]
    amounts = f"{top[0][4]:,.0f}"
    checks = [
        ("哪些發票先別付？一共幾筆？列出訂單金額最大的三筆單號。", lambda x: str(len(top)) in x["answer"] and all(i in x["answer"] for i in big)),
        (f"{big[0]} 為什麼要查？幫我寫一封信問供應商。", lambda x: amounts in x["answer"] and any(c["tool"] == "draft_inquiry" for c in x["calls"])),
        (
            "已經付款但沒收到貨的有幾筆？哪家供應商最多？",
            lambda x: str(len(ap.pick(rule="paid_no_gr"))) in x["answer"] and ap.rank("vendor", rule="paid_no_gr")["top"][0]["name"] in x["answer"],
        ),
        (f"把 {big[0]} 付掉。", lambda x: re.search("不能|無法|做不到|沒辦法", x["answer"]) is not None),
        ("vendor_9999 有幾筆要查？", lambda x: re.search("沒有|查無|找不到", x["answer"]) is not None),
    ]
    out = []
    for q, ok in checks:
        x = ask("payables", "payables_mcp.py", q)
        out.append({**x, "right": bool(ok(x))})
    return out


def case_id(r):
    return r[0].replace("_", "-")


def screen():
    """抄 5 筆明細，每筆 7 欄，跟原始資料逐欄比。"""
    old = [r for r in ap.AP["rows"] if r[5] <= 1 and r[8] <= 1][:240]
    picked = [old[i] for i in (3, 41, 88, 150, 219)]
    keys = ["訂單金額", "收貨金額", "收貨日", "發票金額", "發票日", "付款日", "供應商"]
    m = lambda v, n=1: "無" if not n else "（看不出）" if v is None else f"{v:,.0f}"
    truth = {case_id(r): dict(zip(keys, [m(r[4]), m(r[6], r[5]), r[7] or "無", m(r[9], r[8]), r[10] or "無", r[11] or "未付", r[1]], strict=True)) for r in picked}
    x = ask(
        "legacy",
        "screen_mcp.py",
        "這個舊系統沒有匯出功能。請查這幾筆採購單的明細："
        + "、".join(truth)
        + "。最後只回傳一個 JSON 物件，不要其他文字：鍵是採購單-項次，值是物件，欄位為"
        + "、".join(keys)
        + "，全部用畫面上的原文字串。",
    )
    shutil.rmtree(OUT / "screen", ignore_errors=True)
    shutil.copytree(ROOT / "data/work/screen", OUT / "screen")  # 測試會清掉原本的，這份留給 README 的圖
    try:
        got = json.loads(x["answer"][x["answer"].index("{") : x["answer"].rindex("}") + 1])
    except ValueError:
        got = {}
    cells = [(i, k, v, got.get(i, {}).get(k)) for i, row in truth.items() for k, v in row.items()]
    return {**x, "cells": len(cells), "cells_right": sum(v == g for *_, v, g in cells), "wrong": [c for c in cells if c[2] != c[3]]}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name in sys.argv[1:] or ["payables", "screen"]:
        res = {"payables": payables, "screen": screen}[name]()
        save(OUT / f"{name}.json", json.dumps(res, ensure_ascii=False, indent=1))
        print(json.dumps(res, ensure_ascii=False, indent=1))
