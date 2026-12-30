# 20BAR pricing suggestions — final_price comparison

## Scope
Read-only recommendations for manual review only. No database writes, Ozon API price updates, promotions, or automatic price changes. Tax is out of scope.

## Comparison and rules
- Our price is the `final_price` of the 20BAR row in `o_sellers_product`.
- Competitor prices are `final_price` values from other sellers in the same product's `o_sellers_product` rows.
- The benchmark is the median of valid, in-stock competitor final_price values.
- Exclude competitor listings with explicit zero or negative balance. Keep unknown competitor stock with a warning.
- Exclude our product entirely when Product.quantity is zero or negative.
- If our final_price is more than 1% above the competitor median, suggest a decrease of 5%.
- If our final_price is more than 1% below the competitor median, suggest an increase of 5%.
- A difference from -1% through +1%, inclusive, results in HOLD.
- Every suggested amount is calculated from our current final_price and capped at exactly ±5%.
- No sales, confidence, card-rank, or four-competitor gates are used. If price or competitor data is missing, HOLD with a reason.

## Data loading
The product mapping uses Product.internal_id matched against the product/internal_id column in o_sellers_product. The 20BAR listing is identified by seller = 20BAR. Competitor rows are other sellers. The app reads Product.quantity for our stock and final_price for both sides of the comparison.

## All-products dashboard
Products with zero stock are skipped. Other products are progressively analysed (first 50, then 15 per user-triggered batch), sorted with actionable suggestions first and by confidence. Every recommendation displays our final_price, competitor median, percentage difference, suggested final_price, stock, and reason.
