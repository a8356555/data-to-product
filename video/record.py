"""自動操作三個頁面並錄成 MP4（無聲、有字幕）。畫面全部來自真正的網頁，不是另外畫的。
.venv/bin/python video/record.py [payables shop border]
已登入 AI 模型時會用模型理解句子（會收費），否則用固定規則；片尾會寫明是哪一種。
只用 Python 內建功能和 Chrome：用 Chrome 截圖、用 Chrome 壓成 H.264，再由這裡包成 MP4。"""
import base64
import fcntl
import json
import os
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ai"))
import serve  # noqa: E402  先加入路徑才找得到

W, H, SCALE, FPS = 1280, 720, 1.5, 15
OUT_W, OUT_H = int(W * SCALE), int(H * SCALE)

# (動作, 內容, 字幕)。say 的內容是 (固定規則用的句子, AI 模型用的口語句子)
SCRIPT = {
    "payables": {
        "title": ("哪些發票，先別付？", "訂單、收貨、發票分散在不同地方，有時付了錢才發現對不起來。", "一家塗料製造商的真實採購紀錄（公開資料，已匿名）"),
        "steps": [
            ("clean", 0, "先把資料對起來：25 萬個採購品項，每一筆都有去處"),
            ("clean", 1, "訂單、收貨、發票三方，由程式逐筆核對"),
            ("clean", 4, "發票圖檔也讀得出來，再跟帳上比對（這一段是模擬發票）"),
            ("dash", None, "整理完就是儀表板：哪些先別付、哪些要回頭追"),
            ("say", ("已付款但沒收貨的有幾筆", "錢付了貨卻沒進來的幫我找一下"), "用一句話操作，左邊畫面跟著變"),
            ("say", ("哪家供應商最多", "是哪幾家廠商最常這樣"), "接著追問"),
            ("say", ("打開第一筆", "第一筆打開我看看"), "看明細：訂單、收貨、發票、付款日一次看完"),
            ("say", ("幫我付款給第一家", "那就幫我把第一家的錢付了吧"), "付款、改帳這類事，它不會做，要由人決定"),
        ],
        "credit": "資料：BPI Challenge 2019，van Dongen（CC BY 4.0）",
    },
    "shop": {
        "title": ("報表上的業績，是真的嗎？", "重複匯出、運費、壞帳混在一起，直接加總就不準。", "一家英國禮品網店的真實訂單（公開資料）"),
        "steps": [
            ("clean", 0, "106 萬列訂單，每一列只歸到一類，加起來剛好等於原始總額"),
            ("clean", 1, "重複的發票、同一商品多種名稱，先整理好"),
            ("dash", None, "整理完就是儀表板：扣掉退貨取消，實際賣多少"),
            ("say", ("為什麼報表數字不一樣", "欸為什麼我自己加總的跟你這邊不一樣"), "先回答最常被問的：數字為什麼不一樣"),
            ("say", ("2011年德國賣多少", "德國那邊2011年做了多少生意"), "用一句話篩選，左邊畫面跟著變"),
            ("say", ("跟去年同期比", "跟前一年比起來是好還是壞"), "只比兩年都完整的月份，不拿半個月比一個月"),
            ("say", ("退貨最多的商品", "哪些東西最常被退錢"), "找出退貨金額最高的商品"),
            ("say", ("利潤多少", "那這樣我們賺多少"), "資料裡沒有成本，它會直說算不出來，不會編數字"),
        ],
        "credit": "資料：Online Retail II，Chen，UCI（CC BY 4.0）",
    },
    "border": {
        "title": ("照片、PDF、表格，對得起來嗎？", "同一件事記在三種地方，人工核對又慢又容易漏。", "食藥署邊境查驗的真實公開資料"),
        "steps": [
            ("clean", 0, "2,715 筆公告，進來幾筆、出去幾筆，都對得起來"),
            ("clean", 4, "PDF 年報也讀成同一種表，再用加總驗算"),
            ("clean", 6, "讀出照片裡的檢驗標籤，跟表格核對，不一致的請人看"),
            ("dash", None, "整理完就是儀表板"),
            ("say", ("只看今年日本的農藥殘留", "我想看今年日本那些農藥超標的"), "用一句話篩選，左邊畫面跟著變"),
            ("say", ("跟去年同期比", "比起去年這個時候呢"), "兩年都只算到同一天，才公平"),
            ("say", ("全部", "條件都拿掉"), "清掉篩選，換一個問題"),
            ("say", ("2025年哪個國家不合格率最高", "2025年哪國被退的比例最高"), "比率只用官方年報的批數，並附上頁碼"),
            ("say", ("哪國最危險", "所以哪一國的東西最不安全"), "資料答不了的問題，它不會硬答"),
        ],
        "credit": "資料：衛生福利部食品藥物管理署（政府資料開放授權條款第 1 版）",
    },
}
END = "把散亂的資料，變成對得起來的數字"


