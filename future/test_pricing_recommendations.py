import unittest
from pricing_recommendations import make_recommendation


class PricingSuggestionTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"id": "a", "seller": "A", "ozon_card_price": 9000, "balance": 4},
            {"id": "b", "seller": "B", "ozon_card_price": 9200, "balance": 2},
            {"id": "c", "seller": "C", "ozon_card_price": 9300, "balance": 1},
            {"id": "d", "seller": "D", "ozon_card_price": 9400, "balance": 9},
            {"id": "e", "seller": "Out", "ozon_card_price": 1000, "balance": 0},
            {"id": "f", "seller": "Negative", "ozon_card_price": 1100, "balance": -2},
        ]

    def run_analysis(self, **overrides):
        args = dict(current_price=9300, own_ozon_card_price=9500, own_stock=20,
                    sales_7d=2, competitor_rows=self.rows)
        args.update(overrides)
        return make_recommendation(**args)

    def test_rank_uses_our_ozon_card_price_not_product_price(self):
        r = self.run_analysis(current_price=8000, own_ozon_card_price=9500)
        self.assertEqual(r["competitor_rank"], 5)
        self.assertEqual(r["action"], "decrease")
        self.assertEqual(r["recommended_price"], 7600)

    def test_decrease_is_based_on_product_price_and_capped(self):
        r = self.run_analysis(current_price=11000, own_ozon_card_price=9500)
        self.assertEqual(r["recommended_price"], 10450)
        self.assertEqual(r["change_pct"], -5.0)

    def test_increase_uses_product_price_and_is_capped(self):
        r = self.run_analysis(own_stock=5, sales_7d=12)
        self.assertEqual(r["action"], "increase")
        self.assertEqual(r["recommended_price"], 9765)
        self.assertEqual(r["change_pct"], 5.0)

    def test_top_four_and_strong_sales_holds(self):
        r = self.run_analysis(own_ozon_card_price=9100, sales_7d=12)
        self.assertEqual(r["competitor_rank"], 2)
        self.assertEqual(r["action"], "hold")

    def test_zero_and_negative_competitor_stock_are_excluded(self):
        r = self.run_analysis()
        self.assertEqual(r["eligible_competitor_count"], 4)
        self.assertEqual(r["fourth_cheapest_competitor_price"], 9400)

    def test_unknown_stock_is_kept_with_warning(self):
        rows = [dict(x) for x in self.rows[:3]] + [{"id": "x", "seller": "X", "ozon_card_price": 9450}]
        r = self.run_analysis(competitor_rows=rows)
        self.assertEqual(r["eligible_competitor_count"], 4)
        self.assertTrue(any("Stock is unknown" in x for x in r["warnings"]))

    def test_nan_price_is_not_counted(self):
        rows = self.rows[:3] + [{"id": "nan", "seller": "NaN", "ozon_card_price": float("nan"), "balance": 1}]
        r = self.run_analysis(competitor_rows=rows)
        self.assertEqual(r["eligible_competitor_count"], 3)
        self.assertTrue(any("Fewer than four" in warning for warning in r["warnings"]))

    def test_fewer_than_four_prices_does_not_invent_threshold(self):
        r = self.run_analysis(competitor_rows=self.rows[:2])
        self.assertIsNone(r["fourth_cheapest_competitor_price"])
        self.assertEqual(r["action"], "hold")
        self.assertTrue(any("Fewer than four" in warning for warning in r["warnings"]))

    def test_duplicate_seller_card_is_removed_but_distinct_missing_ids_are_kept(self):
        rows = self.rows[:4] + [dict(self.rows[0]),
            {"seller": "Same", "ozon_card_price": 9100, "balance": 1},
            {"seller": "Same", "ozon_card_price": 9150, "balance": 2}]
        r = self.run_analysis(competitor_rows=rows)
        self.assertEqual(r["eligible_competitor_count"], 6)

    def test_our_other_cards_are_not_counted_as_competitors(self):
        rows = self.rows + [{"id": "ours2", "seller": "20BAR", "ozon_card_price": 1000, "balance": 20}]
        r = self.run_analysis(competitor_rows=rows)
        self.assertEqual(r["eligible_competitor_count"], 4)

    def test_missing_data_holds(self):
        r = self.run_analysis(current_price=None)
        self.assertEqual(r["action"], "hold")
        self.assertIsNone(r["recommended_price"])

    def test_zero_own_stock_holds(self):
        r = self.run_analysis(own_stock=0, sales_7d=12)
        self.assertEqual(r["action"], "hold")
        self.assertEqual(r["recommended_price"], 9300)

    def test_zero_stock_is_valid_and_not_reported_as_missing(self):
        r = self.run_analysis(own_stock=0, sales_7d=12)
        self.assertNotIn("Product.quantity is missing.", r["blockers"])
        self.assertEqual(r["own_stock"], 0)

    def test_low_stock_strong_sales_can_support_increase_with_fewer_than_four_competitors(self):
        r = self.run_analysis(own_stock=5, sales_7d=12, competitor_rows=self.rows[:2])
        self.assertEqual(r["action"], "increase")
        self.assertEqual(r["recommended_price"], 9765)
        self.assertTrue(any("Fewer than four" in warning for warning in r["warnings"]))

    def test_all_changes_within_five_percent(self):
        for p in (1, 100, 8000, 9300, 11000, 15000):
            for overrides in ({"own_stock": 5, "sales_7d": 12}, {"own_ozon_card_price": 9900}):
                r = self.run_analysis(current_price=p, **overrides)
                if r["recommended_price"] is not None:
                    self.assertLessEqual(abs(r["change_pct"]), 5.0)


if __name__ == "__main__":
    unittest.main()
