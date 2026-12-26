"""一筆品項「為什麼要查」和詢問信草稿。文字只寫在這裡，網頁與 MCP 共用；數字一律從核對結果填入。
python3 pipeline/case.py   重讀原始事件，產生每筆待查品項的時間順序 -> site/payables-events.js"""
import json
from collections import defaultdict
from itertools import chain, groupby

from fast import parallel, save
from payables import _open, _parse, END, FROM, MARKS, OUT, RAW, ROOT

EVENTS = ROOT / "site/payables-events.js"
# to：這個問題該問誰。why：發生什麼事；ask：信裡要請對方做的事；check：自己先查什麼
INFO = {
    "paid_no_gr": {"to": "vendor", "why": "{paid} 已經付款，但查不到任何收貨紀錄。", "ask": "請提供這筆的出貨日期與簽收單。", "check": "先問倉庫是不是收了貨沒登記。"},
    "paid_early": {"to": "buyer", "why": "{paid} 就付款了，{gr_date} 才第一次收到貨。", "ask": "請確認這筆是不是約定好的預付款。", "check": "先看合約有沒有寫預付。"},
    "inv_no_gr": {"to": "vendor", "why": "{inv_date} 已收到發票，但查不到收貨紀錄，也還沒付款。", "ask": "請提供出貨日期與簽收單；還沒出貨的話，請告知預計到貨日。", "check": "先問倉庫是不是收了貨沒登記。"},
    "diff_paid": {"to": "vendor", "why": "收貨登記 {gr}，發票是 {inv}，差 {diff}；{paid} 已付款。", "ask": "請提供這張發票的數量與單價明細，讓我們核對差額。", "check": "先核對收貨單的數量與單價。"},
    "diff_open": {"to": "vendor", "why": "收貨登記 {gr}，發票是 {inv}，差 {diff}；還沒付款。", "ask": "請提供這張發票的數量與單價明細，讓我們核對差額。", "check": "先核對收貨單的數量與單價。"},
    "gr_no_inv": {"to": "vendor", "why": "已登記收貨 {gr_n} 次，最早是 {gr_date}，到 {last} 還沒有發票。", "ask": "請確認發票是否已開立；已開立的話，請再寄一份。", "check": "先看發票是不是寄到別的窗口。"},
    "date": {"to": "buyer", "why": f"有內部登錄的日期落在 {FROM} 到 {END} 之外。", "ask": "請查原始單據，確認正確的日期。", "check": "先看是不是打錯年份。"},
}
LETTER = {
    "vendor": "主旨：請協助確認採購單 {id}\n\n{vendor} 您好：\n\n我們核對採購單 {id}（{made} 下單，訂單金額 {po}）時，發現：\n{facts}\n\n麻煩您：\n{asks}\n\n謝謝。\n（請填上你的姓名與聯絡方式）",
    "buyer": "主旨：請協助確認採購單 {id}\n\n採購同仁您好：\n\n核對採購單 {id}（{vendor}，{made} 下單，訂單金額 {po}）時，發現：\n{facts}\n\n麻煩您：\n{asks}\n\n謝謝。\n（請填上你的姓名與聯絡方式）",
}
AMOUNT = ("Create Purchase Order Item", "Record Goods Receipt", "Record Invoice Receipt")  # 其他事件的金額意義不明，不顯示
ACTS = {
    "Create Purchase Requisition Item": "提出請購", "Create Purchase Order Item": "下訂單", "Receive Order Confirmation": "供應商確認訂單", "Update Order Confirmation": "更新訂單確認",
    "Record Goods Receipt": "登記收貨", "Cancel Goods Receipt": "取消收貨", "Record Service Entry Sheet": "登記服務完成", "Vendor creates invoice": "供應商開發票（日期由供應商填）",
    "Vendor creates debit memo": "供應商開扣款單（日期由供應商填）", "Record Invoice Receipt": "登記發票", "Cancel Invoice Receipt": "取消發票", "Record Subsequent Invoice": "登記後續發票",
    "Cancel Subsequent Invoice": "取消後續發票", "Clear Invoice": "付款結清", "Set Payment Block": "暫停付款", "Remove Payment Block": "解除暫停付款", "Change Price": "改單價",
    "Change Quantity": "改數量", "Change Currency": "改幣別", "Change Delivery Indicator": "改交貨註記", "Change Final Invoice Indicator": "改最終發票註記", "Change Storage Location": "改倉位",
    "Change Approval for Purchase Order": "改訂單核准", "Release Purchase Order": "放行訂單", "Delete Purchase Order Item": "刪除訂單品項", "Reactivate Purchase Order Item": "恢復訂單品項",
    "Block Purchase Order Item": "凍結訂單品項", "SRM: Created": "採購平台：建立", "SRM: Complete": "採購平台：填寫完成", "SRM: Ordered": "採購平台：已訂購",
    "SRM: Change was Transmitted": "採購平台：送出變更", "SRM: Awaiting Approval": "採購平台：等待核准", "SRM: In Transfer to Execution Syst.": "採購平台：轉入系統", "SRM: Document Completed": "採購平台：文件完成",
}


