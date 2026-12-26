"""用真實付款紀錄畫出「模擬發票」圖檔，辨識後跟帳上核對，量讀對幾張、抓到幾張改過金額的。
.venv/bin/python pipeline/fake_invoices.py   先跑過 payables.py"""
import json, random, re, sqlite3
from pathlib import Path

from fast import save

ROOT = Path(__file__).resolve().parent.parent
DIR, SITE = ROOT / "data/work/invoices", ROOT / "site"
FONTS = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"]
COUNT, CHANGED = 60, 15


def draw(rng, no, item, vendor, area, date, amount):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    fonts = [f for f in FONTS if Path(f).exists()]
    path = rng.choice(fonts)
    f = lambda s: ImageFont.truetype(path, s, index=3)  # 3 = 繁體
    im = Image.new("RGB", (1000, 700), "white")
    d = ImageDraw.Draw(im)
    label = rng.choice([("採購單號", "總計"), ("訂單編號", "應付總額"), ("PO No.", "合計金額")])
    d.text((60, 40), "請 款 發 票", font=f(44), fill="black")
    d.text((640, 50), "模擬資料", font=f(34), fill="#c33")
    for y, t in ((130, f"發票號碼：{no}"), (180, f"{label[0]}：{item.replace('_', '-')}"), (230, f"供應商：{vendor}"), (280, f"日期：{date}")):
        d.text((60, y), t, font=f(28), fill="#222")
    d.rectangle((60, 350, 940, 470), outline="#444", width=2)
    d.line((60, 405, 940, 405), fill="#444", width=2)
    for x, a, b in ((80, "品項", area), (520, "數量", "1"), (720, "金額", f"{amount:,.0f}")):
        d.text((x, 360), a, font=f(26), fill="#444")
        d.text((x, 418), b, font=f(26), fill="#222")
    d.text((560, 530), f"{label[1]}：{amount:,.0f}", font=f(34), fill="black")
    # 模擬手機翻拍：陰影、雜訊、模糊、歪斜
    a = np.asarray(im).astype(float)
    g = np.random.default_rng(rng.randrange(1 << 30))
    a *= np.linspace(1, rng.uniform(.6, .95), a.shape[1])[None, :, None]
    a += g.normal(0, rng.uniform(3, 16), a.shape)
    im = Image.fromarray(a.clip(0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(rng.uniform(.2, 1.6)))
    im = im.rotate(rng.uniform(-4, 4), expand=True, fillcolor=(110, 105, 100))
    s = rng.uniform(.6, 1)
    return im.resize((int(im.width * s), int(im.height * s)))


def read(lines):
    """從辨識文字抽採購單號與總額；讀不到就留空，交給人。"""
    t = [re.sub(r"\s", "", l) for l in lines]
    po = next((m for l in t if (m := re.search(r"(\d{10})[-—_－](\d{5})(?!\d)", l))), None)
    total = next((m for l in t if (m := re.search(r"(?:總計|總額|合計金額)[:：]?([\d,，.]+)$", l))), None)
    return (f"{po.group(1)}_{po.group(2)}" if po else None), (float(re.sub(r"[,，.]", "", total.group(1))) if total else None)


def main():
    import numpy as np
    from rapidocr import RapidOCR
    engine = RapidOCR(params={"Global.log_level": "error"})
    rng = random.Random(20190118)
    db = sqlite3.connect(ROOT / "data/payables.db")
    pool = db.execute("select id, vendor, area, inv_date, inv from item where comparable = 1 and abs(gr - inv) <= 1 and inv >= 100 order by id").fetchall()
    ledger = {}
    DIR.mkdir(parents=True, exist_ok=True)
    (SITE / "img").mkdir(exist_ok=True)
    res, changed = [], set(rng.sample(range(COUNT), CHANGED))
    for n, (item, vendor, area, date, inv) in enumerate(rng.sample(pool, COUNT)):
        ledger[item] = inv
        printed = inv
        if n in changed:  # 模擬供應商多請款：多一成，或兩個數字對調
            s = str(int(inv))
            swap = int(s[:-2] + s[-1] + s[-2])
            printed = swap if n % 2 and swap != int(inv) else round(inv * 1.1)
        im = draw(rng, f"SIM-{n + 1:04d}", item, vendor, area, date, printed)
        im.save(DIR / f"{n + 1:04d}.jpg", quality=70)
        r = engine(np.array(im)[:, :, ::-1])
        lines = list(r.txts or [])
        po, total = read(lines)
        verdict = "unread" if po is None or total is None else "unknown_po" if po not in ledger else "ok" if abs(ledger[po] - total) <= 1 else "diff"
        res.append({"no": n + 1, "item": item, "changed": n in changed, "printed": printed, "ledger": inv, "po": po, "total": total, "verdict": verdict, "lines": lines})
    show = next(r for r in res if r["changed"] and r["verdict"] == "diff"), next(r for r in res if not r["changed"] and r["verdict"] == "ok")
    for r in show:
        (SITE / "img" / f"sim-{r['no']:04d}.jpg").write_bytes((DIR / f"{r['no']:04d}.jpg").read_bytes())
    out = {"count": COUNT, "po_right": sum(r["po"] == r["item"] for r in res), "total_right": sum(r["total"] == r["printed"] for r in res),
           "changed": CHANGED, "caught": sum(r["changed"] and r["verdict"] == "diff" for r in res),
           "false": sum(not r["changed"] and r["verdict"] == "diff" for r in res), "to_person": sum(r["verdict"] in ("unread", "unknown_po") for r in res),
           "show": [{k: r[k] for k in ("no", "po", "total", "ledger", "verdict")} for r in show]}
    (ROOT / "data/work/invoices.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    p = SITE / "payables-data.js"
    data = json.loads(p.read_text().removeprefix("window.AP="))
    data["ocr"] = out
    save(p, "window.AP=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(json.dumps(out, ensure_ascii=False))
    for r in res:
        if r["po"] != r["item"] or r["total"] != r["printed"]: print({k: r[k] for k in r})


if __name__ == "__main__":
    main()
