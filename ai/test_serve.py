"""伺服器測試，用假的模型回覆。只驗證程式接法，不代表模型聽得懂。
執行：.venv/bin/python -m unittest discover -s ai"""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from types import SimpleNamespace as NS
from unittest import mock

import hear
import serve

GOOD = {"action": "filter", "topic": "", "by": "", "n": 0, "clear": [], "rule": "paid_no_gr", "area": "", "month": "", "vendor": ""}

GOOD_TEXT = json.dumps(GOOD)


class Fake:
    """假的 SDK client：記下送了什麼，回傳指定內容。"""

    def __init__(self, stop="end_turn", text=GOOD_TEXT):
        self.sent = {}

        def create(**kw):
            self.sent = kw
            return NS(stop_reason=stop, content=[NS(type="text", text=text)], usage=NS(input_tokens=10, output_tokens=5))

        self.beta = NS(messages=NS(create=create))
        self.models = NS(retrieve=lambda m: NS(id=m))


class Local(unittest.TestCase):
    def start(self, brain, ears=None):
        s = serve.server(brain, ears=ears)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.url = f"http://127.0.0.1:{s.server_address[1]}"

    def post(self, body, **headers):
        return self.send("/ask", json.dumps(body).encode(), {"Content-Type": "application/json", **headers})

    def send(self, path, data, headers):
        r = urllib.request.Request(self.url + path, data, headers)
        try:
            with urllib.request.urlopen(r) as f:
                return f.status, json.load(f)
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.load(e)


class ServeTest(Local):
    ASK = {"scene": "payables", "text": "付了錢貨沒到的", "filters": {"area": "Packaging", "x": "不該送出"}}

    def test_returns_registered_action_and_sends_only_sentence_and_filters(self):
        fake = Fake()
        self.start(serve.Interpreter(fake))
        self.assertEqual(self.post(self.ASK), (200, {"action": {"a": "filter", "f": {"rule": "paid_no_gr"}, "clear": []}}))
        self.assertEqual(fake.sent["messages"][0]["content"], '<filters>{"area": "Packaging"}</filters>\n<sentence>付了錢貨沒到的</sentence>')

    def test_unusable_replies_are_errors_not_actions(self):
        for fake in (Fake(stop="refusal"), Fake(stop="max_tokens"), Fake(stop="schema_enforcement_failed"), Fake(text="{")):
            self.start(serve.Interpreter(fake))
            self.assertEqual(self.post(self.ASK)[0], 502)

    def test_rejects_other_sites_and_bad_input(self):
        fake = Fake()
        self.start(serve.Interpreter(fake))
        self.assertEqual(self.post(self.ASK, Host="evil.example")[0], 403)
        self.assertEqual(self.post(self.ASK, **{"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.post({**self.ASK, "text": "長" * 201})[0], 400)
        self.assertEqual(self.post({**self.ASK, "scene": "無"})[0], 400)
        self.assertEqual(fake.sent, {})

    def test_call_limit(self):
        brain = serve.Interpreter(Fake())
        brain.calls = serve.MAX_CALLS
        self.start(brain)
        self.assertEqual(self.post(self.ASK)[0], 502)

    def test_no_credentials_means_not_ready(self):
        """用真的 SDK，但拿掉所有登入資訊；不會連網。"""
        env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {**env, "HOME": home, "XDG_CONFIG_HOME": home}, clear=True):
            brain = serve.connect()
            self.assertFalse(brain and brain.ready())

    def test_works_without_login(self):
        self.start(None)
        with urllib.request.urlopen(self.url + "/status") as f:
            self.assertEqual(json.load(f), {"model": None, "speech": None})
        self.assertEqual(self.post(self.ASK)[0], 503)


class HearTest(Local):
    SOUND = {"Content-Type": "audio/webm;codecs=opus"}

    def test_recording_becomes_text_only(self):
        self.start(None, NS(hear=lambda sound: "先別付" if sound == b"abc" else ""))
        self.assertEqual(self.send("/hear", b"abc", self.SOUND), (200, {"text": "先別付"}))

    def test_other_sites_bad_types_and_long_recordings_are_refused(self):
        heard = []
        self.start(None, NS(hear=lambda sound: heard.append(sound) or ""))
        self.assertEqual(self.send("/hear", b"abc", {**self.SOUND, "Host": "evil.example"})[0], 403)
        self.assertEqual(self.send("/hear", b"abc", {"Content-Type": "text/plain"})[0], 403)
        with mock.patch.object(serve, "MAX_SOUND", 2):
            self.assertEqual(self.send("/hear", b"abc", self.SOUND)[0], 413)
        self.assertEqual(heard, [])

    def test_unreadable_recording_and_missing_model_are_errors(self):
        def broken(sound):
            raise ValueError

        self.start(None, NS(hear=broken))
        self.assertEqual(self.send("/hear", b"abc", self.SOUND)[0], 400)
        self.start(None)
        self.assertEqual(self.send("/hear", b"abc", self.SOUND)[0], 503)

    def test_distance_counts_wrong_characters(self):
        self.assertEqual(hear.distance("先別付", "先別付"), 0)
        self.assertEqual(hear.distance("收到貨的", "收到獲得"), 2)
        self.assertEqual(hear.plain("哪些發票，先別付？ A"), "哪些發票先別付a")


if __name__ == "__main__":
    unittest.main()
