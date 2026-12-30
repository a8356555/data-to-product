"""合併與整理表格的規則。python3 -m unittest discover -s pipeline"""

import unittest
from pathlib import Path

import merge


class ExamplesTest(unittest.TestCase):
    def test_direct_and_checked_results(self):
        self.assertEqual(merge.shipped_twice(), (4000, 3000))
        self.assertEqual(merge.lost_zeros(), (4, 1, 3))
        self.assertEqual(merge.poorer_row(), (1, 3))
        self.assertEqual(merge.new_category(), (4200, 5000, 800))
        self.assertEqual(merge.two_numbers(), (180, 80, 1))

    def test_readme_numbers_match_the_examples(self):
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text("utf-8")
        for row in merge.table():
            self.assertIn(f"| {' | '.join(row)} |", readme, "README 的數字過期了")


class JoinTest(unittest.TestCase):
    def test_repeated_number_stops(self):
        with self.assertRaisesRegex(ValueError, "重複：A1"):
            merge.join([{"k": "A1"}], [{"k": "A1", "n": 1}, {"k": "A1 ", "n": 2}], "k")

    def test_same_column_in_both_tables_stops(self):
        with self.assertRaisesRegex(ValueError, "金額"):
            merge.join([{"k": "A1", "金額": 1}], [{"k": "A1", "金額": 2}], "k")

    def test_rows_stay_and_both_sides_are_listed(self):
        rows, no_match, unused, zeros = merge.join([{"k": "1", "a": 1}, {"k": "2", "a": 2}], [{"k": "2", "b": 5}, {"k": "3", "b": 6}], "k")
        self.assertEqual(rows, [{"k": "1", "a": 1}, {"k": "2", "a": 2, "b": 5}])
        self.assertEqual((no_match, unused, zeros), (["1"], ["3"], []))

    def test_blank_numbers_never_match(self):
        rows, no_match, unused, _ = merge.join([{"k": ""}, {"k": None}], [{"k": "", "b": 1}, {"k": " ", "b": 2}], "k")
        self.assertEqual((rows, no_match, unused), ([{"k": ""}, {"k": None}], ["", ""], ["", ""]))

    def test_leading_zeros_match_only_when_there_is_one_choice(self):
        self.assertEqual(merge.pair(["007", "12"], [7, 12]), {"007": "7", "12": "12"})
        self.assertEqual(merge.pair(["007", "07"], [7]), {})  # 兩個都像，不猜
        self.assertEqual(merge.pair(["007", "7"], [7]), {"7": "7"})  # 7 已經有人對到了
        self.assertEqual(merge.pair(["0070"], [7]), {})

    def test_matches_that_only_differ_by_zeros_are_listed(self):
        rows, no_match, unused, zeros = merge.join([{"k": "0123"}, {"k": "5"}], [{"k": 123, "b": 1}, {"k": 5, "b": 2}], "k")
        self.assertEqual([r["b"] for r in rows], [1, 2])
        self.assertEqual((no_match, unused, zeros), ([], [], [("0123", "123")]))


class CleanTest(unittest.TestCase):
    def test_dedupe_fills_blanks_and_lists_differences(self):
        rows = [{"k": "1", "電話": "", "地址": "甲"}, {"k": "1", "電話": "5", "地址": "乙"}]
        self.assertEqual(merge.dedupe(rows, "k"), ([{"k": "1", "電話": "5", "地址": "甲"}], [("1", "地址", "甲", "乙")]))

    def test_dedupe_keeps_rows_without_a_number(self):
        self.assertEqual(len(merge.dedupe([{"k": "", "a": 1}, {"k": "", "a": 2}], "k")[0]), 2)

    def test_totals_always_add_up_and_new_names_are_listed(self):
        out = merge.total_by([{"c": "x", "n": 1}, {"c": "y", "n": 2}, {"c": None, "n": 4}], "c", "n", {"x": "甲"})
        self.assertEqual(out, ({"甲": 1, "未分類": 6}, ["", "y"]))

    def test_only_a_whole_number_is_read(self):
        good, ask = merge.numbers([{"n": s} for s in ("1,200", "-3.5", " 7 ", "1,20", "100/20", "約 5", "", "1.2.3")], "n")
        self.assertEqual([r["n"] for r in good], [1200, -3.5, 7])
        self.assertEqual([r["n"] for r in ask], ["1,20", "100/20", "約 5", "", "1.2.3"])


if __name__ == "__main__":
    unittest.main()
