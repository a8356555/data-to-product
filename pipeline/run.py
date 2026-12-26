"""原始檔 -> 清洗 -> 檢查 -> SQLite 與網頁資料。
python3 pipeline/run.py [--fetch]"""

import json
import re
import shutil
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import checks
import clean
import labels
from fast import fetch, save_js, swap

ROOT = Path(__file__).resolve().parent.parent
URL = "https://data.fda.gov.tw/data/opendata/export/52/json"
RAW, DB, SITE = ROOT / "data/raw/latest.json", ROOT / "data/border.db", ROOT / "site"
ORIGINS = ROOT / "pipeline/known_origins.json"


def load(path=RAW):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def read_json(path):
    return json.loads(path.read_text()) if path.exists() else {}


def reconcile(reports, rows):
    """年報附表的公告清單 vs 開放資料，逐筆比對（產地＋品名）。"""
    key = lambda o, p: (o, re.sub(r"\s", "", p))
    out = {}
    for year, rep in reports.items():
        if rep["notices"]:
            a = Counter(key(o, p) for o, p in rep["notices"][1])
            b = Counter(key(r["origin"], r["product"]) for r in rows if (r["published"] or "")[:4] == year)
            out[year] = {
                "pdf": rep["notices"][0],
                "data": sum(b.values()),
                "same": sum((a & b).values()),
                "only_pdf": [" ".join(x) for x in (a - b).elements()],
                "only_data": [" ".join(x) for x in (b - a).elements()],
            }
    return out


def main():
    again = "--fetch" in sys.argv
    fetch(URL, RAW, load, again)
    if again:
        shutil.copy(RAW, RAW.with_name(f"{datetime.now():%Y-%m-%d}.json"))
    raw = load()
    rows = [clean.clean_row(i, r) for i, r in enumerate(raw)]
    bad = checks.run(rows, set(json.loads(ORIGINS.read_text())))

    tmp = DB.with_name(DB.name + ".tmp")  # 做完才換上，中斷時舊的還在
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
      create table notice(id integer primary key, published text, accepted text, origin text, product text,
        hs text, importer text, tax_id text, detail text, photo text);
      create table notice_reason(notice_id int, reason text);
      create table measurement(notice_id int, substance text, op text, value real, unit text, ppm real);
      create table issue(notice_id int, rule text);""")
    for r in rows:
        db.execute(
            "insert into notice values(?,?,?,?,?,?,?,?,?,?)", [r[k] for k in ("id", "published", "accepted", "origin", "product", "hs", "importer", "tax_id", "detail", "photo")]
        )
        db.executemany("insert into notice_reason values(?,?)", [(r["id"], x) for x in r["reasons"]])
        db.executemany("insert into measurement values(?,?,?,?,?,?)", [(r["id"], *(m[k] for k in ("substance", "op", "value", "unit", "ppm"))) for m in r["measures"]])
    db.executemany("insert into issue values(?,?)", [(i, k) for k, s in bad.items() for i in sorted(s)])
    db.commit()
    db.close()
    swap(tmp, DB)

    # 照片與年報是另外兩支程式先跑好的；沒跑過就略過
    photos, reports = read_json(ROOT / "data/raw/ocr.json"), read_json(ROOT / "data/reports.json")
    by_url = {r["photo"]: r for r in rows}
    read = {u: p for u, p in photos.items() if u in by_url and "error" not in p}
    label = {by_url[u]["id"]: l for u, p in read.items() if (l := labels.read_label(p, by_url[u]))}

    # 網頁不放進口商名稱與地址：展示不需要點名公司
    flags = {}
    for k, s in bad.items():
        for i in s:
            flags.setdefault(i, []).append(k)
    names = {}
    for x in raw:
        names.setdefault(clean.clean_importer(x["進口商名稱"])[0], set()).add(clean.squash(x["進口商名稱"]))
    out = {
        "fetched": datetime.fromtimestamp(RAW.stat().st_mtime).strftime("%Y-%m-%d"),
        "labels": checks.LABEL,
        "issues": {k: len(s) for k, s in bad.items()},
        "stats": {
            "raw": len(raw),
            "clean": len(rows),
            "flagged": len(flags),
            "tax_in_name": sum(1 for r in rows if r["tax_id"]),
            "name_variants": sum(len(v) > 1 for v in names.values()),
            "reason_spellings": len({x["原因"] for x in raw}),
            "reasons": len(clean.REASONS),
            "measures": sum(len(r["measures"]) for r in rows),
        },
        "rows": [
            {
                "i": r["id"],
                "d": r["published"],
                "a": r["accepted"],
                "o": r["origin"],
                "p": r["product"],
                "r": r["reasons"],
                "t": r["detail"],
                "u": r["photo"],
                "f": flags.get(r["id"], []),
                "l": label.get(r["id"]),
                "m": [[m["substance"], m["op"], m["value"], m["unit"], m["ppm"]] for m in r["measures"]],
            }
            for r in rows
            if r["published"]
        ],
        "undated": [r["product"] for r in rows if not r["published"]],  # 沒有日期就排不進月份，網頁另外列出
    }
    out["photos"] = {"tried": len(photos), "read": len(read), "labels": len(label), "agree": sum(l["year_ok"] and l["name_ok"] for l in label.values())}
    out["reports"] = {y: {k: v for k, v in r.items() if k != "notices"} for y, r in reports.items()}
    out["reconcile"] = reconcile(reports, rows)
    trial = ROOT / "data/planted_errors.json"
    out["trial"] = json.loads(trial.read_text()) if trial.exists() else None
    SITE.mkdir(exist_ok=True)
    save_js(SITE / "border-data.js", "DATA", out)
    print(json.dumps(out["stats"] | out["issues"] | {"photos": out["photos"], "reconcile": out["reconcile"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
