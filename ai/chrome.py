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

    def page(self, url, width=0):
        """width：把畫面設成這個寬度再打開；小於 600 當成手機。"""
        t = self.call("Target.createTarget", url="about:blank" if width else url)["targetId"]
        p = Page(self, self.call("Target.attachToTarget", targetId=t, flatten=True)["sessionId"], t)
        if width:
            self.call("Emulation.setDeviceMetricsOverride", p.s, width=width, height=844 if width < 600 else 800, deviceScaleFactor=1, mobile=width < 600)
            self.call("Page.navigate", p.s, url=url)
        return p


class Page:
    def __init__(self, chrome, session, target):
        self.c, self.s, self.t = chrome, session, target

    def js(self, code):
        r = self.c.call("Runtime.evaluate", self.s, expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"]["exception"].get("description", r))
        return r["result"].get("value")

    def shot(self, full=False):
        """full：整頁由上到下（最多 6000 點高），不只第一個畫面。"""
        size = {"x": 0, "y": 0, "width": self.js("innerWidth"), "height": min(6000, self.js("document.documentElement.scrollHeight")), "scale": 1}
        more = {"captureBeyondViewport": True, "clip": size} if full else {}
        return base64.b64decode(self.c.call("Page.captureScreenshot", self.s, format="png", **more)["data"])

    def close(self):
        self.c.call("Target.closeTarget", targetId=self.t)

    def ready(self, have="typeof go==='function'"):
        """等網頁的程式都跑完、知道有沒有 AI 模型與語音。"""
        for _ in range(100):
            if self.js(f"document.readyState==='complete'&&{have}"):
                return self.js("window.ready||0")
            time.sleep(0.1)
        raise RuntimeError("網頁沒有載入完成")
