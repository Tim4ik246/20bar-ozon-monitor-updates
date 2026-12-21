"""Conservative, read-only pricing analysis and local recommendation workflow for 20BAR.

This module never writes to the operational MySQL database. Persistent workflow
records are stored in a separate local SQLite database supplied by the caller.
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
    estimated_profit_change: float | None = None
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
    if number <= 0:
        return None
    return number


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
    # MPStats stock is only an availability filter. Never use its quantity
    # as a demand or sell-through signal.
    if stock is not None and stock <= 0:
        return None
    seller = str(row.get("seller") or "").strip()
    card_id = str(row.get("id") or "").strip()
    return {"price": price, "seller": seller, "card_id": card_id, "stock": stock}


def analyze_product(
    *,
    product_id: str,
    current_price: Any,
    own_stock: Any,
    sales_30d: Any,
    sales_7d: Any,
    competitor_rows: Iterable[dict[str, Any]],
    minimum_profitable_price: Any = None,
    minimum_price_is_verified: bool = False,
) -> PricingRecommendation:
    """Create one conservative recommendation; never guess a profitability floor."""
    current = _positive_number(current_price)
    stock = _number(own_stock)
    sold30 = _number(sales_30d)
    sold7 = _number(sales_7d)
    listings = []
    seen = set()
    for raw in competitor_rows:
        row = _normalise_listing(dict(raw))
        if row is None:
            continue
        key = (row["seller"].casefold(), row["card_id"])
        if key in seen:
            continue
        seen.add(key)
        listings.append(row)

    listings.sort(key=lambda item: item["price"])
    eligible_prices = [item["price"] for item in listings]
    rank = None
    fourth = None
    if current is not None:
        # Individual offers count, including every 20BAR listing. The own
        # product price is inserted as one offer for ranking.
        all_prices = sorted(eligible_prices + [current])
        rank = all_prices.index(current) + 1
        if len(eligible_prices) >= TARGET_RANK:
            fourth = eligible_prices[TARGET_RANK - 1]
        elif eligible_prices:
            fourth = eligible_prices[-1]

    blockers: list[str] = []
    action = "hold"
    recommended = current
    change = 0.0
    confidence = 45
    reason = "Not enough verified evidence for a safe price change."

    if current is None:
        blockers.append("Current 20BAR price is missing or invalid.")
    if stock is None:
        blockers.append("Own stock quantity is missing.")
    if sold30 is None or sold7 is None:
        blockers.append("Sales history is incomplete.")
    if not listings:
        blockers.append("No in-stock MPStats listings with a valid ozon_card_price.")
    floor = _positive_number(minimum_profitable_price)
    floor_verified = bool(minimum_price_is_verified and floor is not None)

    if not blockers:
        strong_sales = sold7 >= STRONG_WEEKLY_SALES
        if stock < LOW_STOCK_THRESHOLD and strong_sales:
            action = "increase"
            recommended = round(current * (1 + MAX_CHANGE_PCT / 100), 2)
            change = round((recommended / current - 1) * 100, 4)
            confidence = 68
            reason = (
                "Weekly sales are strong while own stock is below 10 units. "
                "A cautious increase is suggested; the change is capped at 5%."
            )
        elif rank is not None and rank <= TARGET_RANK and strong_sales:
            action = "hold"
            recommended = current
            change = 0.0
            confidence = 78
            reason = "The offer is already in the top four and sales are strong. Protect the current position."
        elif fourth is not None and current > fourth:
            target = min(current * (1 - MAX_CHANGE_PCT / 100), fourth - 1.0)
            target = round(max(target, 0.01), 2)
            if not floor_verified:
                action = "review_required"
                recommended = None
                change = None
                confidence = 72
                blockers.append(
                    "A verified minimum profitable price is unavailable. A reduction is blocked until the cost model is validated."
                )
                reason = (
                    "The offer is above the current top-four price threshold, but reducing it safely "
                    "cannot be assessed without a verified profitability floor."
                )
            elif target < floor:
                action = "review_required"
                recommended = None
                change = None
                confidence = 80
                blockers.append("The competitive target is below the verified minimum profitable price.")
                reason = "Do not chase the top four: the required price would fall below the verified profitability floor."
            else:
                recommended = max(target, floor)
                change = round((recommended / current - 1) * 100, 4)
                action = "decrease" if change < 0 else "hold"
                confidence = 70
                reason = "The current price is above the top-four threshold and the suggested price respects the verified floor."
        else:
            action = "hold"
            recommended = current
            change = 0.0
            confidence = 62
            reason = "No strong evidence supports changing the price. Keep monitoring sales, stock, and competitor prices."

    # Hard guard: no recommendation may exceed the agreed ±5% step limit.
    if current is not None and recommended is not None:
        actual_change = round((recommended / current - 1) * 100, 4)
        if abs(actual_change) > MAX_CHANGE_PCT + 1e-9:
            raise ValueError("Recommendation exceeded the strict ±5% price-change limit.")

    suggestion_text = (
        f"{action.upper()}: {reason} "
        + (f"Current price: {current:.2f} ₽. " if current is not None else "")
        + (f"Suggested price: {recommended:.2f} ₽ ({change:+.2f}%)." if recommended is not None and change is not None else "No price change amount is proposed.")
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

