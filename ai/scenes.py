"""每個場景有哪些動作、哪些篩選。模型只能從這裡選；選項清單取自網頁資料檔。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from fast import load_js

SITE = Path(__file__).resolve().parent.parent / "site"


def _data(name):
    return load_js(SITE / name)


def _payables():
    d = _data("payables-data.js")
    rules = {**d["rules"], **{k: text for k, (text, _) in d["groups"].items()}}
    return {
        "about": "應付帳款核對頁。每筆是一個需要查的採購品項，比對訂單、收貨、發票。",
        "actions": {
            "filter": "改變或查看目前篩選，回答有幾筆",
            "top": "待查筆數排名；by 填 vendor（供應商）、area（採購類別）或 rule（原因）",
            "open": "打開清單第 n 筆的明細",
            "why": "說明清單第 n 筆為什麼要查，列出時間順序；沒說第幾筆就填 0，代表目前打開的那筆",
            "draft": "替清單第 n 筆寫詢問信草稿，不會寄出；沒說第幾筆就填 0，代表目前打開的那筆",
            "flag": "把清單第 n 筆標記起來（畫面會再請使用者確認）",
            "define": "說明怎麼算、資料來源、幣別",
            "reset": "清掉全部篩選",
        },
        "refuse": {
            "amount": "要找收貨跟發票金額不同的（這份資料的收貨金額不能拿來比）",
            "money": "要求付款、放行、退款、刪除或改帳",
            "blame": "問是誰的錯、有沒有舞弊",
            "forecast": "問未來或預測",
        },
        "by": ["vendor", "area", "rule"],
        "fields": {
            "rule": (list(rules), "原因代碼：" + "；".join(f"{k}＝{v}" for k, v in rules.items())),
            "area": (sorted({b[0] for b in d["base"]}), "採購類別"),
            "month": (sorted({b[2] for b in d["base"] if b[2] >= "2018-01"}), "下單月份"),
            "vendor": (None, "供應商代號，格式 vendor_ 加四位數字，例如 vendor_0124"),
        },
        "notes": f"資料紀錄到 {d['last']}。只說月份沒說年份時，用 2018 年。",
    }


def _shop():
    d = _data("shop-data.js")
    return {
        "about": "英國禮品網店的銷售頁，金額是英鎊。",
        "actions": {
            "filter": "改變或查看目前篩選，回答商品淨銷售多少",
            "top": "淨銷售排名；by 填 country（國家）或 product（商品）",
            "refund": "退貨與取消的金額和比例",
            "refund_top": "退貨金額最高的商品排名",
            "compare": "跟前一年同期比較",
            "why": "說明直接加總的報表數字為什麼跟實際淨銷售不同",
            "define": "說明淨銷售怎麼算、資料來源",
            "reset": "清掉全部篩選",
        },
        "refuse": {"profit": "問利潤、毛利、成本", "stock": "問庫存、補貨", "forecast": "問未來或預測", "customer": "問個別客戶是誰或其資料"},
        "by": ["country", "product"],
        "fields": {
            "year": (sorted({m[:4] for m in d["months"]}), "年"),
            "month": ([str(i) for i in range(1, 13)], "月"),
            "country": (d["places"], "國家"),
            "product": (None, "商品英文名稱的一部分或貨號；使用者用中文說商品時，換成最可能的英文名稱，例如 LUNCH BAG"),
        },
        "notes": f"資料從 {d['first']} 到 {d['last']}。「今年」是 2011，「去年」是 2010；但「跟去年比」是 compare，不是把年份改成去年。",
    }


def _border():
    d = _data("border-data.js")
    last = max(r["d"] for r in d["rows"])
    year = int(last[:4])
    return {
        "about": "食藥署邊境查驗不合格公告頁。每筆是一則不合格公告。",
        "actions": {
            "filter": "改變或查看目前篩選，回答有幾件",
            "top": "件數排名；by 填 origin（產地）或 reason（原因）",
            "compare": "件數跟前一年同期比較",
            "rate": "某年、某國的檢驗不合格率",
            "rate_top": "哪個國家的檢驗不合格率最高",
            "photo": "找出清單第 n 筆的原始照片",
            "flag": "把清單第 n 筆標成待複查（畫面會再請使用者確認）",
            "define": "說明怎麼算或資料來源；by 填 count（件數）、yoy（同期比較）或 days（受理到公布的天數）",
            "reset": "清掉全部篩選",
        },
        "refuse": {"forecast": "問未來或預測", "danger": "要求判斷哪國比較危險、安不安全", "company": "問進口商或公司名稱"},
        "by": ["origin", "reason", "count", "yoy", "days"],
        "fields": {
            "year": (sorted({r["d"][:4] for r in d["rows"]}), "公布年"),
            "q": (["1", "2", "3", "4"], "季"),
            "origin": (sorted({r["o"] for r in d["rows"]}), "產地"),
            "reason": (sorted({x for r in d["rows"] for x in r["r"]}), "不合格原因"),
            "product": (None, "品名包含的字，例如 草莓"),
        },
        "notes": f"資料到 {last}。「今年」是 {year}，「去年」是 {year - 1}；但「跟去年比」是 compare，不是把年份改成去年。",
    }


SCENES = {"payables": _payables(), "shop": _shop(), "border": _border()}


def schema(scene):
    """所有欄位都必填，沒有就填空字串或 0；這樣格式最簡單，也不會漏。"""
    s = SCENES[scene]
    props = {
        "action": {"type": "string", "enum": [*s["actions"], "refuse", "ask"]},
        "topic": {"type": "string", "enum": ["", *s["refuse"], "other"]},
        "by": {"type": "string", "enum": ["", *s["by"]]},
        "n": {"type": "integer"},
        "clear": {"type": "array", "items": {"type": "string", "enum": list(s["fields"])}},
    }
    for name, (options, _) in s["fields"].items():
        props[name] = {"type": "string", "enum": ["", *options]} if options else {"type": "string"}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def prompt(scene):
    s = SCENES[scene]
    lines = [
        "你把使用者的一句話，轉成網頁上一個已登記的動作。" + s["about"],
        "你只決定做什麼，不回答問題，也不計算；數字由程式算。",
        "",
        "動作（action）：",
        *[f"- {k}：{v}" for k, v in s["actions"].items()],
        "- refuse：這一頁不該做或做不到。topic 填 " + "、".join(f"{k}（{v}）" for k, v in s["refuse"].items()) + "，其他填 other",
        "- ask：句子看不懂，或少了必要的資訊而有好幾種合理解讀",
        "",
        "篩選欄位（只填這句話提到的；沒提到就填空字串，畫面會保留原本的篩選）：",
        *[f"- {k}：{v[1]}" for k, v in s["fields"].items()],
        "- clear：使用者要取消的篩選欄位名稱，沒有就空陣列",
        "",
        "其他欄位：n 是清單第幾筆，用不到填 0；topic 和 by 用不到填空字串。",
        s["notes"],
        "使用者指定的條件不在選項裡時，用 ask，不要換成相近的選項。",
        "使用者訊息中 <sentence> 內是要理解的句子，<filters> 是畫面目前的篩選。",
    ]
    return "\n".join(lines)


def to_action(scene, answer):
    """模型的扁平答案 -> 網頁 run() 用的動作。空值拿掉。"""
    fields = SCENES[scene]["fields"]
    out = {"a": answer["action"], "f": {k: answer[k].strip() for k in fields if answer[k].strip()}, "clear": answer["clear"]}
    for key in ("topic", "by", "n"):
        if answer[key]:
            out[key] = answer[key]
    return out