class Chrome:
    """透過管線控制 Chrome（--remote-debugging-pipe），不用另外裝套件。"""

    def __init__(self, profile):
        high = lambda fd: fcntl.fcntl(fd, fcntl.F_DUPFD, 20)
        (cr, pw), (pr, cw) = os.pipe(), os.pipe()
        r, w = high(cr), high(cw)
        cmd = ["google-chrome", "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={profile}", "--hide-scrollbars", "--force-color-profile=srgb", "about:blank"]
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


OVERLAY = """
document.head.append(Object.assign(document.createElement('style'),{textContent:`
 #cap{position:fixed;left:0;right:0;bottom:0;height:60px;background:#14213d;color:#fff;font-size:25px;font-weight:600;display:flex;align-items:center;justify-content:center;z-index:98}
 #cov{position:fixed;inset:0;background:#14213d;color:#fff;z-index:99;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;gap:26px;padding:0 90px}
 #cov b{font-size:58px;line-height:1.25}#cov span{font-size:29px;line-height:1.5}#cov small{font-size:21px;color:#cbd5e1;line-height:1.6}
 body{padding-bottom:70px}#q{outline-offset:1px}`}));
document.body.append(Object.assign(document.createElement('div'),{id:'cap'}),Object.assign(document.createElement('div'),{id:'cov'}));
window.cover=(a)=>{const c=document.querySelector('#cov');c.style.display=a?'flex':'none';if(a)c.replaceChildren(...a.map(([t,x])=>Object.assign(document.createElement(t),{textContent:x})))};
window.cap=t=>document.querySelector('#cap').textContent=t;1
"""


