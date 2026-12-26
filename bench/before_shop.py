"""改善前的讀法，只留下來量速度。分類規則直接用 pipeline/shop.py 的，不另外抄一份。由 bench/one.py 呼叫。"""

import io
import json
import re
import sqlite3
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from xml.etree.ElementTree import iterparse

from shop import COUNTRY, DB, OUT, RAW, N, kind, repeated


def sheets():
    """不靠套件讀 xlsx：它就是一包 XML。逐列產生 (工作表, 8 個欄位)。"""
    outer = zipfile.ZipFile(RAW)
    z = zipfile.ZipFile(io.BytesIO(outer.read(next(n for n in outer.namelist() if n.endswith(".xlsx")))))
    text = []
    for _, e in iterparse(z.open("xl/sharedStrings.xml")):
        if e.tag == N + "si":
            text.append("".join(t.text or "" for t in e.iter(N + "t")))
            e.clear()
    for no, name in enumerate(sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+.xml", n)), 1):
        head = True
        for _, e in iterparse(z.open(name)):
            if e.tag != N + "row":
                continue
            r = [""] * 8
            for c in e:
                v = c.find(N + "v")
                if v is not None:
                    r[ord(c.get("r")[0]) - 65] = text[int(v.text)] if c.get("t") == "s" else v.text
            e.clear()
            if head:
                assert r[:3] == ["Invoice", "StockCode", "Description"], "欄位順序變了"
                head = False
                continue
            yield no, r


def main():
    lines = []
    for no, (inv, code, desc, qty, when, price, cust, country) in sheets():
        t = datetime(1899, 12, 30) + timedelta(days=float(when))
        lines.append(
            (no, inv, code.strip().upper(), desc.strip(), int(float(qty)), (t + timedelta(seconds=30)).strftime("%Y-%m-%d %H:%M"), float(price or 0), cust, COUNTRY[country])
        )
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

    DB.unlink(missing_ok=True)
    db = sqlite3.connect(DB)
    db.execute("create table line(sheet int, invoice text, code text, description text, qty int, at text, price real, customer text, country text, kind text)")
    db.executemany("insert into line values(?,?,?,?,?,?,?,?,?,?)", [(*l, k) for l, k in zip(lines, kinds, strict=True)])
    db.commit()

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
    assert abs(raw - sum(map(sum, bridge.values()))) < 0.01, "各項加起來不等於直接加總"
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
    OUT.write_text("window.SHOP=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    s = {k: round(sum(v[i] for v in bridge.values()), 2) for k, i in slot.items()}
    print(
        json.dumps(
            out["stats"] | s | {"cells": len(cells), "loose": len(loose), "bytes": OUT.stat().st_size, "odd_codes": sorted(c for c in codes if not c[:5].isdigit())},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
