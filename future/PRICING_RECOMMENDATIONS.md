# Future: 20BAR pricing recommendations

## Agreed scope

This is a **read-only, text-only decision-support feature**. It analyses existing product, sales, stock, and competitor data and prepares suggestions for a human to review.

- Never change Product.price, o_price_coef, Ozon prices, promotions, or any other business value.
- Never write to the operational MySQL database or create a local workflow database.
- Never automatically track outcomes or apply a recommendation.
- The user reviews the text and decides whether to contact the customer to request a change.
- Tax is out of scope.

## Price fields

- Use `Product.price` as the current 20BAR price and the baseline for the recommendation.
- Use each listing's `ozon_card_price` to rank competitor offers.
- These are distinct fields and must be displayed separately.
- A recommendation may move the current Product.price up or down by at most 5%.
- There is no profitability-floor calculation or minimum-price blocker in this feature. The customer confirmed that the allowed ±5% range will not hit the relevant limit.

## Analysis rules

- Rank individual in-stock listings by `ozon_card_price`; exclude listings with zero stock.
- Include 20BAR listings in the market ranking when present in the supplied listing rows. Do not silently add a second synthetic own listing if the supplied rows already contain it.
- Competitor stock is only an availability filter, not a demand signal.
- Use sales and our own stock as context for the suggestion.
- Strong sales with own stock below 10 units can support considering an increase.
- If sales are strong and our offer is already in the top four, prefer keeping the price.
- If our price is above the fourth-cheapest in-stock listing, a decrease may be suggested, capped at 5%.
- If the market position and sales/stock context support it, an increase may be suggested, capped at 5%.
- Do not use promotion/action prices in the initial analysis.
- Do not calculate tax.
- Do not describe Sale.income as net profit unless its full formula is verified.
- Suggestions are guidance, not claims that a price change will cause a sales outcome.

## Output

For each product, prepare a readable suggestion containing:
- Current Product.price.
- Relevant Ozon card price and competitor listing ranking.
- Current rank and fourth-cheapest in-stock listing price.
- Sales and own stock context.
- Suggested action: increase, decrease, or keep.
- Suggested price and percentage change, always within ±5%.
- Short explanation and confidence indicator.
- Missing-data warnings where needed.

## Status

Prototype only. This folder is not imported by the released app and is not included in the update ZIP. Keep it isolated until the user explicitly approves production integration.