def values(r, last):
    """核對結果的一列 -> 可以填進句子的值。"""
    m = lambda v: "—" if v is None else f"{v:,.0f}"
    diff = None if r[6] is None or r[9] is None else abs(r[6] - r[9])
    return {"id": r[0].replace("_", "-"), "vendor": r[1], "made": r[3], "po": m(r[4]), "gr_n": str(r[5]), "gr": m(r[6]), "gr_date": r[7] or "—",
            "inv": m(r[9]), "inv_date": r[10] or "—", "paid": r[11] or "—", "diff": m(diff), "last": last}


def fill(text, v):
    for k, x in v.items():
        text = text.replace("{" + k + "}", x)
    return text


def why(r, last):
    v = values(r, last)
    return [{"rule": k, "why": fill(INFO[k]["why"], v), "check": INFO[k]["check"]} for k in r[12]]


def letter(r, last):
    """有要問供應商的就寫給供應商，否則寫給採購同仁。一封信只放該問這個人的事。"""
    to = "vendor" if any(INFO[k]["to"] == "vendor" for k in r[12]) else "buyer"
    keys = [k for k in r[12] if INFO[k]["to"] == to]
    lines = lambda f: "\n".join(f"{i}. {INFO[k][f]}" for i, k in enumerate(keys, 1))
    return fill(LETTER[to].replace("{facts}", lines("why")).replace("{asks}", lines("ask")), values(r, last))


def main():
    ap = json.loads(OUT.read_text("utf-8").removeprefix("window.AP="))
    ids, raw, names = {r[0] for r in ap["rows"]}, defaultdict(list), list(ACTS)
    index = {a: i for i, a in enumerate(names)}
    for e in chain.from_iterable(parallel(_open, (RAW,), MARKS, _parse)):
        if e[0] in ids:
            raw[e[0]].append((e[6], index[e[5]], e[4] if e[5] in AMOUNT else None))  # 沒登記過的事件會在這裡停下來
    out = {}
    for r in ap["rows"]:  # 同一天同一種事件合併成一列，記次數
        out[r[0]] = [[*k, len(list(g))] for k, g in groupby(sorted(raw[r[0]], key=lambda x: x[0]))]
        assert sum(x[3] for x in out[r[0]] if names[x[1]] == "Record Goods Receipt") == r[5]
    text = json.dumps({"acts": list(ACTS.values()), "info": INFO, "letter": LETTER, "from": FROM, "to": END, "events": out}, ensure_ascii=False, separators=(",", ":"))
    save(EVENTS, "window.CASE=" + text)
    print(f"{len(out):,} 筆品項、{sum(map(len, raw.values())):,} 個事件")


if __name__ == "__main__":
    main()
