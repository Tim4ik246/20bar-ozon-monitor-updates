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

The dashboard analyses every Product row in one pass and shows one ranked table, rather than requiring the user to select one product at a time.

- Every Product row remains visible. If MPStats rows or a 20BAR listing are missing, the product appears as a low-confidence hold with a data warning instead of disappearing from the report.
- If a product has multiple 20BAR cards, the card with the lowest valid ozon_card_price is selected deterministically for the comparison.
- Rows are sorted by confidence (high, medium, low), then price-change suggestions before hold recommendations, then product name.
- The table includes current and suggested Product.price, change percentage, Ozon Card rank, seven-day sales, own stock, selected 20BAR card ID and an explanation.
- A product detail selector provides copyable text for manual customer communication.

## Output

For every product, show Product.price, the selected 20BAR ozon_card_price, competitor rank, sales over the last 7 complete days, own stock, suggested price, percentage change, explanation, confidence and data warnings.

The feature is available in the dashboard under Pricing Suggestions. It is included in the normal update ZIP when the release PR is merged and the main-branch release workflow publishes the new manifest.
