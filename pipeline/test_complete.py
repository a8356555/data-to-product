"""檔案有沒有更新、有沒有缺的檢查。python3 -m unittest discover -s pipeline"""

import unittest
from datetime import date, datetime
from pathlib import Path

import complete

TODAY = date(2026, 3, 10)


def rows(*days):
    return [{"d": d} for d in days]


class CompleteTest(unittest.TestCase):
    def test_direct_and_checked_results(self):
        self.assertEqual(complete.not_updated(), (20000, date(2026, 1, 20), 40))
        self.assertEqual(complete.missing_day(), (9000, [date(2026, 3, 5)]))
        self.assertEqual(complete.cut_off(), (1000, 240))

    def test_readme_numbers_match_the_examples(self):
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text("utf-8")
        for row in complete.table():
            self.assertIn(f"| {' | '.join(row)} |", readme, "README 的數字過期了")

    def test_order_of_rows_does_not_matter(self):
        found = complete.check(rows("2026-03-04", "2026-03-01", "2026-03-04"), "d", TODAY)
        self.assertEqual(found["最新一筆"], date(2026, 3, 4))
        self.assertEqual(found["幾天沒更新"], 6)
        self.assertEqual(found["中間缺的日期"], [date(2026, 3, 2), date(2026, 3, 3)])

    def test_a_date_that_cannot_be_right_is_listed(self):
        found = complete.check(rows("2026-03-09", "3/8", "", None, "2206-03-05"), "d", TODAY)
        self.assertEqual(found["日期要問人"], rows("3/8", "", None, "2206-03-05"))
        self.assertEqual(found["最新一筆"], date(2026, 3, 9))
        self.assertEqual(found["中間缺的日期"], [])

    def test_a_date_with_a_time_counts_as_its_day(self):
        days = rows("2026-03-07 14:30:00", "2026-03-08T09:00:00", datetime(2026, 3, 9, 23, 59), date(2026, 3, 10))
        found = complete.check(days, "d", TODAY)
        self.assertEqual((found["最新一筆"], found["中間缺的日期"], found["日期要問人"]), (TODAY, [], []))

    def test_a_file_without_rows_has_no_latest_day(self):
        found = complete.check([], "d", TODAY, stated=5)
        self.assertEqual((found["最新一筆"], found["幾天沒更新"], found["還少幾筆"]), (None, None, 5))
        self.assertFalse(complete.check([], "d", TODAY)["可能沒抓完"])

    def test_a_round_thousand_is_suspicious_only_without_a_stated_total(self):
        full = rows(*["2026-03-09"] * 2000)
        self.assertTrue(complete.check(full, "d", TODAY)["可能沒抓完"])
        self.assertFalse(complete.check(full[1:], "d", TODAY)["可能沒抓完"])
        self.assertFalse(complete.check(full, "d", TODAY, stated=2000)["可能沒抓完"])


if __name__ == "__main__":
    unittest.main()
