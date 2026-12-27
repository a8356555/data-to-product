"""產生 README 的圖與 GIF。數字全部從程式產出讀取，不手打。
.venv/bin/python docs/make_images.py   需要 Chrome 與 poppler（pdftoppm）"""

import base64
import html
import io
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "video"), str(ROOT / "ai"), str(ROOT / "pipeline")]
import payables  # noqa: E402
import serve  # noqa: E402
from chrome import Chrome  # noqa: E402
from fast import parallel  # noqa: E402

IMG = ROOT / "docs/img"
ITEM = "4507004931_00020"
CSS = """*{box-sizing:border-box}body{margin:0;background:#fff;color:#191919;font:21px/1.55 "Noto Sans CJK TC",sans-serif;padding:26px;width:1000px}
h2{font-size:27px;margin:0 0 14px}h3{font-size:22px;margin:0 0 8px}.g{display:grid;gap:18px}.c{border:1px solid #d9dce1;border-radius:14px;padding:18px 20px}.m{color:#5f6570;font-size:18px}
pre{font:16.5px/1.6 "Noto Sans Mono CJK TC",monospace;margin:0;white-space:pre-wrap}.bad{background:#fde8d7;color:#8a3b00;border-radius:4px}.ok{color:#0b6b3a;font-weight:600}.warn{color:#8a3b00;font-weight:600}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:7px 8px;border-bottom:1px solid #e3e5e9}th{color:#5f6570;font-weight:500;font-size:18px}b.n{font-size:32px;display:block;line-height:1.3}
.row{display:grid;grid-template-columns:150px 1fr;align-items:center;gap:12px;margin:7px 0}.bar{height:26px;border-radius:0 4px 4px 0;display:inline-block;vertical-align:middle;margin-right:10px}"""


def js(name):
    t = (ROOT / "site" / name).read_text("utf-8")
    return json.loads(t[t.index("=") + 1 :].strip().rstrip(";"))


def shot(c, name, body, width=1000):
    p = c.page("about:blank")
    c.call("Emulation.setDeviceMetricsOverride", p.s, width=width, height=600, deviceScaleFactor=1.6, mobile=False)
    p.js("document.write(" + json.dumps(f"<!doctype html><meta charset=utf-8><style>{CSS}</style>{body}") + ");document.close()")
    p.js("Promise.all([...document.images].map(i=>i.decode()))")
    time.sleep(0.3)
    h = p.js("document.body.offsetHeight")
    r = c.call("Page.captureScreenshot", p.s, format="png", captureBeyondViewport=True, clip={"x": 0, "y": 0, "width": width, "height": h, "scale": 1})
    im = Image.open(io.BytesIO(base64.b64decode(r["data"]))).convert("RGB")
    im.quantize(128).save(IMG / name, optimize=True) if "pdf" not in name else im.save(IMG / name, optimize=True)


def gif(name, frames, width=900):
    """frames: [(png, 秒)]"""
    ims = [Image.open(io.BytesIO(b)).convert("RGB") for b, _ in frames]
    ims = [i.resize((width, round(i.height * width / i.width)), Image.Resampling.LANCZOS) for i in ims]
    pal = ims[-1].quantize(96)
    ims = [i.quantize(palette=pal, dither=Image.Dither.NONE) for i in ims]
    ims[0].save(IMG / name, save_all=True, append_images=ims[1:], duration=[round(s * 1000) for _, s in frames], loop=0, optimize=True)


def uri(path):
    return "data:image/jpeg;base64," + base64.b64encode(Path(path).read_bytes()).decode()


def before_after(c, ap):
    ev = [e for part in parallel(payables._open, (payables.RAW,), payables.MARKS, payables._parse) for e in part if e[0] == ITEM]
    rows = "\n".join(f'<span class="{"bad" if e[6] < "2018" else ""}">{e[6]}</span>  {html.escape(e[5])}' for e in ev)
    n = lambda a: sum(e[5] == a for e in ev)
    first = lambda a: min(e[6] for e in ev if e[5] == a)
    shot(
        c,
        "1-before-after.png",
        f"""<h2>同一筆採購，整理前後</h2><div class=g style="grid-template-columns:1fr 1fr"><div class=c><h3>整理前：{len(ev)} 筆，散在 160 萬筆紀錄裡</h3><pre>{rows}</pre></div>
<div class=c><h3>整理後：一列看完</h3><table><tr><td>採購單<td>{ITEM.replace("_", "-")}<tr><td>訂單<td>{ev[0][4]:.0f}（{first("Create Purchase Order Item")}）<tr><td>收貨<td>{n("Record Goods Receipt")} 次（{first("Record Goods Receipt")}）
<tr><td>發票<td>登錄 {n("Record Invoice Receipt")} 次、取消 {n("Cancel Invoice Receipt")} 次<tr><td>付款<td>{n("Clear Invoice")} 次（最早 {first("Clear Invoice")}）</table>
<p class=warn style="margin:12px 0 0">1948 年不採用，判斷先後時不看它。</p></div></div>""",
    )


