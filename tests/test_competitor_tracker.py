from __future__ import annotations

import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from competitor_tracker.parser import (
    ParsedCompetitorProduct,
    ParserError,
    _extract_prices,
    _parse_price,
    _validated_ozon_url,
)
from competitor_tracker import storage


class OzonUrlValidationTests(unittest.TestCase):
    def test_extracts_sku_from_slug_url(self) -> None:
        canonical, sku = _validated_ozon_url(
            "https://www.ozon.ru/product/example-product-2345244489/?from=share"
        )
        self.assertEqual(sku, "2345244489")
        self.assertEqual(canonical, "https://www.ozon.ru/product/2345244489/")

    def test_accepts_short_official_host(self) -> None:
        _, sku = _validated_ozon_url("https://ozon.ru/product/2345244489/")
        self.assertEqual(sku, "2345244489")

    def test_rejects_non_https(self) -> None:
        with self.assertRaises(ParserError):
            _validated_ozon_url("http://www.ozon.ru/product/2345244489/")

    def test_rejects_lookalike_host(self) -> None:
        with self.assertRaises(ParserError):
            _validated_ozon_url("https://ozon.ru.example.com/product/2345244489/")

    def test_rejects_userinfo_and_custom_port(self) -> None:
        with self.assertRaises(ParserError):
            _validated_ozon_url("https://user@www.ozon.ru/product/2345244489/")
        with self.assertRaises(ParserError):
            _validated_ozon_url("https://www.ozon.ru:8443/product/2345244489/")

    def test_rejects_non_product_path(self) -> None:
        with self.assertRaises(ParserError):
            _validated_ozon_url("https://www.ozon.ru/search/?text=2345244489")


class PriceExtractionTests(unittest.TestCase):
    def test_russian_and_international_price_formats(self) -> None:
        cases = {
            "1 234,50 ₽": Decimal("1234.50"),
            "12 345 ₽": Decimal("12345"),
            "1.234,56": Decimal("1234.56"),
            "1,234.56": Decimal("1234.56"),
            "1234.5": Decimal("1234.5"),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(_parse_price(raw), expected)

    def test_rejects_empty_zero_and_invalid_values(self) -> None:
        for raw in (None, "", "0 ₽", "not a price"):
            with self.subTest(raw=raw):
                self.assertIsNone(_parse_price(raw))

    def test_page_state_has_priority_over_jsonld_and_body(self) -> None:
        html = (
            '<script type="application/ld+json">'
            '{"@type":"Product","offers":{"price":"999"}}'
            "</script>"
        )
        state = '{"price":"1200","cardPrice":"1100","oldPrice":"1500"}'
        current, card, original = _extract_prices(
            html, state, "Displayed amount: 888 ₽"
        )
        self.assertEqual(current, Decimal("1200"))
        self.assertEqual(card, Decimal("1100"))
        self.assertEqual(original, Decimal("1500"))

    def test_jsonld_price_fallback(self) -> None:
        html = (
            '<script type="application/ld+json">'
            '{"@type":"Product","offers":{"price":"1 234.50"}}'
            "</script>"
        )
        current, card, original = _extract_prices(html, None, "No visible price")
        self.assertEqual(current, Decimal("1234.50"))
        self.assertIsNone(card)
        self.assertIsNone(original)

    def test_visible_price_fallback(self) -> None:
        current, _, _ = _extract_prices("", None, "Price 2 345 ₽")
        self.assertEqual(current, Decimal("2345"))


class LocalStorageTests(unittest.TestCase):
    def test_save_and_read_snapshot_locally(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.dict(os.environ, {"LOCALAPPDATA": temp_dir}):
                storage.initialize()
                product = ParsedCompetitorProduct(
                    sku="2345244489",
                    url="https://www.ozon.ru/product/2345244489/",
                    title="Test product",
                    current_price=Decimal("1234.50"),
                    card_price=Decimal("1100"),
                    original_price=None,
                    is_in_stock=True,
                    stock_count=None,
                    collected_at="2026-12-08T12:00:00+00:00",
                )
                storage.save_snapshot(product)

                products = storage.list_products()
                history = storage.list_history("2345244489")

                self.assertEqual(len(products), 1)
                self.assertEqual(products[0]["sku"], "2345244489")
                self.assertEqual(products[0]["current_price"], "1234.50")
                self.assertEqual(len(history), 1)
                self.assertEqual(history[0]["card_price"], "1100")

                db_file = Path(temp_dir) / "20BAR" / "OzonSalesMonitor" / "competitor_tracker_test.sqlite3"
                self.assertTrue(db_file.exists())


if __name__ == "__main__":
    unittest.main()
