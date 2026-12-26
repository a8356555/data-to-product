"""Excel 格子的各種寫法。python3 -m unittest discover -s pipeline"""

import unittest

import shop


class CellTest(unittest.TestCase):
    TEXT = ["LUNCH BAG"]

    def read(self, cells):
        return shop._parse(b'<row r="2">' + cells + b"</row>", self.TEXT)[0][:3]

    def test_plain(self):
        self.assertEqual(self.read(b'<c r="A2" t="s"><v>0</v></c><c r="C2" s="1"><v>2.5</v></c>'), ["LUNCH BAG", "", "2.5"])

    def test_formulas_keep_their_value(self):
        for f in (b"<f>1+1</f>", b'<f t="shared" si="0"/>', b'<f t="shared" ref="A2:A9" si="0">B2*2</f>'):
            self.assertEqual(self.read(b'<c r="A2">' + f + b"<v>2</v></c>")[0], "2")

    def test_text_written_in_the_cell(self):
        self.assertEqual(self.read(b'<c r="A2" t="str"><f>B2</f><v>A &amp; B</v></c><c r="B2" t="inlineStr"><is><t>x</t></is></c>')[:2], ["A & B", "x"])

    def test_unreadable_cell_stops(self):
        with self.assertRaises(ValueError):
            self.read(b'<c r="A2"><v xml:space="preserve">2</v></c>')

    def test_extra_column_stops(self):
        with self.assertRaises(ValueError):
            self.read(b'<c r="I2"><v>2</v></c>')


if __name__ == "__main__":
    unittest.main()
