"""Runtime test for the in-app local competitor tracker SQLite helpers."""
from __future__ import annotations

import ast
import os
import re
import sqlite3
import sys
import tempfile
import urllib.parse
import zipfile
from datetime import datetime
from pathlib import Path


def clean_price(value):
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def build_ozon_product_url(sku: str) -> str:
    return f"https://www.ozon.ru/product/{sku}/"


def main() -> None:
    archive_path = Path(sys.argv[1])
    with zipfile.ZipFile(archive_path) as archive:
        source = archive.read("app.py").decode("utf-8")

    tree = ast.parse(source, filename="app.py")
    required = {
        "_ct_database_path",
        "_ct_connect",
        "_ct_initialize",
        "_ct_normalize_sku",
        "_ct_save_observation",
        "_ct_list_products",
        "_ct_list_history",
    }
    functions = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in required
    ]
    found = {node.name for node in functions}
    assert found == required, f"Missing tracker helpers: {sorted(required - found)}"

    namespace = {
        "os": os,
        "sqlite3": sqlite3,
        "re": re,
        "urllib": urllib,
        "datetime": datetime,
        "_clean_price_number": clean_price,
        "build_ozon_product_url": build_ozon_product_url,
    }
    module = ast.Module(body=functions, type_ignores=[])
    exec(compile(module, "tracker_helpers.py", "exec"), namespace)

    with tempfile.TemporaryDirectory() as temp_dir:
        os.environ["LOCALAPPDATA"] = temp_dir
        namespace["_ct_initialize"]()

        normalize = namespace["_ct_normalize_sku"]
        assert normalize("123456789") == "123456789"
        assert normalize("https://www.ozon.ru/product/test-name-123456789/") == "123456789"
        assert normalize("https://example.com/product/123456789/") is None
        assert normalize("http://www.ozon.ru/product/123456789/") is None

        save = namespace["_ct_save_observation"]
        sample = {
            "ozon_sku": "123456789",
            "live_status": "ok",
            "title": "Test product",
            "current_price": 1299.0,
            "ozon_card_price": 1199.0,
            "old_price": 1599.0,
            "availability": "in_stock",
        }
        assert save(sample) is True
        assert save({
            "ozon_sku": "123456789",
            "live_status": "blocked",
            "current_price": 999.0,
        }) is False
        assert save({
            "ozon_sku": "987654321",
            "live_status": "ok",
            "current_price": None,
            "ozon_card_price": None,
            "old_price": 1999.0,
        }) is False

        products = namespace["_ct_list_products"]()
        assert len(products) == 1
        assert products[0]["sku"] == "123456789"
        assert products[0]["current_price"] == 1299.0
        assert products[0]["card_price"] == 1199.0

        history = namespace["_ct_list_history"]("123456789")
        assert len(history) == 1
        assert history[0]["current_price"] == 1299.0
        assert history[0]["card_price"] == 1199.0

    print("Competitor Tracker SQLite runtime checks passed.")


if __name__ == "__main__":
    main()