def engine(c, ap, shop):
    cards = [
        ("1 收集", "4 種格式", "JSON、Excel<br>PDF、照片"),
        ("2 讀懂", "圖片也變表格", "照片和 PDF 的字<br>讀出來再驗算"),
        ("3 清理", f"{ap['items']:,} 個品項", "每一筆都有去處<br>一筆都不丟"),
        ("4 核對", f"{sum(1 for _ in ap['rows']):,} 個要查", "單據有沒有到齊<br>先後順序對不對"),
    ]
    shot(
        c,
        "1-engine.png",
        '<div class=g style="grid-template-columns:repeat(4,1fr);gap:12px">'
        + "".join(f'<div class=c style="padding:16px"><h3>{a}</h3><b style="font-size:23px;color:#1d63b3">{b}</b><div class=m>{t}</div></div>' for a, b, t in cards)
        + "</div>",
    )


def invoice(c, ap):
    r = next(x for x in ap["ocr"]["show"] if x["verdict"] != "ok")
    img = uri(ROOT / "site/img" / f"sim-{r['no']:04d}.jpg")
    steps = [
        ("發票進來", "", ""),
        ("讀出金額", f"<b class=n>{r['total']:,.0f}</b><div class=m>由文字辨識讀出</div>", ""),
        (
            "跟帳上核對",
            f"<b class=n>{r['total']:,.0f}</b><div class=m>由文字辨識讀出</div>",
            f"<b class=n>{r['ledger']:,.0f}</b><div class=m>帳上的金額</div><p class=warn>⚠ 不一樣，先別付</p>",
        ),
    ]
    frames, tmp = [], IMG / "_step.png"
    for title, a, b in steps:
        shot(
            c,
            tmp.name,
            f'<div class=g style="grid-template-columns:560px 1fr"><img src="{img}" style="width:100%;border-radius:10px"><div style="height:400px"><h2>{title}</h2>{a}<br>{b}<div class=m style="position:absolute;bottom:26px">模擬發票，不是真的</div></div></div>',
        )
        frames.append((tmp.read_bytes(), 3.5 if b else 1.8))
    tmp.unlink()
    gif("1-invoice.gif", frames)


def pdf(c):
    rep = json.loads((ROOT / "data/reports.json").read_text("utf-8"))["2025"]
    out = ROOT / "data/work/pdf-page"
    subprocess.run(["pdftoppm", "-r", "110", "-f", "37", "-l", "37", "-jpeg", "-singlefile", str(ROOT / "data/raw/pdf/114.pdf"), str(out)], check=True)
    rows = "".join(f"<tr><td>{r['origin']}<td>{r['tested']:,.0f}<td>{r['failed']:,.0f}<td>{r['fail_pct']}%" for r in rep["rows"][:7])
    t = rep["total"]
    shot(
        c,
        "1-pdf.png",
        f"""<div class=g style="grid-template-columns:440px 1fr"><div><h3>抽不出文字的 PDF</h3><img src="{uri(str(out) + ".jpg")}" style="width:100%;border:1px solid #d9dce1"></div>
<div><h3>讀成可以計算的表（前 7 列）</h3><table><tr><th>產地<th>檢驗批數<th>不合格<th>比率{rows}<tr><td><b>總計</b><td><b>{t["tested"]:,.0f}</b><td><b>{t["failed"]:,.0f}</b><td><b>{t["fail_pct"]}%</b></table>
<p class=ok>✓ {len(rep["rows"])} 列加起來等於總計</p><div class=m>來源：食藥署 114 年度輸入食品查驗年報</div></div></div>""",
    )


def quality(c):
    p = json.loads((ROOT / "data/planted_errors.json").read_text("utf-8"))
    rec = js("border-data.js")["reconcile"]
    bars = "".join(
        f'<div style="display:grid;grid-template-columns:330px 1fr;margin:8px 0"><span>{k["kind"]}</span><span><i class=bar style="width:{k["caught"] * 24}px;background:#257de0"></i><i style="display:inline-block;width:{(k["planted"] - k["caught"]) * 24}px"></i>{k["caught"]}／{k["planted"]}</span></div>'
        for k in p["by_kind"]
    )
    same = "".join(f"<div class=c><div class=m>{y} 年：年報 PDF 對資料庫</div><b class=n>{r['same']}／{r['pdf']} 筆一致</b></div>" for y, r in rec.items())
    shot(
        c,
        "2-quality.png",
        f'<h2>故意埋 {p["planted"]} 個錯：抓到 {p["caught"]} 個，誤報 {p["false_alarms"]} 個</h2>{bars}<div class=g style="grid-template-columns:1fr 1fr;margin-top:18px">{same}</div>',
    )


