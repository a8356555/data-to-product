"""首頁的三個數字，直接取自各場景的產出，不手抄。python3 pipeline/home.py"""

from pathlib import Path

from fast import load_js, save_js

SITE = Path(__file__).resolve().parent.parent / "site"


def numbers():
    ap, shop, border = (load_js(SITE / f"{n}-data.js") for n in ("payables", "shop", "border"))
    net = sum(b[5] + b[6] for b in shop["bridge"])
    photos = border["photos"]
    return {
        "a": f"{ap['stats']['three']:,} 個品項，找出 {len(ap['rows']):,} 個要查",
        "a2": f"其中 {ap['count']['paid_no_gr']} 個已付款，但查無收貨紀錄",
        "b": f"£{shop['stats']['raw'] / 1e6:.2f}M → £{net / 1e6:.2f}M",
        "b2": f"直接加總與實際淨銷售的差異；有 {shop['stats']['same_invoices']:,} 張發票被重複計算",
        "c": f"{sum(r['same'] for r in border['reconcile'].values()):,} 筆公告，PDF 與資料庫逐筆一致",
        "c2": f"抽 {photos['tried']} 張照片，{photos['labels']} 張有標籤，{photos['labels'] - photos['agree']} 張標出來請人看",
    }


if __name__ == "__main__":
    save_js(SITE / "home-data.js", "HOME", numbers())
    print(numbers())
