"""故意在副本埋 60 個錯，量檢查規則抓到幾個。原始資料不動。"""

import copy
import json
import random
import re

import checks
import clean
import run
from fast import save

KINDS = {"blank": "品名被清空", "date": "受理日晚於發布日", "dup": "整列重複", "origin": "產地打錯字", "unit": "濃度單位寫錯（放大 1000 倍）", "nounit": "濃度單位漏寫"}


def trial():
    random.seed(31415)  # 規則調整完才換的新樣本，避免對著考題改答案
    raw = run.load()
    known = set(json.loads(run.ORIGINS.read_text()))
    base = checks.run([clean.clean_row(i, r) for i, r in enumerate(raw)], known)
    base_ids = set().union(*base.values())
    simple = [i for i, r in enumerate(raw) if i not in base_ids and re.search(r"\d ?ppm", r["不合格原因暨檢出量詳細說明"])]
    pick = random.sample(simple, 60)
    new, planted = copy.deepcopy(raw), []
    for n, i in enumerate(pick):
        kind = list(KINDS)[n % 6]
        r, target = new[i], i
        if kind == "blank":
            r["主旨"] = " "
        if kind == "date":
            r["報驗受理日期"] = "2027/01/01"
        if kind == "dup":
            new.append(dict(r))
            target = len(new) - 1
        if kind == "origin":
            r["產地"] = r["產地"][:-1] + "x"
        if kind == "unit":
            r["不合格原因暨檢出量詳細說明"] = re.sub(r" ?ppm", " g/kg", r["不合格原因暨檢出量詳細說明"], count=1)
        if kind == "nounit":
            r["不合格原因暨檢出量詳細說明"] = re.sub(r" ?ppm", "", r["不合格原因暨檢出量詳細說明"], count=1)
        planted.append((kind, target))
    bad = checks.run([clean.clean_row(i, r) for i, r in enumerate(new)], known)
    hit = set().union(*bad.values())
    targets = {t for _, t in planted}
    res = {
        "planted": len(planted),
        "caught": sum(t in hit for _, t in planted),
        "false_alarms": len(hit - targets - base_ids),
        "already_flagged": len(base_ids),
        "by_kind": [{"kind": KINDS[k], "planted": sum(a == k for a, _ in planted), "caught": sum(a == k and t in hit for a, t in planted)} for k in KINDS],
    }
    return res


def main():
    res = trial()
    save(run.ROOT / "data/planted_errors.json", json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
