from __future__ import annotations

import unittest

from pricing_recommendations import analyze_product


class PricingRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"id": "a", "seller": "Competitor A", "ozon_card_price": 9000, "balance": 4},
            {"id": "b", "seller": "Competitor B", "ozon_card_price": 9200, "balance": 2},
            {"id": "c", "seller": "Competitor C", "ozon_card_price": 9300, "balance": 1},
            {"id": "d", "seller": "Competitor D", "ozon_card_price": 9400, "balance": 9},
            {"id": "e", "seller": "Out of stock", "ozon_card_price": 1000, "balance": 0},
        ]

    def analyze(self, **overrides):
        args = dict(
            product_id="Z1", current_price=9500, own_stock=20,
            sales_30d=30, sales_7d=2, competitor_rows=self.rows,
        )
        args.update(overrides)
        return analyze_product(**args)

    def test_out_of_stock_offer_is_excluded_and_card_price_sets_threshold(self):
        result = self.analyze()
        self.assertEqual(result.eligible_competitor_count, 4)
        self.assertEqual(result.fourth_cheapest_price, 9400)
        self.assertEqual(result.competitor_rank, 5)

    def test_decrease_is_allowed_without_profit_floor(self):
        result = self.analyze(current_price=11000)
        self.assertEqual(result.action, "decrease")
        self.assertEqual(result.recommended_price, 10450)
        self.assertEqual(result.change_pct, -5.0)
        self.assertFalse(result.blockers)

    def test_increase_is_capped_at_five_percent(self):
        result = self.analyze(own_stock=5, sales_7d=12)
        self.assertEqual(result.action, "increase")
        self.assertEqual(result.recommended_price, 9975)
        self.assertEqual(result.change_pct, 5.0)

    def test_strong_sales_and_top_four_means_hold(self):
        result = self.analyze(current_price=9100, sales_7d=12)
        self.assertEqual(result.action, "hold")
        self.assertEqual(result.recommended_price, 9100)

    def test_missing_current_price_never_invents_suggested_price(self):
        result = self.analyze(current_price=None)
        self.assertEqual(result.action, "hold")
        self.assertIsNone(result.recommended_price)
        self.assertTrue(result.blockers)

    def test_fewer_than_four_listings_do_not_create_fake_fourth_price(self):
        result = self.analyze(competitor_rows=self.rows[:2], current_price=11000)
        self.assertIsNone(result.fourth_cheapest_price)
        self.assertEqual(result.action, "hold")

    def test_distinct_rows_without_ids_are_not_collapsed(self):
        rows = [
            {"seller": "Same seller", "ozon_card_price": 9000, "balance": 1},
            {"seller": "Same seller", "ozon_card_price": 9100, "balance": 2},
        ]
        result = self.analyze(competitor_rows=rows)
        self.assertEqual(result.eligible_competitor_count, 2)

    def test_invalid_and_zero_stock_prices_are_excluded(self):
        rows = [
            {"id": "zero", "ozon_card_price": 100, "balance": 0},
            {"id": "bad", "ozon_card_price": "unknown", "balance": 5},
            {"id": "negative", "ozon_card_price": -1, "balance": 5},
        ]
        result = self.analyze(competitor_rows=rows)
        self.assertEqual(result.eligible_competitor_count, 0)
        self.assertIsNone(result.fourth_cheapest_price)

    def test_all_recommendations_stay_within_five_percent(self):
        for price in (8000, 9500, 11000, 15000):
            result = self.analyze(current_price=price, sales_7d=12, own_stock=5)
            if result.current_price and result.recommended_price:
                self.assertLessEqual(abs(result.change_pct), 5.0)

    def test_serialized_blockers_are_json_friendly(self):
        result = self.analyze(current_price=None)
        self.assertIsInstance(result.to_dict()["blockers"], list)


if __name__ == "__main__":
    unittest.main()
