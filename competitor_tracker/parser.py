"""Conservative Ozon product-page parser.

Uses a normal Playwright Chromium session. It does not configure stealth,
proxies, challenge solving, or access-control circumvention. If Ozon blocks
or limits the request, the caller should stop and try again later.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse


class ParserError(RuntimeError):
    pass


@dataclass(frozen=True)
class ParsedCompetitorProduct:
    sku: str
    url: str
    title: str
    current_price: Decimal | None
    card_price: Decimal | None
    original_price: Decimal | None
    is_in_stock: bool | None
    stock_count: int | None
    collected_at: str

    def as_storage_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("current_price", "card_price", "original_price"):
            value = data[key]
            data[key] = str(value) if value is not None else None
        return data


def _price(value: Any) -> Decimal | None:
    if value is None:
        return None
    raw = re.sub(r"[^0-9.,]", "", str(value)).replace(" ", "")
    if not raw:
        return None
    # Ozon prices are normally integer rubles; tolerate decimal JSON values.
    raw = raw.replace(",", ".")
    try:
        parsed = Decimal(raw)
        return parsed if parsed > 0 else None
    except InvalidOperation:
        digits = re.sub(r"\D", "", raw)
        return Decimal(digits) if digits else None


def _sku_from_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {"ozon.ru", "www.ozon.ru"}:
        raise ParserError("Please enter a product URL from ozon.ru.")
    match = re.search(r"/product/[^/?#]*?-?(\d{5,})(?:/|$)", parsed.path)
    if not match:
        match = re.search(r"/product/(\d+)(?:/|$)", parsed.path)
    if not match:
        raise ParserError("Could not identify the Ozon product SKU in this URL.")
    return match.group(1)


def parse_product_url(url: str, timeout_ms: int = 30000) -> ParsedCompetitorProduct:
    """Read visible product-page data once; no retries or anti-blocking logic."""
    sku = _sku_from_url(url)
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise ParserError("Playwright is not installed. Install the project requirements first.") from exc

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(locale="ru-RU")
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            title_raw = page.title()
            body = page.locator("body").inner_text(timeout=10000)
            html = page.content()
            browser.close()
    except PlaywrightTimeoutError as exc:
        raise ParserError("Ozon did not load the product page in time. No bypass will be attempted.") from exc
    except Exception as exc:
        raise ParserError(f"Could not read the Ozon product page: {exc}") from exc

    lowered = body.lower()
    if any(term in lowered for term in ("captcha", "проверка безопасности", "доступ ограничен", "access denied")):
        raise ParserError("Ozon displayed an access or verification page. The test stopped without attempting to bypass it.")

    title = re.sub(r"\s*[-–|]\s*(купить.*|ozon.*)$", "", title_raw, flags=re.I).strip() or title_raw
    current = card = original = None

    # Read structured product data when Ozon exposes it.
    for match in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.I | re.S):
        try:
            obj = json.loads(match.group(1).strip())
            candidates = obj if isinstance(obj, list) else [obj]
            for item in candidates:
                offers = item.get("offers", {}) if isinstance(item, dict) else {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                if isinstance(offers, dict):
                    current = current or _price(offers.get("price"))
        except Exception:
            continue

    # Read Ozon's exposed price-state payload if present.
    try:
        raw_state = page_state = None
        # Keep extraction within the page DOM; no hidden API calls.
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(locale="ru-RU")
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            raw_state = page.locator('[id*="state-webPrice"]').first.get_attribute("data-state", timeout=3000)
            browser.close()
        if raw_state:
            state = json.loads(raw_state)
            card = _price(state.get("cardPrice"))
            current = _price(state.get("price")) or current
            original = _price(state.get("originalPrice") or state.get("oldPrice"))
    except Exception:
        pass

    if current is None:
        amounts = [_price(x) for x in re.findall(r"([\d\s.,]+)\s*₽", body)]
        amounts = [x for x in amounts if x is not None]
        if amounts:
            current = amounts[0]

    if current is None:
        raise ParserError("The product page loaded, but a reliable current price was not found.")

    out_of_stock = any(text in lowered for text in ("этот товар закончился", "товар закончился", "узнать о поступлении"))
    stock_match = re.search(r"Осталось\s+(?:всего\s+)?(\d+)\s*(?:шт|штук)", body, re.I)
    stock_count = int(stock_match.group(1)) if stock_match else (0 if out_of_stock else None)
    in_stock = False if out_of_stock else (True if stock_count is not None or current is not None else None)

    return ParsedCompetitorProduct(
        sku=sku, url=url, title=title[:500], current_price=current,
        card_price=card, original_price=original, is_in_stock=in_stock,
        stock_count=stock_count, collected_at=datetime.now(timezone.utc).isoformat(),
    )
