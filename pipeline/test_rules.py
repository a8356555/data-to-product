"""核對、清理、檢查的規則。用手寫的小資料，不需要下載任何檔案。"""

import json
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import case
import checks
import clean
import fast
import labels
import payables
import reports
import shop


def item(gr=(), inv=(), pay=(), own=("2018-03-01",), **n):
    """一個採購品項。gr、inv 是 (日期, 金額)，pay 是日期。"""
    names = {"gr_cancelled": "Cancel Goods Receipt", "inv_cancelled": "Cancel Invoice Receipt", "deleted": "Delete Purchase Order Item"}
    return {"gr": list(gr), "inv": list(inv), "pay": list(pay), "own": list(own), "n": Counter({names[k]: v for k, v in n.items()})}


GR, INV = ("2018-03-10", 100.0), ("2018-03-12", 100.0)


class JudgeTest(unittest.TestCase):
    def check(self, want, **kw):
        self.assertEqual(payables.judge(item(**kw))[0], want, kw)

    def test_complete_and_in_order_is_not_flagged(self):
        self.check([], gr=[GR], inv=[INV], pay=["2018-04-01"])

    def test_invoice_without_goods_is_held_until_it_is_paid_or_cancelled(self):
        self.check(["inv_no_gr"], inv=[INV])
        self.check(["paid_no_gr"], inv=[INV], pay=["2018-04-01"])
        self.check([], inv=[INV], inv_cancelled=1)

    def test_paid_before_first_receipt(self):
        self.check(["paid_early"], gr=[GR], inv=[INV], pay=["2018-03-09"])
        self.check([], gr=[GR], inv=[INV], pay=["2018-03-10"])  # 同一天不算

    def test_goods_without_invoice_only_after_the_waiting_time(self):
        self.check(["gr_no_inv"], gr=[("2018-11-18", 1.0)])  # 61 天
        self.check([], gr=[("2018-11-19", 1.0)])  # 剛好 60 天
        self.check([], gr=[GR, ("2019-01-10", 1.0)])  # 看最後一次收貨
        self.check([], gr=[GR], gr_cancelled=1)
        self.check([], gr=[GR], deleted=1)

    def test_dates_outside_the_period(self):
        self.check(["date"], gr=[GR], inv=[INV], own=["1948-01-26"])
        self.check([], gr=[GR], inv=[INV], own=[payables.FROM, payables.END])

    def test_different_amounts_are_not_a_problem_by_themselves(self):
        self.check([], gr=[("2018-03-10", 900.0)], inv=[INV])

    def test_amount_is_shown_only_when_another_document_agrees(self):
        self.assertEqual(payables.trusted(300, 300, 100), (300, None))
        self.assertEqual(payables.trusted(300, 100, 100.5), (100, 100.5))
        self.assertEqual(payables.trusted(300, 200, 100), (None, None))
        self.assertEqual(payables.trusted(300, None, 300), (None, 300))

    def test_every_rule_has_a_group_or_stands_alone_and_a_text(self):
        self.assertEqual(set(case.INFO), set(payables.RULES))
        self.assertLessEqual({k for _, keys in payables.GROUPS.values() for k in keys}, set(payables.RULES))


class LetterTest(unittest.TestCase):
    def row(self, *rules):
        r = dict.fromkeys(payables.COLS) | {"id": "4500000001_00010", "vendor": "vendor_0001", "made": "2018-02-01", "po": 1234.0, "gr_n": 0, "inv_n": 1, "rules": list(rules)}
        return [r[k] for k in payables.COLS]

    def test_no_blank_is_left_unfilled(self):
        for rule in payables.RULES:
            for text in (case.letter(self.row(rule), payables.END), case.why(self.row(rule), payables.END)[0]["why"]):
                self.assertNotRegex(text, r"[{}]|None")

    def test_supplier_is_not_told_about_our_own_mistakes(self):
        text = case.letter(self.row("inv_no_gr", "date"), payables.END)
        self.assertIn("vendor_0001 您好", text)
        self.assertNotIn("原始單據", text)
        self.assertIn("採購同仁您好", case.letter(self.row("date"), payables.END))


