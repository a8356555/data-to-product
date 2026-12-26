"""python3 -m unittest discover -s pipeline"""

import json
import unittest

import payables

EVENT = {
    "ocel:timestamp": "2018-01-02T00:00:00",
    "ocel:activity": "Clear Invoice",
    "ocel:vmap": {"cID": "1", "cItemCat": "x", "cVendorName": "v", "eCumNetWorth": 1.0},
    "ocel:omap": [],
}


class ParseTest(unittest.TestCase):
    def block(self, *keys):
        return ",".join(f'"{k}": {json.dumps(EVENT)}' for k in keys).encode()

    def test_reads_every_event(self):
        self.assertEqual(payables._parse(self.block("a", "b")), [("1", "x", "v", "", 1.0, "Clear Invoice", "2018-01-02")] * 2)

    def test_repeated_event_id_stops(self):
        with self.assertRaisesRegex(ValueError, "重複"):
            payables._parse(self.block("a", "a"))


if __name__ == "__main__":
    unittest.main()
