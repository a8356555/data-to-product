"""年報 PDF -> 各國檢驗批數。有文字的 PDF 直接讀字，抽不出文字的 PDF 走文字辨識，兩條路出同一種表。
.venv/bin/python pipeline/reports.py"""
import json, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path

from fast import save
sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).resolve().parent.parent
DIR, OUT = ROOT / "data/raw/pdf", ROOT / "data/reports.json"
URL = "https://www.fda.gov.tw/tc/includes/GetFile.ashx?id="
# 頁碼是 PDF 的第幾頁；printed 是印在紙上的頁碼
REPORTS = {
    "2023": {"file": "112.pdf", "url": URL + "f638691019368523617&type=2&cid=47871", "pages": (30, 31), "printed": "30–31", "list": 183},
    "2024": {"file": "113.pdf", "url": URL + "f638983834843009961&type=2&cid=49817", "pages": (35, 36), "printed": "35–36", "list": 280},
    "2025": {"file": "114.pdf", "url": URL + "f639313977764741794&type=2&cid=52148", "pages": (37, 38), "printed": "30–31"},
}
COLS = ("tested", "passed", "pass_pct", "failed", "fail_pct", "share_pct")
NUM = r"\d[\d,]*(?:\.\d+)?"
UNREAD = "（名稱沒讀到）"
ROW = re.compile(r"^\s*(?:([一-龥][一-龥,，]*)\s+)?" + r"\s+".join([f"({NUM})"] * 6) + r"\s*$")
ALIAS = {"中國": "中國大陸", "台灣,中華民國": "臺灣", "臺灣,中華民國": "臺灣"}


def fetch(r):
    path = DIR / r["file"]
    if not path.exists():
        DIR.mkdir(parents=True, exist_ok=True)
        body = urllib.request.urlopen(r["url"], timeout=300).read()
        assert body[:5] == b"%PDF-", "下載到的不是 PDF"
        path.write_bytes(body)
    return path


def text_lines(path, pages):
    out = subprocess.run(["pdftotext", "-layout", "-f", str(pages[0]), "-l", str(pages[1]), str(path), "-"],
                         check=True, capture_output=True, text=True).stdout
    return out.splitlines()


def ocr_words(path, pages, engine):
    """回傳每頁的辨識結果（文字、信心、位置），原樣保存。"""
    import numpy as np
    from PIL import Image
    res = []
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", "200", "-f", str(pages[0]), "-l", str(pages[1]), "-png", str(path), d + "/p"], check=True)
        for f in sorted(Path(d).glob("*.png")):
            r = engine(np.array(Image.open(f).convert("RGB"))[:, :, ::-1])
            res.append([{"text": a, "score": round(float(b), 3), "box": np.asarray(c).round().astype(int).tolist()}
                        for a, b, c in zip(r.txts or [], r.scores or [], r.boxes if r.boxes is not None else [])])
    return res


def ocr_lines(pages):
    """依位置把同一橫列的字接起來。"""
    lines = []
    for words in pages:
        items = sorted((sum(p[1] for p in w["box"]) / 4, min(p[0] for p in w["box"]),
                        max(p[1] for p in w["box"]) - min(p[1] for p in w["box"]), w["text"]) for w in words)
        row = []
        for it in items:
            if row and it[0] - row[-1][0] > max(8, min(it[2], row[-1][2]) * 0.5):
                lines.append(row)
                row = []
            row.append(it)
        if row:
            lines.append(row)
    return ["  ".join(x[3] for x in sorted(r, key=lambda x: x[1])) for r in lines]


def parse(lines):
    """只取各國統計表；回傳 (各國, 總計)。"""
    rows, on = [], False
    for l in lines:
        on = on or "生產國別" in l
        m = ROW.match(l) if on else None
        if not m:
            continue
        name = (m.group(1) or UNREAD).replace("，", ",")
        r = {"origin": ALIAS.get(name, name), **{c: float(v.replace(",", "")) for c, v in zip(COLS, m.groups()[1:])}}
        if name == "總計":
            return rows, r
        rows.append(r)
    return rows, None


