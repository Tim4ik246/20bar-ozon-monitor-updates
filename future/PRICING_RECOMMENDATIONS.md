# Future: 20BAR pricing recommendations

## Scope agreed with the customer

This is a **text-only decision-support feature**. It analyses existing data and produces written suggestions for a human to review.

- It must never change Product.price, o_price_coef, Ozon prices, promotions, or any other business value.
- It must never write to the operational MySQL database.
- It must not create local workflow databases, monitor price changes, or automatically track outcomes.
- The user reviews the suggestion and decides whether to contact the customer and request a change.
- No automatic price updates, no database updates, and no "I'm changing it" monitoring flow.

## Intended output

For each product, produce a readable suggestion containing:
- Current product price and relevant Ozon card price, clearly distinguished.
- Competitor offers ranked by individual listing, excluding offers with zero stock.
- Our own listings included in the ranking.
- Current rank and top-four price threshold.
- Sales and own stock context.
- Suggested action: increase, decrease, or keep.
- A short explanation and confidence indicator.
- Any safety blocker, especially an unverified minimum profitable price.

## Rules already agreed

- Target the four cheapest individual listings, but never sacrifice profitability to reach that position.
- Prefer #1 only when the price still leaves very good profit.
- A single recommendation may suggest no more than +5% or -5% from the current relevant price.
- Strong sales with own stock below 10 units can support considering an increase.
- If sales are declining while we are already cheaper, investigate other causes rather than automatically reducing.
- If sales are strong and the offer is already in the top four, prefer keeping the price.
- Competitor stock quantity is not a demand signal. Use it only to exclude zero-stock offers.
- Do not use promotion/action prices in the initial analysis.
- Do not treat Ozon min_price or min_action_price as a verified profitability floor.
- Do not calculate tax in this feature, per the customer's instruction.
- Do not describe Sale.income as net profit unless its full formula is verified.

## Important unresolved data questions

- Validate which exact customer-facing price field should be used for ranking and as the basis for the suggested percentage. Product.price, o_price_coef and Ozon card price are not interchangeable.
- Validate a minimum profitable price before suggesting any decrease.
- Validate the profit calculation before showing estimated profit impact.

## Status

Prototype only. This folder is not imported by the released app and is not included in the update ZIP. It must remain isolated until the data questions are resolved and the user explicitly approves integration.