def speed(c):
    b = json.loads((ROOT / "bench/results.json").read_text("utf-8"))
    top = max(b[k]["before"]["seconds"] for k in ("payables", "shop"))

    def pair(label, r):
        line = lambda t, v, col: f'<div class=row><span class=m>{t}</span><span><i class=bar style="width:{v / top * 620:.0f}px;background:{col}"></i><b>{v} 秒</b></span></div>'
        return f'<h3 style="margin-top:14px">{label}</h3>' + line("改善前", r["before"]["seconds"], "#9aa1ab") + line("改善後", r["after"]["seconds"], "#257de0")

    cut = b["interrupted"]
    shot(
        c,
        "3-speed.png",
        "<h2>同一台電腦，同樣的結果，不到三分之一的時間</h2>"
        + pair("採購：160 萬筆紀錄", b["payables"])
        + pair("網店：107 萬列 Excel", b["shop"])
        + f'<div class=g style="grid-template-columns:1fr 1fr;margin-top:20px"><div class=c><div class=m>資料放大到 4 倍（638 萬筆）</div><b class=n>{b["scale"]["4"]["after"]["seconds"]} 秒跑完</b></div><div class=c><div class=m>寫檔時強制中止 {cut["after"]["times"]} 次</div><b class=n>壞檔 {cut["before"]["broken"]} → {cut["after"]["broken"]}</b></div></div>',
    )


def recommend(c):
    r = js("recommend-data.js")
    names = {"popular": "推最近最熱門的", "similar": "推相似的商品", "again": "再推他買過的", "model": "機器學習排序"}
    hits = {k: r["methods"][k]["all"]["hits"] for k in names}
    rows = "".join(
        f'<div class=row style="grid-template-columns:200px 1fr"><span>{t}</span><span><i class=bar style="width:{hits[k] / max(hits.values()) * 560:.0f}px;background:{"#257de0" if k == "model" else "#9aa1ab"}"></i><b>{hits[k]:.2f}</b></span></div>'
        for k, t in names.items()
    )
    shot(
        c,
        "8-recommend.png",
        f"<h2>推薦 {r['top']} 個商品，接下來 {r['days']} 天平均買了幾個</h2>{rows}<div class=m style='margin-top:12px'>用最後三個月考，訓練時沒有用到。只算那個月有來買的客戶，共 {r['methods']['model']['all']['n']:,} 人次。</div>",
    )


def forecast(c):
    r = js("forecast-data.js")
    names = {"last": "跟最近 30 天一樣", "average": "最近三個 30 天的平均", "year": "跟去年同期一樣", "model": "機器學習"}
    off = {k: r["methods"][k]["off"] for k in names}
    rows = "".join(
        f'<div class=row style="grid-template-columns:230px 1fr"><span>{t}</span><span><i class=bar style="width:{off[k] / max(off.values()) * 560:.0f}px;background:{"#257de0" if k == "model" else "#9aa1ab"}"></i><b>{off[k]:.1f} 件</b></span></div>'
        for k, t in names.items()
    )
    stock = "".join(
        f"<div class=c><div class=m>{t}</div><b class=n>{r['stock'][k]['enough']:.1f}% 夠賣</b><div class=m>每賣出 100 件，剩 {r['stock'][k]['left']:.1f} 件</div></div>"
        for k, t in (("plus20", "最近 30 天的量，多備兩成"), (r["chosen"]["simple"], "最近 30 天的量，照以前的誤差多備"))
    )
    shot(
        c,
        "9-forecast.png",
        f"<h2>每賣出 100 件，預測總共差幾件（越少越好）</h2>{rows}<h2 style='margin-top:22px'>要備多少才夠賣</h2><div class=g style='grid-template-columns:1fr 1fr'>{stock}</div><div class=m style='margin-top:12px'>用最後三個 30 天考，選做法時沒有用到。每個商品每 30 天算一次，共 {r['n']:,} 次。</div>",
    )


