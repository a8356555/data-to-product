"""應付帳款：訂單、收貨、發票三方核對。來源 BPI Challenge 2019（真實、已匿名）。只用標準函式庫。
python3 pipeline/payables.py"""

import json
import sqlite3
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from itertools import chain
from pathlib import Path

from fast import fetch, load_js, parallel, save_js, swap

ROOT = Path(__file__).resolve().parent.parent
RAW, DB, OUT = ROOT / "data/raw/ap/bpic19.zip", ROOT / "data/payables.db", ROOT / "site/payables-data.js"
URL = "https://data.4tu.nl/file/46a7e15b-10c7-4ab2-988d-ee67d8ea515a/ae11f6ca-2824-407d-98ea-ec8bc456e714"
FROM, END = "2018-01-01", "2019-01-18"  # 紀錄的主要期間；期間外的日期視為可疑
WAIT_DAYS = 60
RULES = {
    "paid_no_gr": "已付款，但查無收貨紀錄",
    "paid_early": "付款早於第一次收貨",
    "inv_no_gr": "發票到了，還沒收到貨（未付款）",
    "gr_no_inv": f"收貨超過 {WAIT_DAYS} 天，還沒有發票",
    "date": "日期明顯不合理",
}
# 分組只寫在這裡；網頁、AI 助理、句子理解都從資料檔讀，不各寫一份
GROUPS = {"hold": ["先別付：發票到了，但還沒收到貨", ["inv_no_gr"]], "paid": ["已經付款，需要回頭追", ["paid_no_gr", "paid_early"]]}
COLS = ["id", "vendor", "area", "made", "po", "gr_n", "gr", "gr_date", "inv_n", "inv", "inv_date", "paid", "rules"]  # 待查清單每一列的欄位順序
AREA = {
    "Packaging": "包裝材料",
    "Sales": "轉售商品",
    "Trading & End Products": "貿易與成品",
    "Additives": "添加劑",
    "CAPEX & SOCS": "設備與資本支出",
    "Logistics": "物流",
    "Latex & Monomers": "乳膠與單體",
    "": "未分類",
    "Others": "其他",
    "Solvents": "溶劑",
    "Pigments & Colorants": "顏料與色料",
    "Specialty Resins": "特用樹脂",
    "Titanium Dioxides": "鈦白粉",
    "Marketing": "行銷",
    "Enterprise Services": "企業服務",
    "Real Estate": "不動產",
    "Commodity Resins": "泛用樹脂",
    "Workforce Services": "人力服務",
    "Spend Area Unidentified": "未分類",
    "Energy": "能源",
    "Chemicals & Intermediates": "化學品",
}


MARKS = (b"\n    },\r\n", b'"ocel:events": {', b'"ocel:objects"')


def _open(path):
    return zipfile.ZipFile(path).open("BPIC19.jsonocel")


def _parse(block):
    """一塊完整的事件 -> [(品項, 分類, 供應商, 類別, 金額, 動作, 日期)]。最後一塊會多一個右括號，去掉。"""
    b = block.strip().rstrip(b",")
    if b.count(b"}") > b.count(b"{"):
        b = b[: b.rindex(b"}")]
    out = []
    for e in json.loads(b"{" + b + b"}").values():
        v = e["ocel:vmap"]
        area = v.get("cSpendAreaText")
        out.append(
            (
                v["cID"],
                v["cItemCat"],
                v["cVendorName"],
                area if isinstance(area, str) and area != "NaN" else "",
                float(v["eCumNetWorth"]),
                e["ocel:activity"],
                e["ocel:timestamp"][:10],
            )
        )
    if len(out) != block.count(b'"ocel:timestamp"'):
        raise ValueError("有重複的事件代號，直接讀會少算")
    return out


def same(a, b):
    return a is not None and b is not None and abs(a - b) <= 1  # 差 1 以內可能是匿名換算的捨入


def trusted(po, gr, inv):
    """收貨與發票的金額，有另一份單據印證才採用，否則當作看不出來。
    這份資料的收貨金額不是每次實收的金額：分批收貨的 9,501 個品項裡，有 6,943 個每次都記成整張訂單的金額。
    所以金額不同不能拿來說帳有問題。"""
    return (gr if same(gr, po) or same(gr, inv) else None), (inv if same(inv, po) or same(inv, gr) else None)


