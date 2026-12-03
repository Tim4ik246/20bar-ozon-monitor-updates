"""Streamlit UI fragment for the experimental local competitor tracker."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from .parser import ParserError, parse_product_url
from .storage import database_path, initialize, list_history, list_products, save_snapshot


def render_competitor_tracker() -> None:
    initialize()
    st.header("Competitor Tracker")
    st.caption("Experimental test · snapshots are stored only on this Windows PC")
    st.info("This test reads publicly visible product-page information. If Ozon shows a verification or access restriction page, the parser stops and does not attempt to bypass it.")

    with st.form("competitor_tracker_add_form"):
        url = st.text_input("Ozon product URL", placeholder="https://www.ozon.ru/product/...")
        submitted = st.form_submit_button("Run parser and save snapshot", type="primary")

    if submitted:
        if not url.strip():
            st.warning("Enter an Ozon product URL first.")
        else:
            with st.spinner("Reading the product page…"):
                try:
                    result = parse_product_url(url.strip())
                    save_snapshot(result)
                    st.success(f"Snapshot saved locally for SKU {result.sku}.")
                    st.session_state["competitor_tracker_last_sku"] = result.sku
                except ParserError as exc:
                    st.error(str(exc))
                except Exception as exc:
                    st.error(f"Unexpected test error: {exc}")

    st.caption(f"Local database: {database_path()}")
    products = list_products()
    if not products:
        st.write("No competitor products have been saved yet.")
        return

    st.subheader("Tracked competitor products")
    table = pd.DataFrame(products)
    table = table.rename(columns={
        "sku": "Ozon SKU", "title": "Product", "current_price": "Price ₽",
        "card_price": "Ozon Card ₽", "original_price": "Original ₽",
        "is_in_stock": "In stock", "stock_count": "Stock count", "collected_at": "Last collected",
    })
    st.dataframe(table, use_container_width=True, hide_index=True)

    sku_options = [row["sku"] for row in products]
    selected = st.selectbox("View price history", sku_options)
    history = list_history(selected)
    hist = pd.DataFrame(history)
    if not hist.empty:
        hist["collected_at"] = pd.to_datetime(hist["collected_at"], errors="coerce")
        hist["current_price"] = pd.to_numeric(hist["current_price"], errors="coerce")
        hist = hist.dropna(subset=["collected_at", "current_price"])
        if not hist.empty:
            st.line_chart(hist.set_index("collected_at")["current_price"], y_label="Price (RUB)")
        st.dataframe(pd.DataFrame(history), use_container_width=True, hide_index=True)
