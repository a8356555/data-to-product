"""site/ 裡的資料檔要跟現在的程式一致。改了規則卻忘記重跑時，這裡會失敗。"""

import unittest
from collections import Counter

import case
import home
import payables
from fast import load_js

AP, EVENTS = load_js(payables.OUT), load_js(case.EVENTS)
AGAIN = "請重跑 pipeline/payables.py、case.py、home.py"


class SiteDataTest(unittest.TestCase):
    def test_rules_and_texts_match_the_code(self):
        self.assertEqual(AP["rules"], payables.RULES, AGAIN)
        self.assertEqual(AP["groups"], {k: [t, list(v)] for k, (t, v) in payables.GROUPS.items()}, AGAIN)
        self.assertEqual(AP["cols"], payables.COLS, AGAIN)
        self.assertEqual((EVENTS["info"], EVENTS["letter"]), (case.INFO, case.LETTER), AGAIN)

    def test_every_item_has_its_history(self):
        self.assertEqual({r[0] for r in AP["rows"]}, set(EVENTS["events"]), AGAIN)

    def test_counts_match_the_list(self):
        self.assertEqual(AP["count"], Counter(k for r in AP["rows"] for k in r[payables.COLS.index("rules")]), AGAIN)

    def test_readme_numbers_match_the_data(self):
        text = (payables.ROOT / "README.md").read_text("utf-8")
        n, m = AP["count"], load_js(payables.ROOT / "site/recommend-data.js")["methods"]
        fore = load_js(payables.ROOT / "site/forecast-data.js")
        off, stock = fore["methods"], fore["stock"]
        for want in (
            f"**{n['inv_no_gr']} 筆先不要付",
            f"查出 {n['inv_no_gr']} 筆先別付",
            f"**{n['paid_no_gr']} 筆已經付了",
            f"{AP['items']:,} 個品項裡，有 {AP['stats']['three']:,} 個需要三邊核對，最後剩 {len(AP['rows']):,} 個",
            f"其中 {n['gr_no_inv']:,} 個",
            f"有 {load_js(payables.ROOT / 'site/shop-data.js')['stats']['same_invoices']:,} 張發票被算了兩次",
            f"機器學習平均中 {m['model']['all']['hits']:.2f} 個，「再推他買過的」中 {m['again']['all']['hits']:.2f} 個",
            f"是 {m['model']['new']['hits']:.2f} 個比 {m['popular']['new']['hits']:.2f} 個",
            f"「跟最近 30 天一樣」總共差 {off['last']['off']:.1f} 件，機器學習差 {off['model']['off']:.1f} 件",
            f"多備兩成，只有 {stock['plus20']['enough']:.1f}% 的時候夠賣",
            f"有 {stock['last']['enough']:.1f}% 的時候夠賣，但還是沒到我設定的九成",
            f"從剩 {stock['plus20']['left']:.1f} 件變成剩 {stock['last']['left']:.1f} 件",
        ):
            self.assertIn(want, text, "README 的數字過期了")

    def test_home_numbers_come_from_the_other_pages(self):
        self.assertEqual(load_js(home.SITE / "home-data.js"), home.numbers(), AGAIN)


if __name__ == "__main__":
    unittest.main()