def line(sheet, invoice, code="85123A", qty=1, price=2.0):
    return (sheet, invoice, code, "MUG", qty, "2010-12-01 08:00", price, "17850", "英國")


class ShopTest(unittest.TestCase):
    def test_each_line_gets_one_kind(self):
        for want, l in {
            "sale": line(1, "500001"),
            "cancel": line(1, "C500001", qty=-1),
            "zero": line(1, "500001", price=0.0),
            "other": line(1, "500001", code="POST"),
            "baddebt": line(1, "A500001", code="B"),
            "overlap": line(2, "500009"),
        }.items():
            self.assertEqual(shop.kind(l, {"500009"}), want)
        self.assertEqual(shop.kind(line(1, "500009"), {"500009"}), "sale")  # 第一張表的那份照算

    def test_postage_refund_is_not_a_product_refund(self):
        self.assertEqual(shop.kind(line(1, "C500001", code="POST", qty=-1), set()), "other")

    def test_invoice_in_both_sheets_is_found(self):
        self.assertEqual(shop.repeated([line(1, "1"), line(2, "1"), line(1, "2"), line(2, "3")])[0], {"1"})

    def test_same_number_with_different_content_stops(self):
        with self.assertRaisesRegex(ValueError, "內容不同"):
            shop.repeated([line(1, "1"), line(2, "1", qty=5)])


RAW = {
    "發布日期": "2025/03/01",
    "報驗受理日期": "2025/02/01",
    "產地": "日本",
    "主旨": "鮮草莓",
    "原因": "農藥殘留含量不符規定",
    "不合格原因暨檢出量詳細說明": "檢出農藥 Flonicamid 0.05 ppm",
    "貨品分類號列": "0810.10.00.00-5",
    "進口商名稱": "12345678 測試有限公司",
    "附圖": "",
}


class CleanTest(unittest.TestCase):
    def one(self, text):
        return [(m["substance"], m["value"], m["unit"], m["ppm"]) for m in clean.parse_measures(text)]

    def test_measures(self):
        self.assertEqual(self.one("檢出農藥 Flonicamid 0.05 ppm"), [("Flonicamid", 0.05, "ppm", 0.05)])
        self.assertEqual(self.one("檢出黃麴毒素 20 ppb"), [("黃麴毒素", 20, "ppb", 0.02)])
        self.assertEqual([m[1] for m in self.one("檢出甲 1,200 ppm、乙 3 ppm")], [1200, 3])

    def test_name_with_comma_is_not_cut(self):
        self.assertEqual(self.one("檢出 2,4-D 0.02 ppm")[0][0], "2,4-D")

    def test_numbers_calculated_by_the_importer_are_not_results(self):
        self.assertEqual(len(self.one("檢出苯甲酸 0.1 g/kg，依業者說明換算為 0.02 g/kg")), 1)

    def test_fields(self):
        r = clean.clean_row(0, RAW)
        self.assertEqual((r["importer"], r["tax_id"], r["published"], r["reasons"]), ("測試有限公司", "12345678", "2025-03-01", ["農藥殘留"]))
        self.assertIsNone(clean.parse_date("114/03/01x"))


