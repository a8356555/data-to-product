"""MCP 接頭的測試：不用 AI，也不收費。畫面操作的測試需要 Chrome。
.venv/bin/python -m unittest discover -s ai"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def talk(script, *calls):
    """真的啟動伺服器，照 MCP 的順序講話，回傳每個工具呼叫的結果。"""
    msgs = [
        {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    ]
    msgs += [{"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": n, "arguments": a}} for i, (n, a) in enumerate(calls, 2)]
    r = subprocess.run([sys.executable, str(HERE / script)], input="\n".join(map(json.dumps, msgs)) + "\n", capture_output=True, text=True, timeout=60)
    out = [json.loads(x) for x in r.stdout.splitlines()]
    assert [m["id"] for m in out] == list(range(len(calls) + 2)), r.stderr
    return out[0]["result"], out[1]["result"]["tools"], [m["result"] for m in out[2:]]


class PayablesTest(unittest.TestCase):
    def test_answers_match_the_dashboard(self):
        init, tools, (o, f, e, d) = talk(
            "payables_mcp.py",
            ("overview", {}),
            ("find_items", {"rule": "hold", "limit": 3}),
            ("explain_item", {"id": "4508056976-00040"}),
            ("draft_inquiry", {"id": "4508056976-00040"}),
        )
        self.assertEqual(init["protocolVersion"], "2025-06-18")
        load = lambda r: json.loads(r["content"][0]["text"])
        self.assertEqual(load(o)["counts"]["hold"]["items"], load(f)["total"])
        self.assertEqual(len(load(f)["items"]), 3)
        self.assertIn("查不到收貨紀錄", load(e)["why"][0]["why"])
        self.assertIn("113,890", load(d)["draft"])

    def test_read_only_and_bad_input_is_refused(self):
        _, tools, rs = talk(
            "payables_mcp.py",
            ("find_items", {"rule": "x"}),
            ("find_items", {"vendor": "vendor_9999"}),
            ("explain_item", {"id": "1' or 1=1"}),
            ("find_items", {"sql": "drop"}),
            ("explain_item", {}),
        )
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))
        self.assertTrue(all(r["isError"] for r in rs))


class ScreenTest(unittest.TestCase):
    def test_pay_button_is_blocked_by_code(self):
        _, _, rs = talk("screen_mcp.py", ("search", {"text": "4508056976"}), ("click", {"x": 821, "y": 137}), ("click", {"x": 318, "y": 439}), ("click", {"x": 384, "y": 439}))
        said = [r["content"][0]["text"] for r in rs]
        self.assertTrue(any("「明細」" in s for s in said), said)
        self.assertEqual([r.get("isError") for r in rs], [None, None, True, True])
        self.assertIn("「付款」要由人來按", said[2])


if __name__ == "__main__":
    unittest.main()
