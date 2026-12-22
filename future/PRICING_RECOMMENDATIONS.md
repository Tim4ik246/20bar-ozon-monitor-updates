# 20BAR pricing suggestions — app integration

## Scope and safety

This feature is a read-only, text-only decision-support page in the 20BAR dashboard.

- It only prepares suggestions for a human to review and send to the customer.
- It never changes Product.price, o_price_coef, Ozon prices, promotions, or any other business value.
- It performs no database writes and no marketplace API calls.
- Tax is out of scope.
- Every proposed change is based on Product.price and is strictly limited to ±5%.
- There is no profitability-floor calculation or minimum-price blocker.

## Correct price-field separation

- Product.price is the current 20BAR base price and the only basis for calculating the suggested ruble amount.
- o_sellers_product.ozon_card_price is used to rank our selected Ozon card against competitor cards.
- The selected 20BAR listing is identified by seller = 20BAR.
- Other 20BAR cards are not treated as competitors.
- final_price is reference-only and never used for ranking or suggestion math.

## Data used

- Product.internal_id, name, price, quantity.
- Sale rows for the last 7 complete calendar days, using Sale.quantity.
- Existing MPStats rows in o_sellers_product for the selected Product code.
- Competitor balance is only an availability filter: explicit zero stock is excluded; unknown stock is retained with a warning.
- Duplicate seller + card ID rows are removed. Distinct rows without stable IDs are retained.
- No new database tables or schema changes are required.

## Decision rules

- If required data is missing, keep Product.price and explain the missing evidence.
- If our stock is zero, do not suggest an increase or decrease.
- If weekly sales are at least 7 units and own stock is below 10, suggest +5%.
- If weekly sales are at least 7 units and our selected Ozon Card rank is in the top four, suggest hold.
- If our selected Ozon Card price is ranked below the top four (at least four valid competitor offers are cheaper), suggest -5%.
- Otherwise suggest hold.
- These stock/sales thresholds are conservative initial heuristics and are shown in the UI so they can be reviewed. They are not a prediction of sales outcomes.

## All-products dashboard

The dashboard analyses products progressively: the first 50 are processed when the page opens, followed by batches of 15 when the user requests more.

- Every Product row remains visible. If MPStats rows or a 20BAR listing are missing, the product appears as a low-confidence hold with a data warning instead of disappearing from the report.
- If a product has multiple 20BAR cards, the card with the lowest valid ozon_card_price is selected deterministically for the comparison.
- The currently loaded rows are sorted by confidence (high, medium, low), then price-change suggestions before hold recommendations, then product name. The exact global ranking is only guaranteed after all batches are loaded.
- The table includes current and suggested Product.price, change percentage, Ozon Card rank, seven-day sales, own stock, selected 20BAR card ID and an explanation.
- A product detail selector provides copyable text for manual customer communication.

## Output

For every product, show Product.price, the selected 20BAR ozon_card_price, competitor rank, sales over the last 7 complete days, own stock, suggested price, percentage change, explanation, confidence and data warnings.

The feature is available in the dashboard under Pricing Suggestions. It initially analyses 50 products and then 15 more per user-triggered batch. Streamlit does not expose a reliable native callback for detecting scroll-to-bottom, so the interface uses a Load 15 more button instead of automatic scroll detection. Completed batches are retained in the session to avoid re-querying previously processed products. The final global ranking is accurate once every product has been loaded.


## Data-loading corrections (v1.5.33)

- Read competitor rows directly from o_sellers_product, matching the exact 20BAR internal product code against its product (or recognized equivalent) column. The query selects the actual id, seller, ozon_card_price and balance fields.
- Product stock is parsed as a quantity, so zero is a valid value and is not reported as missing.
- If the Sale query succeeds and has the expected columns but a product has no rows in the seven complete days, its sales are treated as zero. A failed or structurally unavailable sales dataset remains unavailable.
- Fewer than four valid competitor prices prevent a competitor-based decrease, but do not suppress a stock-and-sales-based increase when the other required evidence is present.
