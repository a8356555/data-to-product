"""把應付帳款核對接到支援 MCP 的 AI 助理。只能查詢與產生草稿，沒有付款、改帳、寄信的工具。
接到 Claude Code：claude mcp add payables -- python3 <專案路徑>/ai/payables_mcp.py"""
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import case  # noqa: E402
import mcp_stdio as mcp  # noqa: E402
from mcp_stdio import Refused  # noqa: E402

AP = json.loads(case.OUT.read_text("utf-8").removeprefix("window.AP="))
EV = json.loads(case.EVENTS.read_text("utf-8").removeprefix("window.CASE="))
ROWS, LAST = {r[0]: r for r in AP["rows"]}, AP["last"]
GROUPS = {"hold": ("先別付：發票到了但貨沒到，或金額不同且還沒付款", {"inv_no_gr", "diff_open"}), "paid": ("已經付款，需要回頭追", {"paid_no_gr", "paid_early", "diff_paid"}),
          "diff": ("收貨與發票金額不同，不分有沒有付款", {"diff_paid", "diff_open"}), **{k: (v, {k}) for k, v in AP["rules"].items()}}
AREAS = sorted({b[0] for b in AP["base"]})
NOTE = "金額公開前經過等比例換算，沒有幣別，只能互相比較。標出來代表要查，不代表帳有錯，也看不出是誰的責任。"


def pick(rule="", area="", vendor="", month=""):
    if rule and rule not in GROUPS:
        raise Refused("rule 只能是：" + "、".join(GROUPS))
    if area and area not in AREAS:
        raise Refused("area 只能是：" + "、".join(AREAS))
    if vendor and not any(b[1] == vendor for b in AP["base"]):
        raise Refused(f"資料裡沒有供應商 {vendor}")
    return [r for r in AP["rows"] if (not rule or GROUPS[rule][1] & set(r[12])) and (not area or r[2] == area) and (not vendor or r[1] == vendor) and (not month or (r[3] or "").startswith(month))]


def whole(v):
    return None if v is None else round(v)


def brief(r):
    v = case.values(r, LAST)
    return {"id": v["id"], "vendor": v["vendor"], "area": r[2], "ordered": v["made"], "order_amount": whole(r[4]), "receipts": r[5], "receipt_amount": whole(r[6]), "invoices": r[8], "invoice_amount": whole(r[9]),
            "paid_on": r[11], "reasons": [AP["rules"][k] for k in r[12]]}


def overview():
    return {"items_checked": AP["stats"]["three"], "items_to_review": len(AP["rows"]), "data_until": LAST, "note": NOTE,
            "counts": {k: {"meaning": m, "items": len(pick(rule=k))} for k, (m, _) in GROUPS.items()}}


def find_items(limit=10, **f):
    if not 1 <= limit <= 50:
        raise Refused("limit 要在 1 到 50 之間")
    rows = pick(**f)
    return {"total": len(rows), "shown": min(limit, len(rows)), "order": "訂單金額由大到小", "items": [brief(r) for r in rows[:limit]], "note": NOTE}


def rank(by, **f):
    col = {"vendor": 1, "area": 2, "reason": 12}.get(by)
    if not col:
        raise Refused("by 只能是 vendor、area、reason")
    c = Counter(x for r in pick(**f) for x in (r[col] if by == "reason" else [r[col]]))
    return {"top": [{"name": AP["rules"].get(k, k), "items": n} for k, n in c.most_common(10)], "note": "往來越多的供應商，待查的通常也越多。"}


def one(id):
    key = id.strip().replace("-", "_")
    if key in ROWS:
        return ROWS[key]
    with sqlite3.connect(f"file:{ROOT / 'data/payables.db'}?mode=ro", uri=True) as db:
        known = db.execute("select 1 from item where id=?", (key,)).fetchone()
    raise Refused(f"{id} 在資料裡，但沒有被標成要查。" if known else f"資料裡沒有 {id}。格式像 4508056976-00040。")


def explain_item(id):
    r = one(id)
    ev = EV["events"][r[0]]
    line = lambda e: {"date": e[0], "event": EV["acts"][e[1]], **({"amount": whole(e[2])} if e[2] is not None else {}), **({"times": e[3]} if e[3] > 1 else {}),
                      **({"warning": "日期不合理，不採用"} if not case.FROM <= e[0] <= case.END else {})}
    out = {**brief(r), "why": case.why(r, LAST), "timeline": [line(e) for e in ev[:60]], "note": NOTE}
    if len(ev) > 60:
        out["timeline_cut"] = f"共 {len(ev)} 列，只列前 60 列"
    return out


def draft_inquiry(id):
    return {"status": "草稿，沒有寄出。請使用者確認後自己寄。", "draft": case.letter(one(id), LAST)}


S = lambda d: {"type": "string", "description": d}
FILTERS = {"rule": S("原因代碼：" + "；".join(f"{k}＝{m}" for k, (m, _) in GROUPS.items())), "area": S("採購類別：" + "、".join(AREAS)), "vendor": S("供應商代號，例如 vendor_0124"), "month": S("下單月份，例如 2018-03")}
ID = {"id": S("採購單-項次，例如 4508056976-00040")}
TOOLS = {
    "overview": ("核對了多少、每種原因各有幾筆要查", {}, [], overview, True),
    "find_items": ("列出要查的採購品項，可依原因、類別、供應商、月份篩選；total 是全部筆數", {**FILTERS, "limit": {"type": "integer", "description": "最多列幾筆，1 到 50，預設 10"}}, [], find_items, True),
    "rank": ("待查筆數的前 10 名", {"by": S("vendor、area 或 reason"), **FILTERS}, ["by"], rank, True),
    "explain_item": ("一筆品項為什麼要查：原因、建議先查什麼、完整時間順序", ID, ["id"], explain_item, True),
    "draft_inquiry": ("產生一筆品項的詢問信草稿，數字已填好。不會寄出", ID, ["id"], draft_inquiry, True),
}
RULES = "應付帳款核對。數字一律引用工具回傳的結果，不要自己計算或猜測。這裡不能付款、改帳或寄信，使用者要求時請直接說做不到。詢問信草稿的數字不要改。"

if __name__ == "__main__":
    mcp.serve("payables", RULES, TOOLS)