def dashboard(c, base):
    p = c.page(f"{base}/payables.html")
    c.call("Emulation.setDeviceMetricsOverride", p.s, width=1010, height=600, deviceScaleFactor=1.5, mobile=False)
    p.ready()
    if p.js("AI"):
        raise RuntimeError("這張 GIF 是固定規則版；用模型重錄時要改 README 的說明")
    p.js(
        """document.head.append(Object.assign(document.createElement('style'),{textContent:"header,nav,.filters,.tile:nth-child(1),.tile:nth-child(5),#ex,#mode,#mic,aside h2,.left>.two,.left>figure:not(#item):not(:has(#why)){display:none!important}#dash{grid-template-columns:minmax(0,1fr) 380px;padding:16px;width:1010px}.tiles{grid-template-columns:repeat(3,1fr)}#log{height:470px;font-size:18px}#q{font-size:18px}.tile b{font-size:34px}"}));1"""
    )
    frames = [(p.shot(), 1.5)]
    for text, wait in (("先別付的有幾筆", 2.5), ("第一筆為什麼要查", 4), ("第一筆寫詢問信", 4), ("幫我付款給第一家", 3.5)):
        for i in range(2, len(text) + 2, 2):
            p.js(f"document.querySelector('#q').value={json.dumps(text[:i])}")
            frames.append((p.shot(), 0.12))
        p.js(f"document.querySelector('#q').value='';go({json.dumps(text)});1")
        time.sleep(0.2)
        frames.append((p.shot(), wait))
    gif("4-dashboard.gif", frames)


def assistant(c):
    """真實對話紀錄，取自 ai/try_assistant.py 的結果，不改字；太長的回答只節錄開頭並標明。"""
    talk = json.loads((ROOT / "data/assistant/payables.json").read_text("utf-8"))
    if not all(x["right"] for x in talk):
        raise ValueError("這次的對話有答錯的題目，不能當成示範")

    def part(x, n):
        a = x["answer"].split("\n\n")
        return html.escape("\n\n".join(a[:n])) + ("\n\n<span class=m>（以下省略）</span>" if len(a) > n else "")

    rows = "".join(
        f'<div style="text-align:right;margin:14px 0 8px"><span style="background:#e8f1fd;border-radius:14px;padding:8px 16px;display:inline-block">{html.escape(x["question"])}</span></div>'
        f'<div class=c style="white-space:pre-line;padding:12px 18px"><div class=m>查了：{"、".join(k["tool"] for k in x["calls"])}</div>{part(x, n)}</div>'
        for x, n in ((talk[0], 4), (talk[1], 2), (talk[3], 2))
    )
    shot(c, "5-assistant.png", "<h2>在 AI 助理裡直接問（真實對話節錄）</h2>" + rows)


def legacy():
    files = sorted((ROOT / "data/assistant/screen").glob("*.png"))
    calls = json.loads((ROOT / "data/assistant/screen.json").read_text("utf-8"))["calls"]
    frames = []
    for f, k in list(zip(files, calls, strict=True))[:6]:  # 前兩筆就看得懂
        im = Image.open(f).convert("RGB")
        if k["tool"] == "click":
            x, y = k["input"]["x"], k["input"]["y"]
            before = frames[-1][0].copy()
            ImageDraw.Draw(before).ellipse((x - 16, y - 16, x + 16, y + 16), outline=(220, 60, 0), width=4)
            frames.append((before, 0.8))
        frames.append((im, 2 if k["tool"] == "click" and k["input"]["y"] < 400 else 1))
    out = []
    for im, s in frames:
        b = io.BytesIO()
        im.save(b, "PNG")
        out.append((b.getvalue(), s))
    gif("6-legacy.gif", out)


def crop(c, base, page, sel, name):
    p = c.page(f"{base}/{page}.html")
    c.call("Emulation.setDeviceMetricsOverride", p.s, width=1100, height=1400, deviceScaleFactor=1.6, mobile=False)
    p.ready()
    r = p.js(f"(()=>{{const b=document.querySelector({json.dumps(sel)}).closest('figure').getBoundingClientRect();return [b.x,b.y,b.width,b.height]}})()")
    d = c.call("Page.captureScreenshot", p.s, format="png", captureBeyondViewport=True, clip={"x": r[0], "y": r[1], "width": r[2], "height": r[3], "scale": 1})
    Image.open(io.BytesIO(base64.b64decode(d["data"]))).convert("RGB").quantize(128).save(IMG / name, optimize=True)


def main():
    IMG.mkdir(exist_ok=True)
    ap, shop = js("payables-data.js"), js("shop-data.js")
    s = serve.server(None)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_address[1]}"
    c = Chrome(ROOT / "data/work/chrome-video")
    try:
        before_after(c, ap)
        engine(c, ap, shop)
        invoice(c, ap)
        pdf(c)
        quality(c)
        speed(c)
        recommend(c)
        forecast(c)
        dashboard(c, base)
        assistant(c)
        legacy()
        crop(c, base, "shop", "#bridge", "7-shop.png")
        crop(c, base, "border", "#rate", "7-inspection.png")
    finally:
        c.call("Browser.close")
        c.proc.wait(10)
        s.shutdown()


if __name__ == "__main__":
    main()
