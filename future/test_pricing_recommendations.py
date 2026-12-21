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

    def test_out_of_stock_offer_is_excluded(self):
        result = analyze_product(
            product_id="Z1", current_price=9500, own_stock=20,
            sales_30d=30, sales_7d=8, competitor_rows=self.rows,
            minimum_profitable_price=8500, minimum_price_is_verified=True,
        )
        self.assertEqual(result.eligible_competitor_count, 4)
        self.assertEqual(result.fourth_cheapest_price, 9400)

    def test_reduction_is_blocked_without_verified_profit_floor(self):
        result = analyze_product(
            product_id="Z1", current_price=11000, own_stock=20,
            sales_30d=30, sales_7d=2, competitor_rows=self.rows,
        )
        self.assertEqual(result.action, "review_required")
        self.assertIsNone(result.recommended_price)
        self.assertTrue(any("verified minimum profitable price" in item for item in result.blockers))

    def test_change_never_exceeds_five_percent(self):
        result = analyze_product(
            product_id="Z1", current_price=10000, own_stock=5,
            sales_30d=40, sales_7d=12, competitor_rows=self.rows,
        )
        self.assertEqual(result.action, "increase")
        self.assertLessEqual(abs(result.change_pct), 5.0)
        self.assertEqual(result.recommended_price, 10500)

    def test_strong_sales_and_top_four_means_hold(self):
        result = analyze_product(
            product_id="Z1", current_price=9100, own_stock=25,
            sales_30d=40, sales_7d=12, competitor_rows=self.rows,
        )
        self.assertEqual(result.action, "hold")
        self.assertEqual(result.recommended_price, 9100)




if __name__ == "__main__":
    unittest.main()
