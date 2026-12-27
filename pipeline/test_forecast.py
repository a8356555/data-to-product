"""銷量預測：不能偷看未來，成績要算對。用手寫的小資料。"""

import unittest

import forecast as f
import numpy as np

CUT = 460


def shop(*later):
    """4 個商品賣 460 天，再接上 later：(商品, 第幾天, 件數)。"""
    units = np.zeros((4, 520))
    units[:, :CUT] = np.random.default_rng(1).integers(0, 9, (4, CUT))
    for i, day, qty in later:
        units[i, day] += qty
    return f.Sales(units, (units > 0) * 1.0, units * 2)


class ForecastTest(unittest.TestCase):
    def test_later_sales_do_not_change_what_is_known(self):
        a, b = (x.before(CUT) for x in (shop(), shop((0, CUT, 500), (1, CUT + 1, 70), (3, CUT + 29, 9000))))
        for know in (f.features, f.eligible, *f.SIMPLE.values()):
            np.testing.assert_array_equal(know(a), know(b), know.__name__)

    def test_simple_rules_read_the_right_days(self):
        units = np.zeros((1, 400))
        units[0, [35, 64, 65, 310, 369, 370, 399]] = [1, 2, 100, 30, 60, 4, 5]  # 第 400 天往回看：去年同期是第 35 到 64 天
        past = f.Sales(units, units, units)
        self.assertEqual([rule(past).tolist() for rule in (f.last_month, f.average, f.last_year)], [[9], [33], [3]])

    def test_training_never_touches_the_test_period(self):
        for end in (120, 649, 739):
            days = f.training_days(end)
            self.assertLessEqual(max(days) + f.DAYS, end)
            self.assertGreaterEqual(min(days), 90)

    def test_products_are_chosen_by_past_sales_only(self):
        units = np.zeros((4, 90))
        for i, days in enumerate(([5, 40], [40, 80], [80], [5, 6, 80])):
            units[i, days] = 1
        self.assertEqual(f.eligible(f.Sales(units, units, units)).tolist(), [0, 1, 3])

    def test_error_is_right_on_hand_written_numbers(self):
        real = np.array([10.0, 10, 0])
        self.assertAlmostEqual(f.off(np.array([12.0, 5, 1]), real), 40)  # 差 2+5+1=8 件，賣出 20 件
        self.assertAlmostEqual(f.bias(np.array([12.0, 5, 1]), real), -10)  # 猜 18 件，少 2 件

    def test_stock_is_right_on_hand_written_numbers(self):
        got = f.stocked(np.array([5.0, 10, 4, 0]), np.array([3.0, 12, 4, 1]))
        self.assertEqual(got, {"enough": 50.0, "left": 10.0, "short": 15.0})  # 賣出 20 件，剩 2 件，少 3 件
        m = f.margin(np.repeat([10.0, 20, 30, 40], 100), np.tile(np.arange(1.0, 101), 4))  # 每種預測各 100 次，實際 1 到 100 件
        self.assertEqual(m.stock(np.array([10.0, 40])).tolist(), [91, 91])

    def test_only_orders_undone_the_same_day_are_dropped(self):
        sale = lambda at, qty: (at, "A", "X", qty)
        sales = [
            sale("2011-01-18 10:01", 74215),
            sale("2011-01-18 09:00", 6),
            sale("2011-01-18 09:30", 6),
            sale("2011-01-20 09:00", 8),
            sale("2011-01-21 12:00", 5),
            sale("2011-01-22 12:00", 9),
        ]
        cancels = [sale("2011-01-18 10:17", -74215), sale("2011-01-18 11:00", -6), sale("2011-01-21 09:00", -8), sale("2011-01-21 09:00", -5), sale("2011-01-22 13:00", -4)]
        self.assertEqual(sorted(r[3] for r in f.real_orders(sales, cancels)), [5, 6, 8, 9])  # 隔天退、先退後買、只退一部分的，都留著


if __name__ == "__main__":
    unittest.main()
