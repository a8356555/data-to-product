"""改善前的讀法，只留下來量速度。核對規則直接用 pipeline/payables.py 的，不另外抄一份。由 bench/one.py 呼叫。"""

import io
import json
import sqlite3
import zipfile
from collections import Counter, defaultdict

from payables import AREA, COLS, DB, END, FROM, GROUPS, OUT, RAW, RULES, judge, same, trusted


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
            if k == "ocel:timestamp":
                ts = v[:10]
            elif k == "ocel:activity":
                act = v
            elif k == "ocel:vmap":
                d = {}
            elif k == "ocel:omap":
                yield d, act, ts
            else:
                d[k] = v


def main():
    items, total, oldest = {}, 0, END
    for d, act, ts in events():
        total += 1
        it = items.get(d["cID"])
        if not it:
            it = items[d["cID"]] = {
                "cat": d["cItemCat"],
                "vendor": d["cVendorName"],
                "area": AREA[d.get("cSpendAreaText", "").replace("NaN", "")],
                "po": None,
                "made": None,
                "gr": [],
                "inv": [],
                "pay": [],
                "n": Counter(),
                "own": [],
            }
        it["n"][act] += 1
        v = float(d["eCumNetWorth"])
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
        db.execute("insert into item values(" + ",".join("?" * 14) + ")", rec)
        db.executemany("insert into issue values(?,?)", [(k, r) for r in hit])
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
    db.commit()
    assert sum(base.values()) == st["three"] and len(items) == sum(v for k, v in st.items() if k.startswith("cat "))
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
    old = json.loads(OUT.read_text().removeprefix("window.AP=")) if OUT.exists() else {}
    out["ocr"] = old.get("ocr")
    OUT.write_text("window.AP=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(json.dumps({"events": total, "items": len(items), "last": last, "flagged": len(rows), **st, **count}, ensure_ascii=False))


if __name__ == "__main__":
    main()