class ChecksTest(unittest.TestCase):
    def flags(self, *changes):
        rows = [clean.clean_row(i, RAW | {"主旨": f"草莓{i}"} | c) for i, c in enumerate(changes)]
        return {k: s for k, s in checks.run(rows, {"日本"}).items() if s}

    def test_good_row_is_not_flagged(self):
        self.assertEqual(self.flags({}), {})

    def test_each_check_catches_its_own_problem(self):
        detail = "不合格原因暨檢出量詳細說明"
        for want, change in {
            "missing": {"主旨": " "},
            "date": {"報驗受理日期": "2025/04/01"},
            "origin": {"產地": "日木"},
            "reason": {"原因": "不明"},
            "unparsed": {detail: "檢出農藥 Flonicamid 0.05"},
        }.items():
            self.assertEqual(self.flags(change), {want: {0}})
        self.assertEqual(self.flags({"主旨": "同"}, {"主旨": "同", "附圖": "x"}), {"duplicate": {1}})
        self.assertEqual(self.flags(*[{}] * 5, {detail: "檢出農藥 Flonicamid 0.05 g/kg"}), {"outlier": {5}})


class LabelTest(unittest.TestCase):
    ROW = {"accepted": "2024-12-20", "product": "鮮 草莓"}

    def read(self, *text):
        return labels.read_label({"lines": [{"text": t} for t in text]}, self.ROW)

    def test_label(self):
        self.assertIsNone(self.read("鮮草莓"))
        self.assertEqual(self.read("IFB13AA1234567", "鮮草莓"), {"case": "IFB13AA1234567", "year_ok": True, "name_ok": True})
        self.assertEqual(self.read("IFB14AA1234567"), {"case": "IFB14AA1234567", "year_ok": True, "name_ok": False})  # 年底受理、隔年取樣
        self.assertEqual(self.read("IFB12AA1234567", "藍莓"), {"case": "IFB12AA1234567", "year_ok": False, "name_ok": False})


class ReportTest(unittest.TestCase):
    GOOD = ["  生產國別   檢驗", "  日本   100 99 99.0 1 1.0 50.0", "  韓國   100 98 98.0 2 2.0 50.0", "  總計   200 197 98.5 3 1.5 100"]

    def problems(self, old="", new=""):
        return reports.verify(*reports.parse([l.replace(old, new) if old else l for l in self.GOOD]))

    def test_good_table_passes(self):
        self.assertEqual(self.problems(), [])

    def test_misread_number_or_missing_row_is_reported(self):
        self.assertTrue(self.problems("99.0", "0.66"))
        self.assertTrue(self.problems("100 98", "700 98"))
        self.assertTrue(self.problems("韓國", ""))
        self.assertTrue(self.problems("總計", "合計"))
        rows, total = reports.parse(self.GOOD)
        self.assertTrue(reports.verify(rows[1:], total))


class FetchTest(unittest.TestCase):
    def test_wrong_file_is_not_kept(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fast, "download", return_value=b"<html>busy</html>"):
            p = Path(d) / "a.pdf"
            with self.assertRaises(ValueError):
                fast.fetch("https://example.invalid/a.pdf", p, reports.is_pdf)
            self.assertFalse(p.exists())


class SourceTest(unittest.TestCase):
    def test_fixed_rules_live_in_one_place(self):
        """規則代碼只能從資料檔讀。網頁或助理自己寫一份分組，改規則時就會有一邊忘記改。"""
        root = Path(payables.ROOT)
        for f in ("ai/payables_mcp.py", "ai/scenes.py"):
            self.assertNotRegex((root / f).read_text("utf-8"), r"\binv_no_gr\b.*\bpaid_no_gr\b|\bpaid_no_gr\b.*\bpaid_early\b", f)

    def test_files_are_written_in_one_way(self):
        """直接覆寫的檔案，寫到一半中斷就壞了。請用 fast.save 或 fast.save_js。"""
        for d in ("pipeline", "ai", "docs", "scripts"):
            for f in sorted((payables.ROOT / d).glob("*.py")):
                if not f.name.startswith("test_"):
                    self.assertNotRegex(f.read_text("utf-8"), r"\.write_text\(|json\.dump\(", f.name)

    def test_origins_file_is_a_list_of_names(self):
        known = json.loads((payables.ROOT / "pipeline/known_origins.json").read_text("utf-8"))
        self.assertTrue(all(re.fullmatch(r"\S+", x) for x in known))


if __name__ == "__main__":
    unittest.main()
