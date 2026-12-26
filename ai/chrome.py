"""用程式操作真正的 Chrome：錄影、截圖、驗證、量正確率都用這一份。"""

import base64
import fcntl
import json
import os
import subprocess
import time


class Chrome:
    """透過管線控制 Chrome（--remote-debugging-pipe），不用另外裝套件。"""

    def __init__(self, profile, *flags):
        high = lambda fd: fcntl.fcntl(fd, fcntl.F_DUPFD, 20)
        (cr, pw), (pr, cw) = os.pipe(), os.pipe()
        r, w = high(cr), high(cw)
        cmd = ["google-chrome", "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={profile}", "--hide-scrollbars", "--force-color-profile=srgb", *flags, "about:blank"]
        self.proc = subprocess.Popen(["bash", "-c", f'exec "$@" 3<&{r} 4>&{w}', "chrome", *cmd], pass_fds=(r, w), stderr=subprocess.DEVNULL)
        for fd in (cr, cw, r, w):
            os.close(fd)
        self.w, self.r, self.id = os.fdopen(pw, "wb", 0), os.fdopen(pr, "rb"), 0
        self.buf = b""

    def call(self, method, session=None, **params):
        self.id += 1
        msg = {"id": self.id, "method": method, "params": params, **({"sessionId": session} if session else {})}
        self.w.write(json.dumps(msg).encode() + b"\0")
        while True:
            while b"\0" not in self.buf:
                chunk = self.r.read1(1 << 20)
                if not chunk:
                    raise RuntimeError("Chrome 結束了")
                self.buf += chunk
            line, self.buf = self.buf.split(b"\0", 1)
            m = json.loads(line)
            if m.get("id") == self.id:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m["result"]

    def close(self):
        self.call("Browser.close")
        self.proc.wait(10)

    def page(self, url):
        t = self.call("Target.createTarget", url=url)["targetId"]
        return Page(self, self.call("Target.attachToTarget", targetId=t, flatten=True)["sessionId"])


class Page:
    def __init__(self, chrome, session):
        self.c, self.s = chrome, session

    def js(self, code):
        r = self.c.call("Runtime.evaluate", self.s, expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"]["exception"].get("description", r))
        return r["result"].get("value")

    def shot(self):
        return base64.b64decode(self.c.call("Page.captureScreenshot", self.s, format="png")["data"])

    def ready(self):
        """等網頁的程式都跑完、知道有沒有 AI 模型與語音。"""
        for _ in range(100):
            if self.js("document.readyState==='complete'&&typeof go==='function'"):
                return self.js("window.ready||0")
            time.sleep(0.1)
        raise RuntimeError("網頁沒有載入完成")
