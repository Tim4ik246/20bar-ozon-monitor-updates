"""Read-only pricing suggestions. Never writes to a database or marketplace."""

import math

MAX_CHANGE_PCT = 5.0
TARGET_RANK = 4
LOW_STOCK_THRESHOLD = 10
STRONG_WEEKLY_SALES = 7


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def make_recommendation(*, current_price, own_ozon_card_price, own_stock,
                        sales_7d, competitor_rows):
    """Rank by Ozon Card prices; calculate the suggested adjustment from Product.price."""
    current = _number(current_price)
    own_card = _number(own_ozon_card_price)
    stock = _number(own_stock)
    sold7 = _number(sales_7d)

    valid = []
    seen = set()
    unknown_stock = 0
    for raw in competitor_rows or []:
        row = dict(raw)
        price = _number(row.get("ozon_card_price"))
        if price is None or price <= 0:
            continue
        balance = _number(row.get("balance"))
        if balance is not None and balance <= 0:
            continue
        if balance is None:
            unknown_stock += 1
        seller = str(row.get("seller") or "").strip()
        if seller.casefold() == "20bar":
            continue
        card_id = str(row.get("id") or "").strip()
        if card_id:
            key = (seller.casefold(), card_id)
            if key in seen:
                continue
            seen.add(key)
        valid.append({"price": price, "seller": seller, "balance": balance})

    prices = sorted(row["price"] for row in valid)
    rank = 1 + sum(price < own_card for price in prices) if own_card is not None and own_card > 0 else None
    fourth = prices[TARGET_RANK - 1] if len(prices) >= TARGET_RANK else None

    blockers = []
    if current is None or current <= 0:
        blockers.append("Product.price is missing or invalid.")
    if own_card is None or own_card <= 0:
        blockers.append("Our selected Ozon card has no valid ozon_card_price.")
    if stock is None:
        blockers.append("Product.quantity is missing.")
    if sold7 is None or sold7 < 0:
        blockers.append("Sales data for the last 7 complete days is unavailable.")
    if len(prices) < TARGET_RANK:
        blockers.append("Fewer than four valid in-stock competitor card prices are available.")

    action = "hold"
    change_pct = 0.0 if current is not None and current > 0 else None
    recommended = current if current is not None and current > 0 else None
    reason = "Not enough verified evidence for a price suggestion; keep the current Product.price for now."
    confidence = "low"

    if not blockers:
        if stock <= 0:
            reason = "Our own stock is zero; a price increase or decrease is not suggested while the product is unavailable."
            confidence = "medium"
        elif stock < LOW_STOCK_THRESHOLD and sold7 >= STRONG_WEEKLY_SALES:
            action = "increase"
            recommended = round(current * (1 + MAX_CHANGE_PCT / 100), 2)
            reason = f"Sales were {sold7:g} units over the last 7 complete days while own stock is below {LOW_STOCK_THRESHOLD}; consider a small increase."
            confidence = "medium"
        elif rank is not None and rank <= TARGET_RANK and sold7 >= STRONG_WEEKLY_SALES:
            reason = "Our Ozon Card offer is already in the top four and weekly sales are strong; keep the current price."
            confidence = "high"
        elif rank is not None and rank > TARGET_RANK and fourth is not None and own_card > fourth:
            action = "decrease"
            recommended = round(current * (1 - MAX_CHANGE_PCT / 100), 2)
            reason = "Our Ozon Card price is above the fourth-cheapest in-stock competitor offer; consider a 5% decrease."
            confidence = "medium"
        else:
            reason = "The current Ozon Card ranking and sales/stock context do not provide a strong reason to change Product.price."
            confidence = "medium"

    if current is not None and current > 0 and recommended is not None:
        actual = (recommended / current - 1) * 100
        if abs(actual) > MAX_CHANGE_PCT + 1e-9:
            raise ValueError("Suggested price exceeded the strict ±5% limit.")
        change_pct = round(actual, 4)

    warnings = list(blockers)
    if unknown_stock:
        warnings.append(f"Stock is unknown for {unknown_stock} competitor listing(s); those offers remain in the comparison.")

    if current is None or current <= 0 or recommended is None:
        price_line = "No suggested amount because Product.price is unavailable."
    else:
        price_line = f"Product.price: {current:.2f} ₽ → suggested: {recommended:.2f} ₽ ({change_pct:+.2f}%)."
    text = f"{action.upper()}: {reason} {price_line} This is a manual suggestion only; no price is changed automatically."

    return {
        "action": action,
        "current_price": current,
        "own_ozon_card_price": own_card,
        "recommended_price": recommended,
        "change_pct": change_pct,
        "competitor_rank": rank,
        "eligible_competitor_count": len(prices),
        "fourth_cheapest_competitor_price": fourth,
        "sales_7d": sold7,
        "own_stock": stock,
        "confidence": confidence,
        "reason": reason,
        "blockers": blockers,
        "warnings": warnings,
        "suggestion_text": text,
    }