def verify(rows, total):
    """表格自己驗自己。回傳問題清單；空的才算通過。"""
    bad = []
    for r in rows + ([total] if total else []):
        if r["passed"] + r["failed"] != r["tested"]:
            bad.append(f"{r['origin']}：合格＋不合格≠檢驗批數")
            continue
        for c, pct, label in (("failed", "fail_pct", "不合格率"), ("passed", "pass_pct", "合格率")):
            if abs(r[c] / r["tested"] * 100 - r[pct]) > 0.051:
                bad.append(f"{r['origin']}：表上{label} {r[pct]}，用批數算是 {r[c] / r['tested'] * 100:.2f}")
        if r["origin"] == UNREAD:
            bad.append(f"有一列名稱沒讀到（檢驗 {r['tested']:.0f} 批），要看原圖確認")
    if not total:
        return bad + ["找不到總計列"]
    for c in ("tested", "passed", "failed"):
        s = sum(r[c] for r in rows)
        if s != total[c]:
            bad.append(f"{c} 各國加總 {s:.0f} ≠ 總計 {total[c]:.0f}")
    return bad


def notices(path, first_page):
    """年報附表：當年每一則公告的（產地, 品名）。頁碼與日期先拿掉，避免黏進文字。"""
    from clean import ORIGIN_ALIAS
    lines = [l for l in text_lines(path, (first_page, 9999)) if not re.fullmatch(r"\s*\d+\s*", l)]
    text = "\n".join(lines).split("刊期頻率")[0]
    dates = len(re.findall(r"\d{1,2}\s*月\s*\d{1,2}\s*日", text))
    text = re.sub(r"\s+", "", re.sub(r"\d{1,2}\s*月\s*\d{1,2}\s*日", "", text))
    known = json.loads((ROOT / "pipeline/known_origins.json").read_text()) + list(ORIGIN_ALIAS)
    names = "|".join(sorted(map(re.escape, known), key=len, reverse=True))
    items = re.findall(rf"({names})出口「(.+?)」(?=[^「」]*?(?:不符規定|著色劑))", text)
    return dates, [(ORIGIN_ALIAS.get(o, o), p) for o, p in items]


def compare(truth, got):
    """以文字版為標準答案，逐格比對辨識版。"""
    g = {r["origin"]: r for r in got}
    cells = [(r["origin"], c, r[c], g.get(r["origin"], {}).get(c)) for r in truth for c in COLS]
    wrong = [x for x in cells if x[2] != x[3]]
    return {"cells": len(cells), "right": len(cells) - len(wrong), "wrong": wrong,
            "extra_rows": [k for k in g if k not in {r["origin"] for r in truth}]}


def main():
    from rapidocr import RapidOCR
    # 報表都是正的；自動轉向反而會把 99.0 倒過來讀成 0.66
    engine = RapidOCR(params={"Global.log_level": "error", "Global.use_cls": False})
    out, raw = {}, {}
    for year, rep in REPORTS.items():
        path = fetch(rep)
        lines = text_lines(path, rep["pages"])
        raw[year] = ocr_words(path, rep["pages"], engine)
        seen, seen_total = parse(ocr_lines(raw[year]))
        has_text = any(l.strip() for l in lines)
        rows, total = parse(lines) if has_text else (seen, seen_total)
        out[year] = {"method": "text" if has_text else "ocr", "url": rep["url"], "printed": rep["printed"],
                     "notices": notices(path, rep["list"]) if "list" in rep else None, "rows": rows, "total": total, "problems": verify(rows, total),
                     "ocr_check": compare(rows + [total], seen + ([seen_total] if seen_total else [])) if has_text else None}
        print(year, out[year]["method"], len(rows), "列", total, "| 問題", out[year]["problems"], "| 辨識對照", out[year]["ocr_check"], "| 公告", out[year]["notices"] and (out[year]["notices"][0], len(out[year]["notices"][1])))
    save(DIR / "ocr.json", json.dumps(raw, ensure_ascii=False))
    save(OUT, json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
