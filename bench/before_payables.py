"""應付帳款：訂單、收貨、發票三方核對。來源 BPI Challenge 2019（真實、已匿名）。只用標準函式庫。
python3 pipeline/payables.py"""
import io, json, sqlite3, urllib.request, zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW, DB, OUT = ROOT / "data/raw/ap/bpic19.zip", ROOT / "data/payables.db", ROOT / "site/payables-data.js"
URL = "https://data.4tu.nl/file/46a7e15b-10c7-4ab2-988d-ee67d8ea515a/ae11f6ca-2824-407d-98ea-ec8bc456e714"
FROM, END = "2018-01-01", "2019-01-18"  # 紀錄的主要期間；期間外的日期視為可疑
WAIT_DAYS = 60
RULES = {
    "paid_no_gr": "已付款，但查無收貨紀錄",
    "paid_early": "付款早於第一次收貨",
    "inv_no_gr": "發票到了，還沒收到貨（未付款）",
    "diff_paid": "收貨與發票金額不同，已付款",
    "diff_open": "收貨與發票金額不同，未付款",
    "gr_no_inv": f"收貨超過 {WAIT_DAYS} 天，還沒有發票",
    "date": "日期明顯不合理",
}
AREA = {"Packaging": "包裝材料", "Sales": "轉售商品", "Trading & End Products": "貿易與成品", "Additives": "添加劑", "CAPEX & SOCS": "設備與資本支出",
        "Logistics": "物流", "Latex & Monomers": "乳膠與單體", "": "未分類", "Others": "其他", "Solvents": "溶劑", "Pigments & Colorants": "顏料與色料",
        "Specialty Resins": "特用樹脂", "Titanium Dioxides": "鈦白粉", "Marketing": "行銷", "Enterprise Services": "企業服務", "Real Estate": "不動產",
        "Commodity Resins": "泛用樹脂", "Workforce Services": "人力服務", "Spend Area Unidentified": "未分類", "Energy": "能源", "Chemicals & Intermediates": "化學品"}


def events():
    """1.5 GB 的 JSON 逐行讀，不整份載入記憶體。"""
    d, act, ts = {}, None, None
    with zipfile.ZipFile(RAW) as z, z.open("BPIC19.jsonocel") as f:
        for l in io.TextIOWrapper(f, "utf-8"):
            l = l.strip()
            if l.startswith('"ocel:objects"'):
                return
            if ": " not in l:
                continue
            k, v = l.split(": ", 1)
            k, v = k.strip('"'), v.rstrip(",").strip('"')
            if k == "ocel:timestamp": ts = v[:10]
            elif k == "ocel:activity": act = v
            elif k == "ocel:vmap": d = {}
            elif k == "ocel:omap": yield d, act, ts
            else: d[k] = v


def judge(it):
    """回傳 (觸發的規則, 三方金額能不能自動比)。只標記，不改資料。"""
    n, hit = it["n"], []
    gr, inv, pay = it["gr"], it["inv"], it["pay"]
    if any(not FROM <= t <= END for t in it["own"]):
        hit.append("date")
    comparable = len(gr) == 1 and len(inv) == 1 and not n["Cancel Goods Receipt"] and not n["Cancel Invoice Receipt"]
    if pay and not gr: hit.append("paid_no_gr")
    elif pay and min(pay) < min(t for t, _ in gr): hit.append("paid_early")
    elif inv and not gr and not n["Cancel Invoice Receipt"]: hit.append("inv_no_gr")
    if comparable and abs(gr[0][1] - inv[0][1]) > 1:  # 差 1 以內可能是匿名換算的捨入
        hit.append("diff_paid" if pay else "diff_open")
    if gr and not inv and not pay and not n["Cancel Goods Receipt"] and not n["Delete Purchase Order Item"]:
        if (datetime.fromisoformat(END) - datetime.fromisoformat(max(t for t, _ in gr))).days > WAIT_DAYS:
            hit.append("gr_no_inv")
    return hit, comparable


def main():
    if not RAW.exists():
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_bytes(urllib.request.urlopen(URL, timeout=600).read())
    items, total = {}, 0
    for d, act, ts in events():
        total += 1
        it = items.get(d["cID"])
        if not it:
            it = items[d["cID"]] = {"cat": d["cItemCat"], "vendor": d["cVendorName"], "area": AREA[d.get("cSpendAreaText", "").replace("NaN", "")],
                                    "po": None, "made": None, "gr": [], "inv": [], "pay": [], "n": Counter(), "own": []}
        it["n"][act] += 1
        v = float(d["eCumNetWorth"])
        if not act.startswith("Vendor creates"):  # 供應商自填的日期另有錯，不拿來判斷公司內部紀錄
            it["own"].append(ts)
        else:
            it["n"]["vendor_bad_date"] += not FROM <= ts <= END
        if act == "Create Purchase Order Item": it["po"], it["made"] = v, ts
        elif act == "Record Goods Receipt": it["gr"].append((ts, v))
        elif act == "Record Invoice Receipt": it["inv"].append((ts, v))
        elif act == "Clear Invoice": it["pay"].append(ts)

    DB.unlink(missing_ok=True)
    db = sqlite3.connect(DB)
    db.executescript("""create table item(id text primary key, cat text, vendor text, area text, po real, made text, gr_n int, gr real, gr_date text,
      inv_n int, inv real, inv_date text, paid_date text, comparable int); create table issue(item_id text, rule text);""")
    base, rows, st, last = defaultdict(int), [], Counter(), max(t for i in items.values() for t in i["own"])
    for k, it in items.items():
        st["cat " + it["cat"]] += 1
        st["vendor_bad_date"] += it["n"]["vendor_bad_date"] > 0
        three = it["cat"].startswith("3-way")
        hit, comp = judge(it) if three else ([], False)
        g, i = sorted(it["gr"]), sorted(it["inv"])
        rec = (k, it["cat"], it["vendor"], it["area"], it["po"], it["made"], len(g), g[0][1] if len(g) == 1 else None, g[0][0] if g else None,
               len(i), i[0][1] if len(i) == 1 else None, i[0][0] if i else None, min(it["pay"]) if it["pay"] else None, int(comp))
        db.execute("insert into item values(" + ",".join("?" * 14) + ")", rec)
        db.executemany("insert into issue values(?,?)", [(k, r) for r in hit])
        if three:
            st["three"] += 1
            st["comparable"] += comp
            st["match"] += comp and abs(g[0][1] - i[0][1]) <= 1
            st["multi"] += bool(g and i) and not comp
            st["incomplete"] += not (g and i)
            base[(it["area"], it["vendor"], (it["made"] or "")[:7])] += 1
        if hit:
            rows.append([k, it["vendor"], it["area"], it["made"], it["po"], len(g), rec[7], rec[8], len(i), rec[10], rec[11], rec[12], hit])
    db.commit()
    assert sum(base.values()) == st["three"] and len(items) == sum(v for k, v in st.items() if k.startswith("cat "))
    rows.sort(key=lambda r: -(r[4] or 0))
    count = Counter(h for r in rows for h in r[12])
    out = {"events": total, "items": len(items), "last": last, "rules": RULES, "count": {k: count[k] for k in RULES}, "stats": st, "rows": rows,
           "base": [[*k, v] for k, v in base.items()]}
    old = json.loads(OUT.read_text().removeprefix("window.AP=")) if OUT.exists() else {}
    out["ocr"] = old.get("ocr")
    OUT.write_text("window.AP=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(json.dumps({"events": total, "items": len(items), "last": last, "flagged": len(rows), **st, **count}, ensure_ascii=False))


if __name__ == "__main__":
    main()
