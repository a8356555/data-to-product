"""最小的 MCP 伺服器（stdio，一行一個 JSON）。只用標準函式庫。"""

import json
import sys

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


class Refused(Exception):
    """做不到或不該做。文字會回給 AI 助理。"""


def text(x):
    return {"type": "text", "text": x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)}


def handle(m, name, instructions, tools):
    """tools: {名稱: (說明, 欄位, 必填, 函式, 是否唯讀)}。通知不回覆。"""
    if not isinstance(m, dict) or "id" not in m:
        return None
    ok = lambda r: {"jsonrpc": "2.0", "id": m["id"], "result": r}
    bad = lambda code, t: {"jsonrpc": "2.0", "id": m["id"], "error": {"code": code, "message": t}}
    p = m.get("params") or {}
    if m.get("method") == "initialize":
        want = p.get("protocolVersion")
        return ok(
            {
                "protocolVersion": want if want in VERSIONS else VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": name, "version": "1.0"},
                "instructions": instructions,
            }
        )
    if m.get("method") == "ping":
        return ok({})
    if m.get("method") == "tools/list":
        return ok(
            {
                "tools": [
                    {
                        "name": k,
                        "description": d,
                        "inputSchema": {"type": "object", "properties": f, "required": r, "additionalProperties": False},
                        "annotations": {"readOnlyHint": ro, "destructiveHint": False, "openWorldHint": False},
                    }
                    for k, (d, f, r, _, ro) in tools.items()
                ]
            }
        )
    if m.get("method") != "tools/call":
        return bad(-32601, "沒有這個方法")
    if p.get("name") not in tools:
        return bad(-32602, "沒有這個工具")
    _, fields, required, fn, _ = tools[p["name"]]
    args = p.get("arguments") or {}
    try:
        kinds = {"string": str, "integer": int}
        for k, v in args.items():
            if k not in fields or not isinstance(v, kinds[fields[k]["type"]]) or isinstance(v, bool):
                raise Refused(f"欄位 {k} 不對")
        if miss := [k for k in required if k not in args]:
            raise Refused("少了欄位：" + "、".join(miss))
        out = fn(**args)
        return ok({"content": out if isinstance(out, list) else [text(out)]})
    except Refused as e:
        return ok({"content": [text(str(e))], "isError": True})


def serve(name, instructions, tools):
    lines, answers = (open(f.fileno(), m, encoding="utf-8", closefd=False) for f, m in ((sys.stdin, "r"), (sys.stdout, "w")))
    for line in lines:
        try:
            r = handle(json.loads(line), name, instructions, tools)
        except json.JSONDecodeError:
            r = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "不是 JSON"}}
        if r:
            print(json.dumps(r, ensure_ascii=False), file=answers, flush=True)
