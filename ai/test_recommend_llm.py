"""AI 重排推薦：只接受候選清單裡的編號。不連線、不收費。"""

import unittest

import recommend_llm as r


class PickedTest(unittest.TestCase):
    def test_only_listed_products_once_and_at_most_ten(self):
        shown = [50 + i for i in range(30)]
        self.assertEqual(r.picked({"picks": [3, 3, 0, 31, -1, 1]}, shown), [52, 50])
        self.assertEqual(len(r.picked({"picks": list(range(1, 31))}, shown)), 10)


if __name__ == "__main__":
    unittest.main()
