"""Read-only pricing analysis that produces human-reviewed text suggestions only.

This module deliberately has no database, filesystem, or marketplace integration.
It cannot apply a recommendation or change any price.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable

MAX_CHANGE_PCT = 5.0
TARGET_RANK = 4
LOW_STOCK_THRESHOLD = 10
STRONG_WEEKLY_SALES = 7


@dataclass(frozen=True)
class PricingRecommendation:
    product_id: str
    current_price: float | None
    recommended_price: float | None
    change_pct: float | None
    action: str
    confidence: int
    reason: str
    blockers: tuple[str, ...]
    competitor_rank: int | None
    eligible_competitor_count: int
    fourth_cheapest_price: float | None
    sales_30d: float | None
    sales_7d: float | None
    stock: float | None
    suggestion_text: str

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["blockers"] = list(self.blockers)
        return result


def _number(value: Any, *, allow_zero: bool = True) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number < 0 or (not allow_zero and number == 0):
        return None
    return number


def _normalise_listing(row: dict[str, Any]) -> dict[str, Any] | None:
    price = _number(row.get("ozon_card_price"), allow_zero=False)
    if price is None:
        return None
    stock = _number(row.get("balance"))
    # Missing stock is unknown (not zero); explicit zero means unavailable.
    if stock == 0:
        return None
    seller = str(row.get("seller") or "").strip()
    card_id = str(row.get("id") or "").strip()
    return {"price": price, "seller": seller, "card_id": card_id}


def _deduplicate_listings(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen_ids: set[tuple[str, str]] = set()
    for raw in rows:
        listing = _normalise_listing(dict(raw))
        if listing is None:
            continue
        # Only deduplicate when a stable listing ID exists. Seller-only keys
        # would incorrectly collapse distinct offers with missing IDs.
        if listing["card_id"]:
            key = (listing["seller"].casefold(), listing["card_id"])
            if key in seen_ids:
                continue
            seen_ids.add(key)
        result.append(listing)
    return result


def analyze_product(
    *,
    product_id: str,
    current_price: Any,
    own_stock: Any,
    sales_30d: Any,
    sales_7d: Any,
    competitor_rows: Iterable[dict[str, Any]],
) -> PricingRecommendation:
    """Create a bounded suggestion using Product.price and Ozon card prices.

    current_price is Product.price. competitor_rows contains observed
    marketplace listings ranked by ozon_card_price. Include 20BAR listings
    when present in the supplied rows; do not synthesize one here.
    """
    current = _number(current_price, allow_zero=False)
    stock = _number(own_stock)
    sold30 = _number(sales_30d)
    sold7 = _number(sales_7d)

    listings = _deduplicate_listings(competitor_rows)
    prices = sorted(item["price"] for item in listings)

    rank = None
    fourth = prices[TARGET_RANK - 1] if len(prices) >= TARGET_RANK else None
    if current is not None:
        rank = 1 + sum(price < current for price in prices)

    blockers: list[str] = []
    if current is None:
        blockers.append("Current Product.price is missing or invalid.")
    if stock is None:
        blockers.append("Own stock quantity is missing.")
    if sold30 is None or sold7 is None:
        blockers.append("Sales history is incomplete.")
    if not listings:
        blockers.append("No valid in-stock listing prices are available.")

    action = "hold"
    recommended = current
    change = 0.0 if current is not None else None
    confidence = 45
    reason = "Not enough verified evidence for a price suggestion."

    if not blockers and current is not None:
        strong_sales = sold7 >= STRONG_WEEKLY_SALES
        if stock < LOW_STOCK_THRESHOLD and strong_sales:
            action = "increase"
            recommended = round(current * 1.05, 2)
            reason = "Weekly sales are strong while own stock is below 10 units; consider an increase."
            confidence = 68
        elif rank is not None and rank <= TARGET_RANK and strong_sales:
            action = "hold"
            recommended = current
            reason = "Our offer is already in the top four and weekly sales are strong; keep the price."
            confidence = 78
        elif fourth is not None and current > fourth:
            action = "decrease"
            recommended = round(current * 0.95, 2)
            reason = (
                "Our current price is above the fourth-cheapest in-stock listing; "
                "a decrease of 5% is suggested for review."
            )
            confidence = 70
        else:
            action = "hold"
            recommended = current
            reason = (
                "The available market position and sales/stock context do not "
                "provide a strong reason to change the price."
            )
            confidence = 62

        change = round((recommended / current - 1) * 100, 4)

    if current is not None and recommended is not None:
        actual_change = (recommended / current - 1) * 100
        if abs(actual_change) > MAX_CHANGE_PCT + 1e-9:
            raise ValueError("Recommendation exceeded the strict ±5% price-change limit.")

    suggestion_text = (
        f"{action.upper()}: {reason} "
        + (f"Current Product.price: {current:.2f} ₽. " if current is not None else "")
        + (
            f"Suggested price: {recommended:.2f} ₽ ({change:+.2f}%)."
            if recommended is not None and change is not None
            else "No price amount can be suggested because required data is missing."
        )
    )

    return PricingRecommendation(
        product_id=str(product_id),
        current_price=current,
        recommended_price=recommended,
        change_pct=change,
        action=action,
        confidence=confidence,
        reason=reason,
        blockers=tuple(blockers),
        competitor_rank=rank,
        eligible_competitor_count=len(listings),
        fourth_cheapest_price=fourth,
        sales_30d=sold30,
        sales_7d=sold7,
        stock=stock,
        suggestion_text=suggestion_text,
    )
