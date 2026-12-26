"""網店銷售：從直接加總，一步步扣到實際商品淨銷售。來源 UCI Online Retail II（真實英國網店）。只用標準函式庫。
python3 pipeline/shop.py"""

import html
import io
import json
import re
import sqlite3
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from functools import lru_cache
from itertools import chain
from pathlib import Path
from xml.etree.ElementTree import iterparse

from fast import fetch, parallel, save_js, swap

ROOT = Path(__file__).resolve().parent.parent
RAW, DB, OUT = ROOT / "data/raw/shop/shop.zip", ROOT / "data/shop.db", ROOT / "site/shop-data.js"
URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
COUNTRY = {
    "United Kingdom": "英國",
    "EIRE": "愛爾蘭",
    "Germany": "德國",
    "France": "法國",
    "Netherlands": "荷蘭",
    "Spain": "西班牙",
    "Switzerland": "瑞士",
    "Belgium": "比利時",
    "Portugal": "葡萄牙",
    "Australia": "澳洲",
    "Channel Islands": "海峽群島",
    "Italy": "義大利",
    "Norway": "挪威",
    "Sweden": "瑞典",
    "Cyprus": "賽普勒斯",
    "Finland": "芬蘭",
    "Austria": "奧地利",
    "Denmark": "丹麥",
    "Greece": "希臘",
    "Japan": "日本",
    "USA": "美國",
    "Poland": "波蘭",
    "Unspecified": "未註明",
    "United Arab Emirates": "阿聯",
    "Singapore": "新加坡",
    "Israel": "以色列",
    "Malta": "馬爾他",
    "Hong Kong": "香港",
    "Iceland": "冰島",
    "Lithuania": "立陶宛",
    "Canada": "加拿大",
    "Bahrain": "巴林",
    "RSA": "南非",
    "Thailand": "泰國",
    "Brazil": "巴西",
    "European Community": "歐盟（未註明國家）",
    "Korea": "韓國",
    "Lebanon": "黎巴嫩",
    "Nigeria": "奈及利亞",
    "Bermuda": "百慕達",
    "Saudi Arabia": "沙烏地阿拉伯",
    "Czech Republic": "捷克",
    "West Indies": "西印度群島",
}
NOT_PRODUCT = re.compile(r"^(POST|DOT|C2|C3|M|D|S|B|BANK CHARGES|ADJUST2?|AMAZONFEE|CRUK|TEST\d*|GIFT.*)$")


MARKS = (b"</row>", b"<sheetData>", b"</sheetData>")
ROW = re.compile(rb"<row[^>]*>(.*?)</row>", re.S)
CELL = re.compile(rb'<c r="([A-Z]+)\d+"([^>]*)><v>([^<]*)</v>')  # 一般的格子
ANY = re.compile(rb'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', re.S)  # 有公式或直接寫字的格子，慢一點但都讀得到
VALUE = re.compile(rb"<v[^>]*>([^<]*)</v>|<t[^>]*>([^<]*)</t>")


def _book(path):
    outer = zipfile.ZipFile(path)
    return zipfile.ZipFile(io.BytesIO(outer.read(next(n for n in outer.namelist() if n.endswith(".xlsx")))))


def _open(path, name):
    return _book(path).open(name)


def _cells(row):
    for col, kind, body in ANY.findall(row):
        got = VALUE.findall(body)
        if got:
            yield col, kind, b"".join(a or b for a, b in got)


def _parse(block, text):
    plain = b"<f" not in block and b"<is>" not in block
    out, cells = [], 0
    for row in ROW.findall(block):
        r = [""] * 8
        for col, kind, v in CELL.findall(row) if plain else _cells(row):
            if len(col) > 1 or col > b"H":
                raise ValueError("多了沒看過的欄位 " + col.decode())
            r[col[0] - 65] = text[int(v)] if b't="s"' in kind else html.unescape(v.decode())
            cells += 1
        out.append(r)
    if plain and cells != block.count(b"<v"):
        raise ValueError("有讀不懂的格子，停止以免漏算")
    return out


