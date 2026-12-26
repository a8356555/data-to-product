"""首頁的三個數字，直接取自各場景的產出，不手抄。python3 pipeline/home.py"""
import json
from pathlib import Path

from fast import save

SITE = Path(__file__).resolve().parent.parent / "site"
load = lambda f, v: json.loads((SITE / f).read_text().removeprefix(f"window.{v}="))
ap, shop, border = load("payables-data.js", "AP"), load("shop-data.js", "SHOP"), load("border-data.js", "DATA")
net = sum(b[5] + b[6] for b in shop["bridge"])
rec = border["reconcile"].values()
home = {"a": f"{ap['stats']['three']:,} 個品項，找出 {len(ap['rows']):,} 個要查", "a2": f"其中 {ap['count']['paid_no_gr']} 個已付款，但查無收貨紀錄",
        "b": f"£{shop['stats']['raw'] / 1e6:.2f}M → £{net / 1e6:.2f}M", "b2": f"直接加總與實際淨銷售的差異；有 {shop['stats']['same_invoices']:,} 張發票被重複計算",
        "c": f"{sum(r['same'] for r in rec):,} 筆公告，PDF 與資料庫逐筆一致", "c2": f"抽 {border['photos']['tried']} 張照片，{border['photos']['labels']} 張有標籤，{border['photos']['labels'] - border['photos']['agree']} 張標出來請人看"}
save(SITE / "home-data.js", "window.HOME=" + json.dumps(home, ensure_ascii=False))
print(home)
