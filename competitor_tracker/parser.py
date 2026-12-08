"""Conservative public Ozon product-page parser.

No proxy support, stealth plugins, CAPTCHA solving, login, persistent browser
profile, downloads, or access-control bypass. Browser resources are always
closed, and redirects outside the official Ozon hosts are rejected.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit


ALLOWED_HOSTS = {"ozon.ru", "www.ozon.ru"}
DEFAULT_TIMEOUT_MS = 25_000


class ParserError(RuntimeError):
    """Expected parser failure that is safe to show in the app."""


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


def _validated_ozon_url(url: str) -> tuple[str, str]:
    """Return a canonical product URL and SKU; reject non-Ozon destinations."""
    try:
        parsed = urlsplit(str(url).strip())
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ParserError("The product URL is malformed.") from exc

    if parsed.scheme.lower() != "https":
        raise ParserError("Please use an HTTPS Ozon product URL.")
    if hostname not in ALLOWED_HOSTS or parsed.username or parsed.password:
        raise ParserError("Only official ozon.ru product URLs are accepted.")
    if port not in (None, 443):
        raise ParserError("Custom URL ports are not accepted.")
    if not parsed.path.startswith("/product/"):
        raise ParserError("Please enter an Ozon product-card URL.")

    last_segment = parsed.path.rstrip("/").split("/")[-1]
    match = re.search(r"(\d{5,16})$", last_segment)
    if not match:
        raise ParserError("Could not identify the Ozon product SKU in this URL.")

    sku = match.group(1)
    return f"https://www.ozon.ru/product/{sku}/", sku


def _parse_price(value: Any) -> Decimal | None:
    """Parse common Russian and international price formats without guessing."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            number = Decimal(str(value))
            return number if number > 0 else None
        except InvalidOperation:
            return None

    raw = str(value).replace("\u00a0", "").replace(" ", "").strip()
    raw = re.sub(r"[^0-9,.-]", "", raw)
    if not raw or raw in {".", ",", "-", "-.", "-,"}:
        return None

    if "," in raw and "." in raw:
        decimal_separator = "," if raw.rfind(",") > raw.rfind(".") else "."
        thousands_separator = "." if decimal_separator == "," else ","
        raw = raw.replace(thousands_separator, "")
        raw = raw.replace(decimal_separator, ".")
    elif "," in raw:
        left, right = raw.rsplit(",", 1)
        raw = left + ("." + right if len(right) in (1, 2) else right)
    elif "." in raw:
        left, right = raw.rsplit(".", 1)
        raw = left + ("." + right if len(right) in (1, 2) else right)

    try:
        number = Decimal(raw)
        return number if number > 0 else None
    except InvalidOperation:
        return None


