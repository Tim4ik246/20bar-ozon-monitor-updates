"""Read-only final_price comparison against competitor median."""

import math
import statistics

MAX_CHANGE_PCT = 5.0
TRIGGER_PCT = 1.0


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def load_mpstats_competitor_rows(cache_key, _engine, product_id):
    """Read final_price rows for one exact Product.internal_id; never writes."""
    import pandas as pd
    from sqlalchemy import text

    empty = pd.DataFrame(columns=["id", "product", "seller", "final_price", "balance"])
    try:
        columns = load_table_columns(cache_key, _engine, "o_sellers_product")
        if not columns:
            return empty, "o_sellers_product is unavailable or its columns cannot be read."
        exact = {str(column).casefold(): str(column) for column in columns}

        def choose(*names):
            for name in names:
                if name.casefold() in exact:
                    return exact[name.casefold()]
            return None

        product_col = choose("product", "internal_id", "product_id", "our_sku", "sku")
        seller_col = choose("seller", "seller_name", "competitor")
        price_col = choose("final_price")
        id_col = choose("id", "card_id", "offer_id")
        balance_col = choose("balance", "stock", "quantity")
        if not product_col or not seller_col or not price_col:
            missing = [label for label, value in (
                ("product/internal_id", product_col), ("seller", seller_col),
                ("final_price", price_col)
            ) if not value]
            return empty, "o_sellers_product is missing required columns: " + ", ".join(missing)

        def ident(value):
            return "`" + str(value).replace("`", "") + "`"

        selected = [
            (f"{ident(id_col)} AS id" if id_col else "NULL AS id"),
            f"{ident(product_col)} AS product",
            f"{ident(seller_col)} AS seller",
            f"{ident(price_col)} AS final_price",
            (f"{ident(balance_col)} AS balance" if balance_col else "NULL AS balance"),
        ]
        statement = text(
            "SELECT " + ", ".join(selected) + " FROM `o_sellers_product`"
            + f" WHERE TRIM(CAST({ident(product_col)} AS CHAR)) = :product_id"
        )
        rows = pd.read_sql(statement, _engine, params={"product_id": str(product_id).strip()})
        if rows.empty:
            return empty, f"No o_sellers_product rows match Product.internal_id '{str(product_id).strip()}'."
        return rows, None
    except Exception as exc:
        return empty, f"Could not read MPStats final_price rows ({type(exc).__name__})."


def make_recommendation(*, current_price, own_stock, competitor_rows):
    """Compare our final_price with competitor median; suggest at most +/-5%."""
    current = _number(current_price)
    stock = _number(own_stock)
    valid = []
    seen = set()
    unknown_stock = 0

    for raw in competitor_rows or []:
        row = dict(raw)
        price = _number(row.get("final_price"))
        if price is None or price <= 0:
            continue
        seller = str(row.get("seller") or "").strip()
        if not seller or seller.casefold() == "20bar":
            continue
        balance = _number(row.get("balance"))
        if balance is not None and balance <= 0:
            continue
        if balance is None:
            unknown_stock += 1
        card_id = str(row.get("id") or "").strip()
        key = (seller.casefold(), card_id) if card_id else None
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        valid.append({"price": price, "seller": seller})

    competitor_prices = sorted(row["price"] for row in valid)
    median_price = statistics.median(competitor_prices) if competitor_prices else None
    difference_pct = (
        (current / median_price - 1.0) * 100.0
        if current is not None and current > 0 and median_price is not None and median_price > 0
        else None
    )

    action = "hold"
    confidence = "low"
    reason = "A valid own final_price and competitor median are required; keep the current price."
    recommended = current if current is not None and current > 0 else None
    if current is None or current <= 0:
        reason = "Our final_price is missing or invalid; no suggested amount can be calculated."
    elif stock is None:
        reason = "Our stock quantity is unavailable; the product cannot be evaluated safely."
    elif stock <= 0:
        reason = "Our stock is zero; this product is excluded from price recommendations."
    elif median_price is None:
        reason = "No valid in-stock competitor final_price values were found; keep the current price."
    elif difference_pct > TRIGGER_PCT + 1e-9:
        action = "decrease"
        recommended = round(current * (1.0 - MAX_CHANGE_PCT / 100.0), 2)
        confidence = "high"
        reason = (
            f"Our final_price is {difference_pct:.2f}% above the competitor median "
            f"({median_price:.2f} ₽); consider decreasing by up to 5%."
        )
    elif difference_pct < -TRIGGER_PCT - 1e-9:
        action = "increase"
        recommended = round(current * (1.0 + MAX_CHANGE_PCT / 100.0), 2)
        confidence = "high"
        reason = (
            f"Our final_price is {abs(difference_pct):.2f}% below the competitor median "
            f"({median_price:.2f} ₽); consider increasing by up to 5%."
        )
    else:
        confidence = "high"
        reason = (
            f"Our final_price differs from the competitor median ({median_price:.2f} ₽) "
            f"by {difference_pct:+.2f}%, which is within the ±1% no-change band."
        )

    change_pct = None
    if current is not None and current > 0 and recommended is not None:
        change_pct = round((recommended / current - 1.0) * 100.0, 4)
        if abs(change_pct) > MAX_CHANGE_PCT + 1e-9:
            raise ValueError("Suggested price exceeded the strict ±5% limit.")

    warnings = []
    if unknown_stock:
        warnings.append(f"Stock is unknown for {unknown_stock} competitor listing(s); those offers remain in the comparison.")
    if not valid:
        warnings.append("No valid competitor final_price values are available.")
    return {
        "action": action,
        "current_price": current,
        "recommended_price": recommended,
        "change_pct": change_pct,
        "competitor_median_price": median_price,
        "competitor_count": len(competitor_prices),
        "difference_pct": difference_pct,
        "own_stock": stock,
        "confidence": confidence,
        "reason": reason,
        "warnings": warnings,
    }
