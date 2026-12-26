"""本機伺服器：提供網頁，用 Claude 把句子轉成已登記的動作，並在這台電腦上把語音變成文字。
用法：.venv/bin/python ai/serve.py [埠號，預設 8010]
登入資訊由 SDK 自己找（ant auth login 或 ANTHROPIC_API_KEY），不會送到網頁。沒登入時網頁照常可用，改用固定規則。"""

import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

import anthropic
import hear
import scenes

MODEL = "claude-opus-5-6"
MAX_CALLS = 200  # 每次啟動最多問幾句，避免意外花費
MAX_TEXT = 200
MAX_SOUND = 5_000_000  # 約 30 秒未壓縮的錄音


class Unusable(Exception):
    """模型沒有給出可用的動作。"""


class Interpreter:
    def __init__(self, client):
        self.client, self.calls, self.lock = client, 0, Lock()
        self.usage = {"input": 0, "output": 0}

    def ready(self):
        """真的連一次（查模型資訊，不收費），確定登入有效才說可用。"""
        try:
            self.client.models.retrieve(MODEL)
            return True
        except (anthropic.AnthropicError, TypeError) as e:  # 完全沒有登入資訊時，SDK 丟的是 TypeError
            print("AI 模型目前不能用：", type(e).__name__, file=sys.stderr)
            return False

    def ask(self, scene, text, filters):
        with self.lock:
            if self.calls >= MAX_CALLS:
                raise Unusable("已達本次啟動的上限")
            self.calls += 1
        now = {k: v for k, v in filters.items() if k in scenes.SCENES[scene]["fields"] and isinstance(v, str) and v}
        r = self.client.beta.messages.create(
            model=MODEL,
            max_tokens=2000,
            system=scenes.prompt(scene),
            messages=[{"role": "user", "content": f"<filters>{json.dumps(now, ensure_ascii=False)}</filters>\n<sentence>{text}</sentence>"}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": scenes.schema(scene)}},
            fallbacks="default",
            betas=["server-side-fallback-2026-07-01"],
        )
        with self.lock:
            self.usage["input"] += r.usage.input_tokens
            self.usage["output"] += r.usage.output_tokens
        if r.stop_reason != "end_turn":
            raise Unusable(f"stop_reason={r.stop_reason}")
        return scenes.to_action(scene, json.loads([b.text for b in r.content if b.type == "text"][-1]))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, brain, ears, **kw):
        self.brain, self.ears = brain, ears
        super().__init__(*args, directory=str(scenes.SITE), **kw)

    def reply(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """只接受本機網頁的請求，避免別的網站借用這裡花錢。"""
        _, port = self.connection.getsockname()
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if self.path == "/status":
            model = MODEL if self.local() and self.brain and self.brain.ready() else None
            return self.reply(200, {"model": model, "speech": hear.MODEL if self.local() and self.ears else None})
        super().do_GET()

    def hear(self):
        """收一段錄音，只回文字。錄音不存檔，也不送出這台電腦。"""
        if not self.local() or not (self.headers.get("Content-Type") or "").startswith("audio/"):
            return self.reply(403, {"error": "只接受本機網頁的錄音"})
        size = self.headers.get("Content-Length") or ""
        if not size.isdecimal() or not 0 < int(size) <= MAX_SOUND:
            return self.reply(413, {"error": "錄音太長或是空的"})
        if not self.ears:
            return self.reply(503, {"error": "本機語音還沒安裝"})
        try:
            return self.reply(200, {"text": self.ears.hear(self.rfile.read(int(size)))[:MAX_TEXT]})
        except ValueError:
            return self.reply(400, {"error": "這段錄音讀不出來"})

    def do_POST(self):
        if self.path == "/hear":
            return self.hear()
        if self.path != "/ask":
            return self.reply(404, {"error": "沒有這個網址"})
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.reply(403, {"error": "只接受本機網頁的請求"})
        try:
            q = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 5000)))
            scene, text, filters = q["scene"], q["text"].strip(), q["filters"]
            if scene not in scenes.SCENES or not 0 < len(text) <= MAX_TEXT or not isinstance(filters, dict):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply(400, {"error": "請求格式不對"})
        if not self.brain:
            return self.reply(503, {"error": "還沒登入 AI 模型"})
        try:
            return self.reply(200, {"action": self.brain.ask(scene, text, filters)})
        except (Unusable, anthropic.AnthropicError, json.JSONDecodeError) as e:
            print("這句沒有可用的結果：", type(e).__name__, e, file=sys.stderr)
            return self.reply(502, {"error": "AI 模型沒有給出可用的結果"})


def connect():
    try:
        return Interpreter(anthropic.Anthropic(timeout=30))
    except anthropic.AnthropicError as e:
        print("找不到登入資訊，只用固定規則：", type(e).__name__, file=sys.stderr)
        return None


def server(brain, port=0, ears=None):
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, brain=brain, ears=ears))


if __name__ == "__main__":
    s = server(connect(), int(sys.argv[1]) if len(sys.argv) > 1 else 8010, hear.ears())
    print(f"打開 http://127.0.0.1:{s.server_address[1]}/")
    s.serve_forever()
