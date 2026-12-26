"""推薦：不能偷看未來，成績要算對。用手寫的小資料。"""

import unittest

import numpy as np
import recommend as r


def sales(*rows):
    """rows: (客戶, 商品, 第幾天)"""
    a = np.array(rows)
    return r.Sales(a[:, 0], a[:, 1], a[:, 2], np.ones(4, np.float32), list("abcd"), list("abcd"), 3)


PAST = [(0, 0, 1), (0, 0, 20), (0, 1, 30), (1, 0, 5), (1, 2, 25), (2, 0, 28)]


class RecommendTest(unittest.TestCase):
    def test_later_sales_do_not_change_what_is_known(self):
        a, b = (r.look(sales(*PAST, *later), 40) for later in ([(0, 3, 45), (1, 3, 45), (2, 3, 45)], [(0, 1, 40), (1, 1, 41), (2, 2, 60), (0, 3, 99)]))
        for name in r.View.__dataclass_fields__:
            if name != "truth":
                np.testing.assert_array_equal(getattr(a, name), getattr(b, name), name)

    def test_training_never_touches_the_test_period(self):
        self.assertLessEqual(max(r.training_days(1000)) + r.DAYS, 1000)

    def test_hits_counts_only_real_purchases(self):
        v = r.look(sales(*PAST, (0, 3, 45), (0, 0, 50)), 40)
        score = np.tile(np.array([4.0, 3, 2, 1]), (len(v.active), 1))
        self.assertEqual(r.hits(v, score)[0].tolist(), [2])
        self.assertEqual(r.hits(v, score, new=True)[0].tolist(), [1])  # 商品 0 以前買過，不算


if __name__ == "__main__":
    unittest.main()
