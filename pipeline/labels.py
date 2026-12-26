"""照片辨識文字 -> 檢驗標籤的案號與品名，再跟公告表格互相核對。只用標準函式庫。"""

import re

CASE = re.compile(r"IF[A-Z](\d{2})[0-9A-Z]{2}\d{7}")


def norm(s):
    return re.sub(r"[\s()（）「」\-－‧·]", "", s).lower()


def read_label(photo, row):
    """回傳 None（沒有標籤）或 {case, year_ok, name_ok}。對不上只標記，不改資料。"""
    m = next((m for l in photo.get("lines", []) if (m := CASE.search(re.sub(r"\s", "", l["text"])))), None)
    if not m:
        return None
    text = norm("".join(l["text"] for l in photo["lines"]))
    year = int(m.group(1)) + 2011  # 案號第 4、5 碼是民國年後兩碼：13 -> 民國 113 年 -> 2024
    accepted = int(row["accepted"][:4]) if row["accepted"] else None
    # 年底受理、隔年取樣是正常的，所以差一年內都算一致
    return {"case": m.group(), "year_ok": accepted is not None and 0 <= year - accepted <= 1, "name_ok": norm(row["product"]) in text}