def _jsonld_price(html: str) -> Decimal | None:
    pattern = r'<script[^>]*type=["\\']application/ld\+json["\\'][^>]*>(.*?)</script>'
    for raw_json in re.findall(pattern, html or "", flags=re.IGNORECASE | re.DOTALL):
        try:
            payload = json.loads(raw_json.strip())
        except (TypeError, ValueError):
            continue

        pending = payload if isinstance(payload, list) else [payload]
        while pending:
            item = pending.pop(0)
            if isinstance(item, list):
                pending[0:0] = item
                continue
            if not isinstance(item, dict):
                continue

            offers = item.get("offers")
            offer_items = offers if isinstance(offers, list) else [offers]
            for offer in offer_items:
                if isinstance(offer, dict):
                    price = _parse_price(offer.get("price"))
                    if price is not None:
                        return price

            graph = item.get("@graph")
            if isinstance(graph, list):
                pending[0:0] = graph
    return None


def _extract_prices(
    html: str, state_raw: str | None, body_text: str
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    """Extract current, Ozon Card, and original prices from page data."""
    current = card = original = None

    if state_raw:
        try:
            state = json.loads(state_raw)
            if isinstance(state, dict):
                card = _parse_price(state.get("cardPrice"))
                current = _parse_price(state.get("price"))
                original = _parse_price(
                    state.get("originalPrice") or state.get("oldPrice")
                )
        except (TypeError, ValueError):
            pass

    current = current or _jsonld_price(html)
    if current is None:
        amounts = re.findall(r"([\d\s\u00a0,.]+)\s*₽", body_text or "")
        for amount in amounts:
            current = _parse_price(amount)
            if current is not None:
                break

    return current, card, original


def parse_product_url(
    url: str, timeout_ms: int = DEFAULT_TIMEOUT_MS
) -> ParsedCompetitorProduct:
    """Read one public product page; stop on verification or access restrictions."""
    canonical_url, sku = _validated_ozon_url(url)
    if not isinstance(timeout_ms, int) or timeout_ms < 1_000 or timeout_ms > 60_000:
        raise ParserError("Timeout must be between 1 and 60 seconds.")

    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise ParserError(
            "Playwright is not installed. The browser component must be installed first."
        ) from exc

    browser = None
    context = None
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                locale="ru-RU",
                accept_downloads=False,
                ignore_https_errors=False,
            )
            page = context.new_page()
            page.goto(
                canonical_url,
                wait_until="domcontentloaded",
                timeout=timeout_ms,
            )

            # Ozon may redirect; never continue parsing a different host.
            final_parts = urlsplit(page.url)
            if (
                final_parts.scheme.lower() != "https"
                or (final_parts.hostname or "").lower() not in ALLOWED_HOSTS
            ):
                raise ParserError("Ozon redirected to a non-Ozon address; parsing stopped.")

            title_raw = page.title()
            body_text = page.locator("body").inner_text(timeout=10_000)
            html = page.content()
            state_raw = None
            try:
                state_raw = page.locator(
                    '[id*="state-webPrice"]'
                ).first.get_attribute("data-state", timeout=2_000)
            except Exception:
                # The page can legitimately omit this optional widget.
                state_raw = None

            lowered = body_text.lower()
            if any(
                marker in lowered
                for marker in (
                    "captcha",
                    "проверка безопасности",
                    "доступ ограничен",
                    "access denied",
                )
            ):
                raise ParserError(
                    "Ozon displayed a verification or access-restriction page. "
                    "The parser stopped without attempting a bypass."
                )

            out_of_stock = any(
                marker in lowered
                for marker in (
                    "этот товар закончился",
                    "товар закончился",
                    "узнать о поступлении",
                )
            )
            current, card, original = _extract_prices(html, state_raw, body_text)
            if current is None and not out_of_stock:
                raise ParserError(
                    "The page loaded, but a reliable current price was not found."
                )

            stock_match = re.search(
                r"Осталось\s+(?:всего\s+)?(\d+)\s*(?:шт|штук)",
                body_text,
                flags=re.IGNORECASE,
            )
            stock_count = int(stock_match.group(1)) if stock_match else (
                0 if out_of_stock else None
            )
            if out_of_stock:
                in_stock: bool | None = False
            elif re.search(r"в корзину|добавить в корзину", lowered):
                in_stock = True
            else:
                in_stock = None

            title = re.sub(
                r"\s*[-–|]\s*(купить.*|ozon.*)$",
                "",
                title_raw or "",
                flags=re.IGNORECASE,
            ).strip()

            return ParsedCompetitorProduct(
                sku=sku,
                url=canonical_url,
                title=(title or title_raw or f"Ozon SKU {sku}")[:500],
                current_price=current,
                card_price=card,
                original_price=original,
                is_in_stock=in_stock,
                stock_count=stock_count,
                collected_at=datetime.now(timezone.utc).isoformat(),
            )
    except ParserError:
        raise
    except PlaywrightTimeoutError as exc:
        raise ParserError(
            "Ozon did not load the product page in time. No bypass will be attempted."
        ) from exc
    except Exception as exc:
        raise ParserError(f"Could not read the Ozon product page: {exc}") from exc
    finally:
        if context is not None:
            try:
                context.close()
            except Exception:
                pass
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
