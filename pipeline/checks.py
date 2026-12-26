"""品質檢查：每條規則回傳有問題的列 id。規則只標記，不刪資料。"""

import re
from collections import defaultdict
from statistics import median

from clean import CONDITION, DERIVED, MEASURE

LABEL = {
    "missing": "必填欄位空白",
    "date": "日期無法解讀，或受理日晚於發布日",
    "duplicate": "除照片外內容完全相同",
    "origin": "產地不在已知清單",
    "reason": "原因無法歸類",
    "unparsed": "文字有數字，但無法解讀成檢出值",
    "outlier": "檢出值超過同物質中位數 100 倍（可能單位寫錯）",
}


def run(rows, known_origins):
    bad = {k: set() for k in LABEL}
    seen, by_sub = {}, defaultdict(list)
    for r in rows:
        for m in r["measures"]:
            if m["ppm"]:
                by_sub[m["substance"]].append(m["ppm"])
    for r in rows:
        i = r["id"]
        if not all((r["product"], r["origin"], r["detail"], r["hs"], r["importer"])):
            bad["missing"].add(i)
        if not r["published"] or not r["accepted"] or r["accepted"] > r["published"]:
            bad["date"].add(i)
        key = tuple(v for k, v in r["raw"].items() if k != "附圖")
        if key in seen:
            bad["duplicate"].add(i)
        seen[key] = i
        if r["origin"] not in known_origins:
            bad["origin"].add(i)
        if not r["reasons"]:
            bad["reason"].add(i)
        rest = DERIVED.split(r["detail"].replace("μ", "u").replace("µ", "u"))[0]
        rest = MEASURE.sub("", CONDITION.sub("", rest))
        stray = re.search(r"\d+\.\d+|\d+\s*(?:pp|mg|ug|pg|g/|CFU|MPN)", rest, re.I)
        converted_only = not r["measures"] and MEASURE.search(r["detail"])
        if stray or converted_only or any(not m["substance"] or len(m["substance"]) > 40 for m in r["measures"]):
            bad["unparsed"].add(i)
        for m in r["measures"]:
            vals = by_sub[m["substance"]]
            if m["ppm"] and len(vals) >= 5 and m["ppm"] > 100 * median(vals):
                bad["outlier"].add(i)
    return bad
