"""清洗規則：一列原始公告 -> 一列標準化公告 + 多列檢出值。只用標準函式庫。"""

import re
from datetime import datetime

ORIGIN_ALIAS = {"中國": "中國大陸", "柬埔寨王國": "柬埔寨"}

# 原始「原因」欄同一件事有多種寫法、也會一格塞多個原因，用關鍵字拆成標準分類
REASONS = [
    ("農藥殘留", "農藥"),
    ("重金屬", "重金屬"),
    ("容器溶出", "溶出"),
    ("防腐劑", "防腐劑"),
    ("甜味劑", "甜味劑"),
    ("漂白劑", "漂白劑"),
    ("非法定著色劑", "著色劑"),
    ("動物用藥", "動物用藥"),
    ("真菌毒素", "真菌毒素"),
    ("微生物", "微生物"),
    ("污染物質及毒素", "污染物質"),
    ("抗氧化劑", "抗氧化劑"),
    ("放射能", "放射能"),
    ("其他衛生項目", "其他衛生"),
]

UNIT = r"ppm|ppb|mg/kg|ug/kg|g/kg|mg/L|MPN/g|CFU/g|Bq/kg|%"
TO_PPM = {"ppm": 1, "mg/kg": 1, "ppb": 0.001, "ug/kg": 0.001, "g/kg": 1000}
MEASURE = re.compile(r"([＞>≧≥<＜]?)\s*(\d[\d,]*(?:\.\d+)?)\s*(" + UNIT + r")(?![A-Za-z])", re.I)
CONDITION = re.compile(r"\d+(?:\.\d+)?\s*%\s*(?=醋酸|乙醇|酒精|乙酸)|[（(][^（）()]*(?:℃|°C|分鐘|小時)[^（）()]*[）)]")
# 這些字之後是業者或官方推算出來的數字，不是檢驗值，不收
DERIVED = re.compile(r"(?:，|。|,|；)?\s*(?:惟)?(?:依|依據|根據|經)(?:業者|原廠|換算|計算|推算|回推)|換算|回推|推算")
PREFIX = re.compile(r"^(?:[\s、，,；;。及和與:：]|\(\d+\)|（\d+）|檢出|殘留|農藥|防腐劑|甜味劑|重金屬|著色劑|漂白劑|動物用藥|真菌毒素|分別|為|含)+")


def squash(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def parse_date(s):
    try:
        return datetime.strptime(squash(s), "%Y/%m/%d").date().isoformat()
    except ValueError:
        return None


def clean_importer(s):
    """「22487569 西霸企業有限公司」-> (名稱, 統編)"""
    s = squash(s)
    m = re.search(r"(?<!\d)\d{8}(?!\d)", s)
    name = re.sub(r"\s+", "", s.replace(m.group(), "") if m else s)
    return name, m.group() if m else None


def parse_reasons(s):
    return [name for name, kw in REASONS if kw in str(s)]


def parse_measures(text):
    """回傳 [{substance, value, unit, ppm}]。看不懂的名稱留空，交給檢查規則送人工。"""
    t = squash(text).replace("μ", "u").replace("µ", "u")
    t = CONDITION.sub("", DERIVED.split(t)[0])
    out, end, last = [], 0, ""
    for m in MEASURE.finditer(t):
        gap = t[end : m.start()]
        seg = re.split(r"[、，,；;。]", gap)[-1]
        # 名稱本身帶逗號（例如 2,4-D）時不要切斷
        if re.search(r"\d[,，]\d", gap):
            seg = re.sub(r"^.*(?:檢出|、|；)", "", gap)
        seg = re.sub(r"^.*(?:檢出|添加)", "", seg)
        name = PREFIX.sub("", seg).strip(" 值為於及")
        if name[:1] in "（(" and not re.search(r"[)）]", name):
            name = name[1:]
        if "蒸發殘渣" in gap:
            name = "蒸發殘渣"
        if not name:
            name = last  # 「大腸桿菌 240、1100」同一物質的多次量測
        last, end = name, m.end()
        unit = next(u for u in UNIT.split("|") if u.lower() == m.group(3).lower())
        value = float(m.group(2).replace(",", ""))
        out.append({"substance": name, "op": m.group(1), "value": value, "unit": unit, "ppm": round(value * TO_PPM[unit], 6) if unit in TO_PPM else None})
    return out


def clean_row(i, r):
    name, tax = clean_importer(r["進口商名稱"])
    origin = squash(r["產地"])
    return {
        "id": i,
        "published": parse_date(r["發布日期"]),
        "accepted": parse_date(r["報驗受理日期"]),
        "origin": ORIGIN_ALIAS.get(origin, origin),
        "product": squash(r["主旨"]),
        "reasons": parse_reasons(r["原因"]),
        "reason_raw": squash(r["原因"]),
        "detail": squash(r["不合格原因暨檢出量詳細說明"]),
        "measures": parse_measures(r["不合格原因暨檢出量詳細說明"]),
        "hs": squash(r["貨品分類號列"]),
        "importer": name,
        "tax_id": tax,
        "photo": squash(r["附圖"]),
        "raw": r,
    }
