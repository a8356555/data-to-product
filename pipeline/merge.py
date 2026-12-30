"""合併或整理表格時常見的 5 種算錯，和事先擋下來的做法。例子是自編的。python3 pipeline/merge.py

編號重複就停下來。對不到的、只差開頭的 0 才對上的、讀不懂的，都列出是哪幾筆。
"""

import re
from collections import Counter, defaultdict

OTHER = "未分類"
NUMBER = re.compile(r"-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?")


def text(v):
    return "" if v is None else str(v).strip()


def pair(left, right):
    """兩邊的編號怎麼對。先對完全相同的；剩下的只差開頭的 0，而且只有一種對法，才當成同一個。回傳 {左: 右}。"""
    left, right = {text(x) for x in left} - {""}, {text(x) for x in right} - {""}
    a, b = defaultdict(list), defaultdict(list)
    for found, ids in ((a, left - right), (b, right - left)):
        for x in ids:
            found[x.lstrip("0")].append(x)
    zeros = {a[k][0]: b[k][0] for k in a.keys() & b.keys() if len(a[k]) == len(b[k]) == 1}
    return {x: x for x in left & right} | zeros


def join(rows, other, key):
    """把 other 的欄位接到 rows 後面，列數一定不變。

    回傳 (合併後, rows 裡對不到的編號, other 裡沒用到的編號, 只差開頭的 0 才對上的 [(rows 的, other 的)])。
    """
    count = Counter(text(o[key]) for o in other)
    if repeated := [k for k, n in count.items() if k and n > 1]:
        raise ValueError(f"「{key}」重複：{'、'.join(repeated)}。直接合併會把同一列算好幾次。是同一個對象就先用 add_up 加總成一列；不同對象剛好同號，就先在編號前加上來源")
    if same := {f for r in rows for f in r} & {f for o in other for f in o} - {key}:
        raise ValueError(f"兩張表都有「{'、'.join(sorted(same))}」，合併後會蓋掉其中一個，先改欄位名稱")
    by, pairs = {text(o[key]): o for o in other}, pair((r[key] for r in rows), count)
    out = [(by[pairs[k]] if (k := text(r[key])) in pairs else {}) | r for r in rows]
    no_match = [k for r in rows if (k := text(r[key])) not in pairs]
    used = set(pairs.values())
    unused = [k for o in other if (k := text(o[key])) not in used]
    return out, no_match, unused, sorted((a, b) for a, b in pairs.items() if a != b)


def add_up(rows, key, field):
    """同一個編號的好幾列，加總成一列。"""
    total = defaultdict(int)
    for r in rows:
        total[text(r[key])] += r[field]
    return [{key: k, field: v} for k, v in total.items()]


def dedupe(rows, key):
    """同一個編號只留一列，空白的欄位拿其他列的來補。同一欄寫得不一樣時留第一個，並列出來。沒有編號的不合併。"""
    kept, differ = {}, []
    for n, r in enumerate(rows):
        one = kept.setdefault(text(r[key]) or n, {})
        for f, v in r.items():
            if not text(one.get(f)):
                one[f] = v
            elif text(v) and text(v) != text(one[f]):
                differ.append((text(r[key]), f, one[f], v))
    return list(kept.values()), differ


def total_by(rows, field, amount, groups):
    """依分類加總。groups 沒列到的放進「未分類」，所以各類加起來一定等於總額。回傳 (各類金額, 沒列到的分類)。"""
    out = dict.fromkeys([*groups.values(), OTHER], 0)
    for r in rows:
        out[groups.get(text(r[field]), OTHER)] += r[amount]
    return out, sorted({text(r[field]) for r in rows} - groups.keys())


def numbers(rows, field):
    """文字欄讀成數字。整格就是一個數字才收，其他的原樣列出來。回傳 (讀得懂的列, 要問人的列)。"""
    good, ask = [], []
    for r in rows:
        s = text(r[field])
        if NUMBER.fullmatch(s):
            good.append(r | {field: float(s.replace(",", ""))})
        else:
            ask.append(r)
    return good, ask


# 以下是 5 個自編的例子。每個都算兩次：直接做，和用上面的函式做。