def judge(it):
    """回傳 (觸發的規則, 收貨與發票是否各只有一筆)。只標記，不改資料。"""
    n, hit = it["n"], []
    gr, inv, pay = it["gr"], it["inv"], it["pay"]
    if any(not FROM <= t <= END for t in it["own"]):
        hit.append("date")
    comparable = len(gr) == 1 and len(inv) == 1 and not n["Cancel Goods Receipt"] and not n["Cancel Invoice Receipt"]
    if pay and not gr:
        hit.append("paid_no_gr")
    elif pay and min(pay) < min(t for t, _ in gr):
        hit.append("paid_early")
    elif inv and not gr and not n["Cancel Invoice Receipt"]:
        hit.append("inv_no_gr")
    if gr and not inv and not pay and not n["Cancel Goods Receipt"] and not n["Delete Purchase Order Item"]:
        if (datetime.fromisoformat(END) - datetime.fromisoformat(max(t for t, _ in gr))).days > WAIT_DAYS:
            hit.append("gr_no_inv")
    return hit, comparable


def main():
    fetch(URL, RAW, zipfile.is_zipfile)
    items = {}
    events = chain.from_iterable(parallel(_open, (RAW,), MARKS, _parse))
    total, oldest = 0, END
    for key, cat, vendor, area, v, act, ts in events:
        total += 1
        it = items.get(key)
        if not it:
            it = items[key] = {"cat": cat, "vendor": vendor, "area": AREA[area], "po": None, "made": None, "gr": [], "inv": [], "pay": [], "n": Counter(), "own": []}
        it["n"][act] += 1
        if not act.startswith("Vendor creates"):  # 供應商自填的日期另有錯，不拿來判斷公司內部紀錄
            it["own"].append(ts)
        else:
            it["n"]["vendor_bad_date"] += not FROM <= ts <= END
            oldest = min(oldest, ts)
        if act == "Create Purchase Order Item":
            it["po"], it["made"] = v, ts
        elif act == "Record Goods Receipt":
            it["gr"].append((ts, v))
        elif act == "Record Invoice Receipt":
            it["inv"].append((ts, v))
        elif act == "Clear Invoice":
            it["pay"].append(ts)

    tmp = DB.with_name(DB.name + ".tmp")  # 全部做完才換上，中斷時舊的還在
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.execute("pragma journal_mode=off")
    db.execute("pragma synchronous=off")
    db.executescript("""create table item(id text primary key, cat text, vendor text, area text, po real, made text, gr_n int, gr real, gr_date text,
      inv_n int, inv real, inv_date text, paid_date text, comparable int); create table issue(item_id text, rule text);""")
    recs, issues = [], []
    base, rows, st, last = defaultdict(int), [], Counter(), max(t for i in items.values() for t in i["own"])
    for k, it in items.items():
        st["cat " + it["cat"]] += 1
        st["vendor_bad_date"] += it["n"]["vendor_bad_date"] > 0
        three = it["cat"].startswith("3-way")
        hit, comp = judge(it) if three else ([], False)
        g, i = sorted(it["gr"]), sorted(it["inv"])
        rec = (
            k,
            it["cat"],
            it["vendor"],
            it["area"],
            it["po"],
            it["made"],
            len(g),
            g[0][1] if len(g) == 1 else None,
            g[0][0] if g else None,
            len(i),
            i[0][1] if len(i) == 1 else None,
            i[0][0] if i else None,
            min(it["pay"]) if it["pay"] else None,
            int(comp),
        )
        recs.append(rec)
        issues += [(k, r) for r in hit]
        if three:
            st["three"] += 1
            st["comparable"] += comp
            st["match"] += comp and same(g[0][1], i[0][1])
            st["multi"] += bool(g and i) and not comp
            st["incomplete"] += not (g and i)
            base[(it["area"], it["vendor"], (it["made"] or "")[:7])] += 1
        if hit:
            gr, inv = trusted(it["po"], rec[7], rec[10])
            rows.append([k, it["vendor"], it["area"], it["made"], it["po"], len(g), gr, rec[8], len(i), inv, rec[11], rec[12], hit])
    db.executemany("insert into item values(" + ",".join("?" * 14) + ")", recs)
    db.executemany("insert into issue values(?,?)", issues)
    db.commit()
    db.close()
    if sum(base.values()) != st["three"] or len(items) != sum(v for k, v in st.items() if k.startswith("cat ")):
        raise ValueError("品項數加起來對不上，有品項被漏掉")
    rows.sort(key=lambda r: -(r[4] or 0))
    count = Counter(h for r in rows for h in r[12])
    out = {
        "events": total,
        "items": len(items),
        "last": last,
        "rules": RULES,
        "groups": GROUPS,
        "cols": COLS,
        "count": {k: count[k] for k in RULES},
        "stats": st,
        "oldest": oldest,
        "rows": rows,
        "base": [[*k, v] for k, v in base.items()],
    }
    out["ocr"] = load_js(OUT).get("ocr") if OUT.exists() else None  # 模擬發票的結果由 fake_invoices.py 另外寫入
    save_js(OUT, "AP", out)
    swap(tmp, DB)
    print(json.dumps({"events": total, "items": len(items), "last": last, "flagged": len(rows), **st, **count}, ensure_ascii=False))


if __name__ == "__main__":
    main()
