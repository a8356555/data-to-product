"""檔案打得開，不代表資料是新的、是完整的。例子是自編的。python3 pipeline/complete.py

只列出來，不判斷對錯：週末沒有訂單是正常的，幾天沒更新算太久也要先跟客戶講好。
"""

from datetime import date, datetime, timedelta

from merge import text


def check(rows, field, today, stated=None):
    """檔案有沒有更新、有沒有缺。field 是日期欄，stated 是來源說的總筆數，不知道就不給。"""
    days, ask = set(), []
    for r in rows:
        try:
            day = datetime.fromisoformat(text(r[field])).date()  # 有沒有帶時間都收，Excel 讀出來的會帶
        except ValueError:
            day = None
        if day and day <= today:
            days.add(day)
        else:
            ask.append(r)
    first, last = min(days, default=None), max(days, default=None)
    span = (last - first).days if first else 0
    return {
        "最新一筆": last,
        "幾天沒更新": (today - last).days if last else None,
        "中間缺的日期": [d for n in range(span) if first and (d := first + timedelta(n)) not in days],
        "還少幾筆": None if stated is None else stated - len(rows),
        "可能沒抓完": stated is None and len(rows) > 0 and len(rows) % 1000 == 0,
        "日期要問人": ask,  # 讀不懂，或在今天之後
    }


# 以下是 3 個自編的例子。每個都算兩次：直接加總，和先用上面的函式看過。


def daily(first, days):
    return [{"日期": (first + timedelta(n)).isoformat(), "金額": 1000} for n in range(days)]


def not_updated():
    """3 月 1 日收到的檔案，最新一筆停在 1 月 20 日。回傳 (直接加總, 最新一筆, 幾天沒更新)。"""
    rows = daily(date(2026, 1, 1), 20)
    found = check(rows, "日期", date(2026, 3, 1))
    return sum(r["金額"] for r in rows), found["最新一筆"], found["幾天沒更新"]


def missing_day():
    """每天都有銷售的店，10 天裡少了一天。回傳 (直接加總, 缺的日期)。"""
    rows = [r for r in daily(date(2026, 3, 1), 10) if r["日期"] != "2026-03-05"]
    return sum(r["金額"] for r in rows), check(rows, "日期", date(2026, 3, 11))["中間缺的日期"]


def cut_off():
    """來源說有 1,240 筆，但一次最多只給 1,000 筆。回傳 (拿到幾筆, 還少幾筆)。"""
    rows = [{"日期": "2026-03-01", "金額": 1}] * 1240
    got = rows[:1000]
    return len(got), check(got, "日期", date(2026, 3, 1), stated=len(rows))["還少幾筆"]


def show(day):
    return f"{day.month} 月 {day.day} 日"


def table():
    """README 那張表的前 3 列：(狀況, 直接做, 核對過)。"""
    a, b, c = not_updated(), missing_day(), cut_off()
    return [
        ("收到的檔案其實很久沒更新", f"總額 {a[0]:,} 元，沒有任何提醒", f"列出最新一筆是 {show(a[1])}，已經 {a[2]} 天"),
        ("每天都有銷售的店，檔案中間少一天", f"總額 {b[0]:,} 元，沒有任何提醒", f"列出缺 {'、'.join(map(show, b[1]))}"),
        ("來源說有 1,240 筆，但一次最多只給 1,000 筆", f"只算到 {c[0]:,} 筆", f"列出還少 {c[1]} 筆"),
    ]


if __name__ == "__main__":
    for row in table():
        print("｜".join(row))