def shoot(page, scene, frames):
    s = SCRIPT[scene]
    q = lambda x: json.dumps(x, ensure_ascii=False)
    hold = lambda sec: frames.append((page.shot(), max(1, round(sec * FPS))))
    page.js("window.ready||0")
    page.js(OVERLAY)
    ai = page.js("AI")
    title, problem, source = s["title"]
    page.js(f"cover([['b',{q(title)}]])")
    hold(1.8)
    page.js(f"cover([['b',{q(title)}],['span',{q(problem)}],['small',{q(source)}]])")
    hold(4)
    page.js("cover(null)")
    for kind, what, caption in s["steps"]:
        page.js(f"cap({q(caption)})")
        if kind == "clean":
            page.js("document.querySelector('[data-v=clean]').click()")
            page.js(f"(()=>{{const c=document.querySelectorAll('#clean .card')[{what}];document.querySelectorAll('#clean .card').forEach(x=>x.style.outline='');c.style.outline='3px solid #e09f3e';scrollTo(0,c.getBoundingClientRect().top+scrollY-70)}})()")
            page.js("Promise.all([...document.images].map(i=>i.decode().catch(()=>0)))")
            hold(4.2)
        elif kind == "dash":
            page.js("document.querySelector('[data-v=dash]').click();scrollTo(0,0)")
            hold(4)
        else:
            text = what[1 if ai else 0]
            hold(1)
            for i in range(1, len(text) + 1):
                page.js(f"document.querySelector('#q').value={q(text[:i])}")
                frames.append((page.shot(), 2))
            hold(0.6)
            page.js(f"document.querySelector('#q').value='';(async()=>{{await go({q(text)})}})()")
            page.js("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            hold(max(4.5, len(page.js("document.querySelector('#log').lastChild.textContent")) / 14))
    how = f"句子由 AI 模型（{ai}）理解，數字由程式計算" if ai else "這支影片用固定規則理解句子，還沒連 AI 模型"
    page.js(f"cover([['b',{q(END)}],['small',{q(s['credit'])}],['small',{q(how)}]])")
    hold(5)


ENCODER = """
(async()=>{const o=window.out=[];const enc=window.enc=new VideoEncoder({error:e=>window.err=String(e),output:(c,m)=>{const b=new Uint8Array(c.byteLength);c.copyTo(b);let s='';for(let i=0;i<b.length;i+=8192)s+=String.fromCharCode(...b.subarray(i,i+8192));
 if(m&&m.decoderConfig&&m.decoderConfig.description&&!window.avcc){const d=m.decoderConfig.description,a=new Uint8Array(d.buffer||d,d.byteOffset||0,d.byteLength);window.avcc=btoa(String.fromCharCode(...a))}
 o.push([c.type==='key',btoa(s)])}});
 const cfg={codec:'avc1.640028',width:%d,height:%d,framerate:%d,bitrate:5000000,latencyMode:'quality',avc:{format:'avc'}};if(!(await VideoEncoder.isConfigSupported(cfg)).supported)throw Error('不支援 H.264');enc.configure(cfg);window.n=0;
 window.add=async(png,count)=>{const b=await createImageBitmap(await(await fetch('data:image/png;base64,'+png)).blob());for(let i=0;i<count;i++){const f=new VideoFrame(b,{timestamp:Math.round(window.n*1e6/%d),duration:Math.round(1e6/%d)});enc.encode(f,{keyFrame:window.n%%(%d*4)===0});f.close();window.n++}b.close();while(enc.encodeQueueSize>30)await new Promise(r=>setTimeout(r,5));if(window.err)throw Error(window.err)};return 1})()
""" % (OUT_W, OUT_H, FPS, FPS, FPS, FPS)


def mp4(samples, avcc):
    """把 H.264 片段包成標準 MP4：一條影像軌、固定每秒格數、沒有聲音。"""
    box = lambda kind, *body: struct.pack(">I", 8 + sum(map(len, body))) + kind + b"".join(body)
    full = lambda kind, *body, flags=0: box(kind, struct.pack(">I", flags), *body)
    u32 = lambda *v: struct.pack(f">{len(v)}I", *v)
    n, tick = len(samples), 1000
    dur, ts = n * tick, FPS * tick
    matrix = u32(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    entry = box(b"avc1", bytes(6), struct.pack(">H", 1), bytes(16), struct.pack(">HHIIIH", OUT_W, OUT_H, 0x480000, 0x480000, 0, 1), bytes(32), struct.pack(">Hh", 24, -1), box(b"avcC", avcc))
    keys = [i + 1 for i, (k, _) in enumerate(samples) if k]
    ftyp = box(b"ftyp", b"isom", u32(512), b"isomavc1mp42")

    def moov(offset):
        stbl = box(b"stbl", full(b"stsd", u32(1), entry), full(b"stts", u32(1, n, tick)), full(b"stss", u32(len(keys), *keys)), full(b"stsc", u32(1, 1, n, 1)),
                   full(b"stsz", u32(0, n, *[len(b) for _, b in samples])), full(b"stco", u32(1, offset)))
        minf = box(b"minf", full(b"vmhd", bytes(8), flags=1), box(b"dinf", full(b"dref", u32(1), full(b"url ", flags=1))), stbl)
        mdia = box(b"mdia", full(b"mdhd", u32(0, 0, ts, dur), struct.pack(">HH", 0x55C4, 0)), full(b"hdlr", u32(0), b"vide", bytes(12), b"video\0"), minf)
        tkhd = full(b"tkhd", u32(0, 0, 1, 0, dur), bytes(16), matrix, u32(OUT_W << 16, OUT_H << 16), flags=3)
        mvhd = full(b"mvhd", u32(0, 0, ts, dur, 0x10000), struct.pack(">H", 0x100), bytes(10), matrix, bytes(24), u32(2))
        return box(b"moov", mvhd, box(b"trak", tkhd, mdia))

    head = len(ftyp) + len(moov(0)) + 8
    return ftyp + moov(head) + box(b"mdat", *[b for _, b in samples])


def main():
    names = sys.argv[1:] or list(SCRIPT)
    s = serve.server(serve.connect())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_address[1]}"
    (ROOT / "video" / "out").mkdir(exist_ok=True)
    c = Chrome(ROOT / "data" / "work" / "chrome-video")
    try:
        for name in names:
            p = c.page(f"{base}/{name}.html")
            c.call("Emulation.setDeviceMetricsOverride", p.s, width=W, height=H, deviceScaleFactor=SCALE, mobile=False)
            for _ in range(100):
                if p.js("document.readyState==='complete'&&typeof go==='function'"):
                    break
                time.sleep(0.1)
            frames = []
            shoot(p, name, frames)
            e = c.page(f"{base}/index.html")
            e.js(ENCODER)
            for png, count in frames:
                e.js(f"add('{base64.b64encode(png).decode()}',{count})")
            e.js("enc.flush()")
            n = e.js("out.length")
            samples = [(k, base64.b64decode(b)) for i in range(0, n, 50) for k, b in e.js(f"out.slice({i},{i + 50})")]
            f = ROOT / "video" / "out" / f"{name}.mp4"
            f.write_bytes(mp4(samples, base64.b64decode(e.js("avcc"))))
            print(f"{f}  {n / FPS:.0f} 秒  {f.stat().st_size / 1e6:.1f} MB")
    finally:
        c.call("Browser.close")
        c.proc.wait(10)
    s.shutdown()


if __name__ == "__main__":
    main()
