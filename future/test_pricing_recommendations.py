import unittest
from pricing_recommendations import make_recommendation


class PricingSuggestionTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"id": "a", "seller": "A", "final_price": 10000, "balance": 4},
            {"id": "b", "seller": "B", "final_price": 11000, "balance": 2},
            {"id": "c", "seller": "C", "final_price": 12000, "balance": 1},
            {"id": "d", "seller": "D", "final_price": 13000, "balance": 0},
            {"id": "e", "seller": "20BAR", "final_price": 1, "balance": 20},
        ]

    def run_analysis(self, **overrides):
        args = dict(current_price=12000, own_stock=8, competitor_rows=self.rows)
        args.update(overrides)
        return make_recommendation(**args)

    def test_more_than_one_percent_above_median_suggests_five_percent_decrease(self):
        r = self.run_analysis(current_price=12000)
        self.assertEqual(r["competitor_median_price"], 11000)
        self.assertEqual(r["action"], "decrease")
        self.assertEqual(r["recommended_price"], 11400)
        self.assertEqual(r["change_pct"], -5.0)

    def test_more_than_one_percent_below_median_suggests_five_percent_increase(self):
        r = self.run_analysis(current_price=10000)
        self.assertEqual(r["action"], "increase")
        self.assertEqual(r["recommended_price"], 10500)
        self.assertEqual(r["change_pct"], 5.0)

    def test_exactly_one_percent_difference_holds(self):
        r = self.run_analysis(current_price=11110)
        self.assertEqual(r["action"], "hold")

    def test_within_one_percent_holds(self):
        r = self.run_analysis(current_price=11050)
        self.assertEqual(r["action"], "hold")

    def test_zero_own_stock_is_excluded(self):
        r = self.run_analysis(own_stock=0, current_price=15000)
        self.assertEqual(r["action"], "hold")
        self.assertEqual(r["recommended_price"], 15000)
        self.assertIn("excluded", r["reason"])

    def test_negative_own_stock_is_excluded(self):
        self.assertEqual(self.run_analysis(own_stock=-1)["action"], "hold")

    def test_zero_and_negative_competitor_stock_are_excluded(self):
        r = self.run_analysis(current_price=10000)
        self.assertEqual(r["competitor_count"], 3)
        self.assertEqual(r["competitor_median_price"], 11000)

    def test_unknown_competitor_stock_is_retained_with_warning(self):
        rows = [{"seller": "A", "final_price": 10000},
                {"seller": "B", "final_price": 12000, "balance": 1}]
        r = self.run_analysis(competitor_rows=rows, current_price=14000)
        self.assertEqual(r["competitor_median_price"], 11000)
        self.assertTrue(any("unknown" in x.lower() for x in r["warnings"]))

    def test_missing_own_price_holds(self):
        r = self.run_analysis(current_price=None)
        self.assertEqual(r["action"], "hold")
        self.assertIsNone(r["recommended_price"])

    def test_no_competitors_holds(self):
        r = self.run_analysis(competitor_rows=[])
        self.assertEqual(r["action"], "hold")
        self.assertIsNone(r["competitor_median_price"])

    def test_duplicate_seller_card_is_removed(self):
        rows = self.rows + [dict(self.rows[0])]
        r = self.run_analysis(competitor_rows=rows)
        self.assertEqual(r["competitor_count"], 3)

    def test_every_suggestion_is_within_five_percent(self):
        for price in (1, 100, 8000, 11000, 25000):
            for r in (
                self.run_analysis(current_price=price),
                self.run_analysis(current_price=price, competitor_rows=[
                    {"seller": "A", "final_price": 20000, "balance": 1}
                ]),
            ):
                if r["change_pct"] is not None:
                    self.assertLessEqual(abs(r["change_pct"]), 5.0)


if __name__ == "__main__":
    unittest.main()
