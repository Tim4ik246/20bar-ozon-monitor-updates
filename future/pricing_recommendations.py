"""Read-only pricing analysis that produces text suggestions only.

No database writes, local database, marketplace API calls, or price changes.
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
    stock: float | None
    suggestion_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["blockers"] = list(self.blockers)
        return result


def _positive_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _normalise_listing(row: dict[str, Any]) -> dict[str, Any] | None:
    price = _positive_number(row.get("ozon_card_price"))
    if price is None:
        return None
    stock = _number(row.get("balance"))
    # Missing stock is unknown; explicit zero stock is unavailable.
    if stock == 0:
        return None
    return {
        "price": price,
        "seller": str(row.get("seller") or "").strip(),
        "card_id": str(row.get("id") or "").strip(),
    }


def analyze_product(
    *,
    product_id: str,
    current_price: Any,
    own_stock: Any,
    sales_30d: Any,
    sales_7d: Any,
    competitor_rows: Iterable[dict[str, Any]],
) -> PricingRecommendation:
    """Recommend a text-only price move, always within ±5% of Product.price.

    current_price must be Product.price. Competitor rows are ranked by
    ozon_card_price. The caller supplies all relevant listings, including
    20BAR listings where available.
    """
    current = _positive_number(current_price)
    stock = _number(own_stock)
    sold30 = _number(sales_30d)
    sold7 = _number(sales_7d)

    listings: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for raw in competitor_rows:
        listing = _normalise_listing(dict(raw))
        if listing is None:
            continue
        key = (listing["seller"].casefold(), listing["card_id"])
        if key in seen:
            continue
        seen.add(key)
        listings.append(listing)

    listings.sort(key=lambda item: item["price"])
    prices = [item["price"] for item in listings]

    rank = None
    fourth = None
    if current is not None:
        # Rank our Product.price against individual observed listing card prices.
        rank = 1 + sum(price < current for price in prices)
        if len(prices) >= TARGET_RANK:
            fourth = prices[TARGET_RANK - 1]
        elif prices:
            fourth = prices[-1]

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
        elif rank is not None and rank > TARGET_RANK and strong_sales:
            action = "increase"
            recommended = round(current * 1.05, 2)
            reason = (
                "Sales are strong and our price is already outside the top four; "
                "test a cautious increase only if maintaining margin is the priority."
            )
            confidence = 60
        else:
            action = "hold"
            recommended = current
            reason = "Current market position and sales do not provide a strong reason to change the price."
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
        stock=stock,
        suggestion_text=suggestion_text,
    )
