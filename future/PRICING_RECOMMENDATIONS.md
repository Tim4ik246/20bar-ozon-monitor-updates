# Future: 20BAR pricing recommendations

## Agreed scope

This is a **read-only, text-only decision-support feature**. It analyses existing product, sales, stock, and competitor data and prepares suggestions for a human to review.

- Never change Product.price, o_price_coef, Ozon prices, promotions, or any other business value.
- Never write to the operational MySQL database or create a local workflow database.
- Never automatically track outcomes or apply a recommendation.
- The user reviews the text and decides whether to contact the customer to request a change.
- Tax is out of scope.
- This prototype is isolated under future/ and is not imported by the released application.

## Price fields

- Use Product.price as the current 20BAR price and the baseline for the recommendation.
- Use each listing's ozon_card_price to rank marketplace offers.
- These are distinct fields and must be displayed separately.
- A recommendation may move the current Product.price up or down by at most 5%.
- There is no profitability-floor calculation or minimum-price blocker in this feature. The customer confirmed that the allowed ±5% range will not hit the relevant limit.

## Analysis rules implemented in the prototype

- Rank individual in-stock listings by ozon_card_price.
- Exclude listings with zero stock. Missing stock is unknown, not zero, and is retained with that uncertainty.
- Include 20BAR listings in the market ranking when present in the supplied listing rows. Do not silently add a second synthetic own listing.
- Deduplicate only when a stable listing ID exists; do not collapse separate offers just because seller names match.
- Competitor stock is only an availability filter, not a demand signal.
- Strong weekly sales means at least 7 units in the supplied seven-day sales value.
- Strong sales with own stock below 10 units can support considering an increase of 5%.
- If sales are strong and our offer is already in the top four, prefer keeping the price.
- A decrease of 5% is suggested only when at least four valid in-stock listing prices are available and our Product.price is above the fourth-cheapest listing.
- If fewer than four valid listings are available, the prototype does not invent a fourth-place threshold and defaults to hold unless the low-stock/strong-sales increase rule applies.
- Do not use promotion/action prices in the initial analysis.
- Do not calculate tax.
- Do not describe Sale.income as net profit unless its full formula is verified.
- Suggestions are guidance, not claims that a price change will cause a sales outcome.

## Input contract

The caller supplies normalized, read-only values:

- product_id: stable product identifier.
- current_price: Product.price (not ozon_card_price).
- own_stock: current own stock quantity.
- sales_30d: verified sales count for the last 30 days.
- sales_7d: verified sales count for the last 7 days.
- competitor_rows: listing dictionaries with ozon_card_price, balance, seller, and id when available.

The prototype does not query any database or infer missing values. The calling layer must distinguish missing data from an actual zero.

## Output

For each product, prepare a readable suggestion containing:

- Current Product.price.
- Relevant Ozon card price and competitor listing ranking.
- Current rank and fourth-cheapest in-stock listing price, when at least four valid listings exist.
- Sales and own stock context.
- Suggested action: increase, decrease, or hold.
- Suggested price and percentage change, always within ±5%.
- Short explanation and confidence indicator.
- Missing-data warnings where needed.

## Validation

The GitHub Actions workflow compiles the module and runs its standard-library unittest suite on pushes to the feature branch and pull requests targeting main. Tests cover the ±5% guard, stock filtering, incomplete market data, duplicate handling, and the agreed decision rules.

## Status

Prototype only. This folder is not imported by the released app and is not included in the update ZIP. Keep it isolated until the user explicitly approves production integration.
