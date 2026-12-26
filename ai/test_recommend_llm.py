"""AI 重排推薦：只接受候選清單裡的編號。不連線、不收費。"""

import json
import unittest

import recommend_llm as r


class PickedTest(unittest.TestCase):
    def test_only_listed_products_once_and_at_most_ten(self):
        shown = [50 + i for i in range(30)]
        self.assertEqual(r.picked({"picks": [3, 3, 0, 31, -1, 1]}, shown), [52, 50])
        self.assertEqual(len(r.picked({"picks": list(range(1, 31))}, shown)), 10)

    def test_a_failed_or_unformatted_reply_is_not_scored(self):
        good = {"is_error": False, "structured_output": {"picks": [2]}, "total_cost_usd": 0.01}
        self.assertEqual(r.answer(json.dumps(good), [50, 51]), ([51], 0.01))
        for bad in ({**good, "is_error": True}, {**good, "structured_output": None}):
            with self.assertRaises(ValueError):
                r.answer(json.dumps(bad), [50, 51])


if __name__ == "__main__":
    unittest.main()