def sheets():
    """不靠套件讀 xlsx：它就是一包 XML。逐列產生 (工作表, 8 個欄位)。"""
    z = _book(RAW)
    text = []
    for _, e in iterparse(z.open("xl/sharedStrings.xml")):
        if e.tag == N + "si":
            text.append("".join(t.text or "" for t in e.iter(N + "t")))
            e.clear()
    for no, name in enumerate(sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+.xml", n)), 1):
        rows = chain.from_iterable(parallel(_open, (RAW, name), MARKS, _parse, (text,)))
        if next(rows)[:3] != ["Invoice", "StockCode", "Description"]:
            raise ValueError("欄位順序變了")
        for r in rows:
            yield no, r


def repeated(lines):
    """兩張工作表都有的發票，第二張的不重複計算。同號但內容不同就停下來：不能確定哪一份才對。"""
    per = defaultdict(lambda: (Counter(), Counter()))
    for l in lines:
        per[l[1]][l[0] - 1][l[2:]] += 1
    both = {k for k, (a, b) in per.items() if a and b}
    if differ := [k for k in both if per[k][0] != per[k][1]]:
        raise ValueError(f"有 {len(differ)} 張發票在兩張表同號但內容不同，例如 {differ[0]}，要先由人決定用哪一份")
    return both, per


def kind(line, both):
    """每一列只歸到一類。順序有意義：先排除重複和非商品，剩下的才算銷售。"""
    no, inv, code, _, _, _, price, _, _ = line
    if no == 2 and inv in both:
        return "overlap"
    if inv[0] == "A":
        return "baddebt"
    if NOT_PRODUCT.match(code):
        return "other"
    if inv[0] == "C":
        return "cancel"
    return "zero" if price == 0 else "sale"


def main():
    fetch(URL, RAW, zipfile.is_zipfile)

    @lru_cache(maxsize=1024)  # 同一張發票的時間相同，不用每列重算
    def at(when):
        return (datetime(1899, 12, 30) + timedelta(days=float(when), seconds=30)).strftime("%Y-%m-%d %H:%M")

    lines = []
    for no, (inv, code, desc, qty, when, price, cust, country) in sheets():
        lines.append((no, inv, code.strip().upper(), desc.strip(), int(float(qty)), at(when), float(price or 0), cust, COUNTRY[country]))
    both, per = repeated(lines)
    kinds = [kind(l, both) for l in lines]
    names = defaultdict(Counter)
    for l, k in zip(lines, kinds, strict=True):
        if k == "sale" and l[3]:
            names[l[2]][l[3]] += 1
    name = {c: n.most_common(1)[0][0] for c, n in names.items()}

    # 退貨找原訂單：同客戶、同商品、更早買過、數量夠扣
    left, match, loose = defaultdict(int), Counter(), []
    order = sorted((i for i in range(len(lines)) if kinds[i] in ("sale", "cancel")), key=lambda i: (lines[i][5], kinds[i] == "cancel"))
    for i in order:
        no, inv, code, _, qty, when, price, cust, country = lines[i]
        if kinds[i] == "sale":
            left[(cust, code)] += qty
            continue
        if not cust:
            s = "no_customer"
        elif left[(cust, code)] >= -qty:
            left[(cust, code)] += qty
            s = "found"
        else:
            s = "not_found"
        match[s] += 1
        if s != "found":
            loose.append([inv, when[:10], country, code, name.get(code, ""), -qty, round(-qty * price, 2), s])

    tmp = DB.with_name(DB.name + ".tmp")  # 全部做完才換上，中斷時舊的還在
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.execute("pragma journal_mode=off")
    db.execute("pragma synchronous=off")
    db.execute("create table line(sheet int, invoice text, code text, description text, qty int, at text, price real, customer text, country text, kind text)")
    db.executemany("insert into line values(?,?,?,?,?,?,?,?,?,?)", [(*l, k) for l, k in zip(lines, kinds, strict=True)])
    db.commit()
    db.close()

    money = lambda l: l[4] * l[6]
    bridge, cells, orders = defaultdict(lambda: [0.0] * 5), defaultdict(lambda: [0.0, 0.0, 0]), defaultdict(set)
    slot = {"overlap": 0, "baddebt": 1, "other": 2, "sale": 3, "cancel": 4}
    for l, k in zip(lines, kinds, strict=True):
        m = l[5][:7]
        if k in slot:
            bridge[(m, l[8])][slot[k]] += money(l)
        if k in ("sale", "cancel"):
            c = cells[(m, l[8], l[2])]
            c[k == "cancel"] += money(l)
            c[2] += l[4]
        if k == "sale":
            orders[(m, l[8])].add(l[1])
    raw = sum(map(money, lines))
    if abs(raw - sum(map(sum, bridge.values()))) >= 0.01:
        raise ValueError("各項加起來不等於直接加總")
    codes = sorted({k[2] for k in cells})
    pos = {c: i for i, c in enumerate(codes)}
    months, places = sorted({k[0] for k in cells} | {k[0] for k in bridge}), sorted({l[8] for l in lines})
    loose.sort(key=lambda r: -r[6])
    kc = Counter(kinds)
    out = {
        "first": min(l[5] for l in lines)[:10],
        "last": max(l[5] for l in lines)[:10],
        "months": months,
        "places": places,
        "products": [[c, name.get(c, "（沒有品名）")] for c in codes],
        "bridge": [[months.index(m), places.index(p), *(round(x, 2) for x in v), len(orders[(m, p)])] for (m, p), v in bridge.items()],
        "cells": [[months.index(m), places.index(p), pos[c], round(v[0], 2), round(v[1], 2), v[2]] for (m, p, c), v in cells.items()],
        "stats": {
            "lines": len(lines),
            "raw": round(raw, 2),
            "kinds": kc,
            "same_invoices": len(both),
            "many_names": sum(len({x for x in n}) > 1 for n in names.values()),
            "no_customer": sum(not l[7] for l in lines),
            "written_off": -sum(l[4] for l, k in zip(lines, kinds, strict=True) if k == "zero" and l[4] < 0),
            "repeat_lines": sum(v - 1 for (a, b) in per.values() for v in (a or b).values() if v > 1),
            "match": match,
        },
        "loose": loose[:300],
        "loose_total": len(loose),
    }
    save_js(OUT, "SHOP", out)
    swap(tmp, DB)
    s = {k: round(sum(v[i] for v in bridge.values()), 2) for k, i in slot.items()}
    print(
        json.dumps(
            out["stats"] | s | {"cells": len(cells), "loose": len(loose), "bytes": OUT.stat().st_size, "odd_codes": sorted(c for c in codes if not c[:5].isdigit())},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