def shipped_twice():
    """一張訂單分兩次出貨。回傳訂單總額 (直接合併, 核對過)。"""
    orders = [{"訂單": k, "金額": 1000} for k in ("A1", "A2", "A3")]
    shipped = [{"訂單": k, "出貨": n} for k, n in (("A1", 5), ("A2", 3), ("A2", 2), ("A3", 5))]
    direct = sum(o["金額"] for o in orders for s in shipped if o["訂單"] == s["訂單"])
    rows, *_ = join(orders, add_up(shipped, "訂單", "出貨"), "訂單")
    return direct, sum(r["金額"] for r in rows)


def lost_zeros():
    """Excel 把編號開頭的 0 吃掉。回傳沒付款的張數 (直接比對, 核對過, 要確認的張數)。"""
    orders = [{"訂單": k} for k in ("00123", "00456", "00789", "00800")]
    paid = [{"訂單": k, "付款日": "2026-03-05"} for k in (123, 456, 789)]
    direct = [o for o in orders if o["訂單"] not in {p["訂單"] for p in paid}]
    _, unpaid, _, zeros = join(orders, paid, "訂單")
    return len(direct), len(unpaid), len(zeros)


def poorer_row():
    """同一位客戶有兩列，第一列沒有電話。回傳有電話的客戶數 (只留第一列, 核對過)。"""
    rows = [{"客戶": k, "電話": p} for k, p in (("C1", ""), ("C1", "555-0101"), ("C2", ""), ("C2", "555-0102"), ("C3", "555-0103"))]
    first = {r["客戶"]: r for r in reversed(rows)}
    kept, _ = dedupe(rows, "客戶")
    return sum(r["電話"] != "" for r in first.values()), sum(r["電話"] != "" for r in kept)


def new_category():
    """出現對照表沒有的分類。回傳報表總額 (直接分類, 核對過, 其中未分類)。"""
    groups = {"上衣": "服飾", "褲子": "服飾", "馬克杯": "用品"}
    sales = [{"品項": k, "金額": n} for k, n in (("上衣", 2000), ("褲子", 1500), ("馬克杯", 700), ("帽子", 800))]
    direct = sum(s["金額"] for s in sales if s["品項"] in groups)
    totals, _ = total_by(sales, "品項", "金額", groups)
    return direct, sum(totals.values()), totals[OTHER]


def two_numbers():
    """數量欄寫「100/20」，意思是訂 100、到 20。回傳件數 (只讀開頭的數字, 核對過, 要問人的列數)。"""
    rows = [{"數量": s} for s in ("50", "30", "100/20")]
    direct = sum(int(re.split(r"\D", r["數量"])[0]) for r in rows)
    good, ask = numbers(rows, "數量")
    return direct, sum(r["數量"] for r in good), len(ask)


def table():
    """README 那張表的內容：(狀況, 直接做, 核對過)。"""
    a, b, c, d, e = shipped_twice(), lost_zeros(), poorer_row(), new_category(), two_numbers()
    return [
        ("3 張訂單各 1,000 元，其中一張分兩次出貨，合併後多算一次", f"{a[0]:,} 元", f"{a[1]:,} 元"),
        ("Excel 把編號開頭的 0 吃掉，00123 變成 123", f"{b[0]} 張都顯示沒付款", f"只有 {b[1]} 張沒付款，補 0 才對上的 {b[2]} 張列出來確認"),
        ("同一位客戶有兩列，刪掉重複時剛好留下沒有電話的那列", f"3 位客戶剩 {c[0]} 支電話", f"{c[1]} 支都在"),
        ("出現新的商品分類，它的金額沒算進總額", f"總額 {d[0]:,} 元", f"總額 {d[1]:,} 元，其中 {d[2]:,} 元列在「{OTHER}」"),
        ("數量欄寫「100/20」（訂 100、到 20）", f"只讀到 100，算成 {e[0]} 件", f"先算 {e[1]:.0f} 件，另外 {e[2]} 筆列出來問人"),
    ]


if __name__ == "__main__":
    for row in table():
        print("｜".join(row))
