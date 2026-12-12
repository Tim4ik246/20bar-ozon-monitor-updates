#!/usr/bin/env python3
"""Build v1.5.28: redesign the 20BAR Home dashboard while preserving MPStats competitor monitoring."""
from __future__ import annotations

import hashlib
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
SOURCE_COMMIT = "680997ed25a8d8ca40d94606ddeceb15ebc57f58"
SOURCE_SHA256 = "df2df0fd8cc0c4c1e85e4e7d811a7ece07d6fb8daaf4ed54aea2eeba22137df9"
NEW_VERSION = "1.5.28"
FILES = {
    "app.py", "update_utils.py", "requirements.txt",
    "Run_20BAR.bat", "Update_20BAR.ps1",
}


def get_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "20BAR-Release-Builder/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label}; found {count}.")
    return source.replace(old, new, 1)


def replace_function(source: str, function_name: str, replacement: str) -> str:
    start_match = re.search(r"(?m)^def " + re.escape(function_name) + r"\(", source)
    if not start_match:
        raise SystemExit(f"Could not locate function {function_name}.")
    next_match = re.search(r"(?m)^def ", source[start_match.end():])
    end = start_match.end() + next_match.start() if next_match else len(source)
    return source[:start_match.start()] + replacement.rstrip() + "\n\n" + source[end:]


MPSTATS_HELPER = r'''
@st.cache_data(ttl=300, show_spinner=False)
def load_mpstats_competitor_rows(cache_key: str, _engine, product_code: str) -> tuple[pd.DataFrame, str]:
    """Read every MPStats seller row for one internal 20BAR product code."""
    try:
        osp_cols = load_table_columns(cache_key, _engine, "o_sellers_product")
        osp_by_lower = {str(col).casefold(): str(col) for col in osp_cols}
        if not all(name in osp_by_lower for name in ("product", "id", "seller")):
            return pd.DataFrame(), "o_sellers_product_required_columns_missing"
        product_col = chr(96) + osp_by_lower["product"].replace(chr(96), "") + chr(96)
        query = text(
            f"SELECT * FROM o_sellers_product "
            f"WHERE TRIM(CAST({product_col} AS CHAR)) = :product_code "
            "LIMIT 2000"
        )
        frame = pd.read_sql(query, _engine, params={"product_code": str(product_code).strip()})
        return frame, ""
    except SQLAlchemyError as exc:
        return pd.DataFrame(), f"database_error:{type(exc).__name__}"
    except Exception as exc:
        return pd.DataFrame(), f"read_error:{type(exc).__name__}"
'''


MPSTATS_DASHBOARD = r'''
    st.divider()
    st.markdown(tr("**Сравнение с конкурентами · MPStats**", "**Competitor comparison · MPStats**"))
    if pricing_selected_product:
        with st.spinner(tr("Загружаю карточки из MPStats...", "Loading MPStats product cards...")):
            mpstats_rows, mpstats_error = load_mpstats_seller_rows(
                db_cache_key, engine, pricing_selected_product
            )
        if mpstats_error:
            st.warning(tr(
                f"Не удалось прочитать o_sellers_product: {mpstats_error}",
                f"Could not read o_sellers_product: {mpstats_error}",
            ))
        elif mpstats_rows.empty:
            st.info(tr(
                f"В MPStats нет карточек для {pricing_selected_product}.",
                f"MPStats has no product cards for {pricing_selected_product}.",
            ))
        else:
            mp_view = mpstats_rows.copy()
            if "seller" not in mp_view:
                mp_view["seller"] = ""
            mp_view["seller"] = mp_view["seller"].fillna("").astype(str).str.strip()
            mp_view["is_ours"] = mp_view["seller"].str.casefold().eq("20bar")
            mp_view["listing_type"] = mp_view["is_ours"].apply(
                lambda value: tr("Наша карточка · 20BAR", "Our listing · 20BAR")
                if value else tr("Конкурент", "Competitor")
            )
            mp_view["seller_display"] = mp_view["seller"].where(
                mp_view["seller"].ne(""),
                tr("Продавец не указан", "Seller not specified"),
            )
            if "final_price" in mp_view:
                mp_view["final_price_num"] = pd.to_numeric(mp_view["final_price"], errors="coerce")
            else:
                mp_view["final_price_num"] = pd.Series(index=mp_view.index, dtype="float64")
            if "ozon_card_price" in mp_view:
                mp_view["ozon_card_price_num"] = pd.to_numeric(mp_view["ozon_card_price"], errors="coerce")
            else:
                mp_view["ozon_card_price_num"] = pd.Series(index=mp_view.index, dtype="float64")

            our_rows = mp_view[mp_view["is_ours"]]
            competitor_rows = mp_view[~mp_view["is_ours"]]
            our_price = our_rows["final_price_num"].min()
            competitor_price = competitor_rows["final_price_num"].min()

            def _mp_money(value):
                return "—" if pd.isna(value) else f"{float(value):,.0f} ₽".replace(",", " ")

            mk1, mk2, mk3, mk4 = st.columns(4)
            mk1.metric(tr("Всего карточек", "Total listings"), f"{len(mp_view):,}".replace(",", " "))
            mk2.metric(tr("Карточек конкурентов", "Competitor listings"), f"{len(competitor_rows):,}".replace(",", " "))
            mk3.metric(tr("Наша минимальная цена", "Our lowest price"), _mp_money(our_price))
            mk4.metric(tr("Минимальная цена конкурента", "Lowest competitor price"), _mp_money(competitor_price))

            if pd.notna(our_price) and float(our_price) > 0 and pd.notna(competitor_price):
                gap_pct = (float(competitor_price) - float(our_price)) / float(our_price) * 100
                st.caption(tr(
                    f"Минимальная цена конкурента относительно нашей цены: {gap_pct:+.1f}%. Отрицательное значение означает, что конкурент дешевле.",
                    f"Lowest competitor price versus our price: {gap_pct:+.1f}%. A negative value means the competitor is cheaper.",
                ))
            elif our_rows.empty:
                st.info(tr(
                    "В найденном наборе нет строки с seller = 20BAR; показаны только остальные продавцы.",
                    "No row with seller = 20BAR was found; only other sellers are shown.",
                ))

            display_fields = [
                ("listing_type", tr("Тип карточки", "Listing type")),
                ("seller_display", tr("Продавец", "Seller")),
                ("name", tr("Название карточки", "Listing title")),
                ("final_price", tr("final_price, ₽", "final_price, ₽")),
                ("ozon_card_price", tr("ozon_card_price, ₽", "ozon_card_price, ₽")),
                ("balance", tr("Остаток", "Stock balance")),
                ("sales", tr("Продажи", "Sales")),
                ("revenue", tr("Выручка", "Revenue")),
                ("rating", tr("Рейтинг", "Rating")),
                ("comments", tr("Отзывы", "Reviews")),
                ("url", tr("Ссылка Ozon", "Ozon URL")),
            ]
            available_fields = [(key, label) for key, label in display_fields if key in mp_view.columns]
            table_view = mp_view.sort_values("final_price_num", na_position="last").copy()
            table_view = table_view[[key for key, _ in available_fields]].rename(
                columns={key: label for key, label in available_fields}
            )
            st.dataframe(table_view, width="stretch", hide_index=True)
            st.caption(tr(
                "Источник: существующая таблица MPStats o_sellers_product. seller = 20BAR обозначает наши карточки; остальные строки показаны как конкуренты. Это текущий снимок MPStats, не история ежедневных цен. Данные читаются без изменения таблиц.",
                "Source: existing MPStats o_sellers_product table. seller = 20BAR identifies our listings; all other rows are shown as competitors. This is the current MPStats snapshot, not daily price history. The table is read-only.",
            ))
    else:
        st.info(tr(
            "Сначала выберите товар 20BAR для сравнения.",
            "Select a 20BAR product to compare listings.",
        ))
'''


COMPETITOR_PAGE = r'''
# ----------------------------- Competitor Monitoring -----------------------------
if nav_page == "competitor_monitoring":
    render_page_header(
        tr("Мониторинг конкурентов", "Competitor Monitoring"),
        tr(
            "Выберите товар 20BAR и конкретную нашу карточку Ozon. Все остальные карточки этого товара сравниваются с выбранной карточкой.",
            "Select a 20BAR product and one of our Ozon cards. All other MPStats cards for that product are compared against the selected card.",
        ),
    )
    if products.empty or "internal_id" not in products.columns:
        st.info(tr("Список товаров 20BAR недоступен.", "The 20BAR product list is unavailable."))
        st.stop()
    product_rows = products.drop_duplicates(subset=["internal_id"]).copy()
    product_ids = list(dict.fromkeys(
        str(value).strip() for value in product_rows["internal_id"].dropna().tolist()
        if str(value).strip()
    ))
    product_lookup = {
        str(row.get("internal_id")): {"name": row.get("name"), "price": row.get("price")}
        for _, row in product_rows.iterrows()
    }
    if not product_ids:
        st.info(tr("В базе нет товаров 20BAR для выбора.", "There are no 20BAR products to select."))
        st.stop()
    selected_product = st.selectbox(
        tr("Товар 20BAR", "20BAR product"), options=product_ids,
        format_func=lambda value: make_product_label(value, product_lookup),
        key="competitor_monitoring_product",
    )
    with st.spinner(tr("Загружаю все карточки MPStats для товара...", "Loading all MPStats cards for this product...")):
        competitor_rows, competitor_error = load_mpstats_competitor_rows(
            db_cache_key, engine, selected_product
        )
    if competitor_error:
        st.error(tr(
            f"Не удалось загрузить карточки товара из MPStats: {competitor_error}",
            f"Could not load product cards from MPStats: {competitor_error}",
        ))
        st.stop()
    if competitor_rows.empty:
        st.info(tr(
            f"В o_sellers_product не найдены строки для товара {selected_product}.",
            f"No o_sellers_product rows were found for product {selected_product}.",
        ))
        st.stop()
    if "id" not in competitor_rows.columns or "seller" not in competitor_rows.columns:
        st.error(tr(
            "В o_sellers_product отсутствует обязательный столбец id или seller.",
            "o_sellers_product is missing the required id or seller column.",
        ))
        st.stop()

    cards = competitor_rows.copy()
    cards["seller"] = cards["seller"].fillna("").astype(str).str.strip()
    cards["_seller_key"] = cards["seller"].str.casefold()
    cards["_card_id"] = cards["id"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    cards = cards[cards["_card_id"].ne("")].drop_duplicates(
        subset=["_seller_key", "_card_id"], keep="first"
    ).copy()
    cards["ozon_card_price_num"] = (
        pd.to_numeric(cards["ozon_card_price"], errors="coerce")
        if "ozon_card_price" in cards.columns
        else pd.Series(index=cards.index, dtype="float64")
    )
    our_cards = cards[cards["_seller_key"].eq("20bar")].copy()
    competitor_cards = cards[~cards["_seller_key"].eq("20bar")].copy()
    st.caption(tr(
        f"В выборке: {len(our_cards)} наших карточек 20BAR и {len(competitor_cards)} карточек других продавцов. Источник: o_sellers_product, фильтр product = {selected_product}.",
        f"Loaded {len(our_cards)} 20BAR cards and {len(competitor_cards)} cards from other sellers. Source: o_sellers_product, filter product = {selected_product}.",
    ))
    if our_cards.empty:
        st.warning(tr(
            "Для этого товара не найдена наша карточка (seller = 20BAR). Сравнение невозможно.",
            "No 20BAR card (seller = 20BAR) was found for this product. Comparison is unavailable.",
        ))
        st.stop()

    our_cards = our_cards.sort_values("_card_id")
    our_ids = our_cards["_card_id"].tolist()
    own_label_map = {}
    for _, own_row in our_cards.iterrows():
        card_name = str(own_row.get("name") or "").strip()
        card_price = own_row.get("ozon_card_price_num")
        price_label = "—" if pd.isna(card_price) else f"{float(card_price):,.0f} ₽".replace(",", " ")
        own_label_map[str(own_row["_card_id"])] = f"{own_row['_card_id']} · {card_name[:65]} · {price_label}"
    baseline_id = st.selectbox(
        tr("Наша карточка для сравнения", "Our baseline card"),
        options=our_ids,
        format_func=lambda value: own_label_map.get(str(value), str(value)),
        key=f"competitor_baseline_card_{re.sub(r'[^A-Za-z0-9_-]', '_', selected_product)}",
    )
    baseline = our_cards[our_cards["_card_id"].eq(str(baseline_id))].iloc[0]
    baseline_price = baseline["ozon_card_price_num"]
    st.markdown(f"**{tr('Выбранная карточка 20BAR — база сравнения', 'Selected 20BAR card — comparison baseline')}**")
    b1, b2, b3 = st.columns(3)
    b1.metric(tr("Ozon card ID", "Ozon card ID"), str(baseline_id))
    b2.metric(
        tr("Цена 20BAR · ozon_card_price", "20BAR price · ozon_card_price"),
        "—" if pd.isna(baseline_price) else f"{float(baseline_price):,.0f} ₽".replace(",", " "),
    )
    b3.metric(tr("Продавец", "Seller"), str(baseline.get("seller") or "20BAR"))
    if pd.isna(baseline_price) or float(baseline_price) <= 0:
        st.warning(tr(
            "У выбранной карточки 20BAR нет корректного ozon_card_price. Выберите другую нашу карточку с ценой.",
            "The selected 20BAR card has no valid ozon_card_price. Select another one of our cards with a price.",
        ))
        st.stop()
    if competitor_cards.empty:
        st.info(tr("Для этого товара нет карточек других продавцов.", "No other-seller cards were found for this product."))
        st.stop()

    competitor_cards = competitor_cards.copy()
    competitor_cards["price_delta_num"] = competitor_cards["ozon_card_price_num"] - float(baseline_price)
    competitor_cards["price_delta_pct_num"] = competitor_cards["price_delta_num"] / float(baseline_price) * 100
    competitor_cards["price_delta_display"] = competitor_cards["price_delta_num"].apply(
        lambda value: "—" if pd.isna(value) else f"{float(value):+,.0f} ₽".replace(",", " ")
    )
    competitor_cards["price_delta_pct_display"] = competitor_cards["price_delta_pct_num"].apply(
        lambda value: "—" if pd.isna(value) else f"{float(value):+.1f}%"
    )
    competitor_cards = competitor_cards.sort_values("ozon_card_price_num", na_position="last")
    comp_prices = competitor_cards["ozon_card_price_num"].dropna()
    if not comp_prices.empty:
        cheapest = float(comp_prices.min())
        delta = cheapest - float(baseline_price)
        delta_pct = delta / float(baseline_price) * 100
        k1, k2, k3 = st.columns(3)
        k1.metric(tr("Карточек конкурентов", "Competitor cards"), f"{len(competitor_cards):,}".replace(",", " "))
        k2.metric(tr("Минимальная цена конкурента", "Lowest competitor price"), f"{cheapest:,.0f} ₽".replace(",", " "))
        k3.metric(tr("Разница с 20BAR", "Difference vs 20BAR"), f"{delta:+,.0f} ₽ ({delta_pct:+.1f}%)".replace(",", " "))
    st.subheader(tr("Карточки конкурентов", "Competitor cards"))
    for _idx, _row in competitor_cards.reset_index(drop=True).iterrows():
        _seller = str(_row.get("seller") or tr("Продавец не указан", "Seller not specified"))
        _name = str(_row.get("name") or tr("Название не указано", "Untitled card"))
        _card_id = str(_row.get("_card_id") or "")
        _price = _row.get("ozon_card_price_num")
        _delta = _row.get("price_delta_num")
        _delta_pct = _row.get("price_delta_pct_num")
        _url = str(_row.get("url") or "").strip()
        with st.container(border=True):
            st.markdown(f"**{_seller}**")
            st.write(_name)
            _left, _right, _meta = st.columns([1.2, 1, 1])
            _left.metric(tr("Цена конкурента", "Competitor price"), "—" if pd.isna(_price) else f"{float(_price):,.0f} ₽".replace(",", " "))
            _right.metric(tr("Разница с 20BAR", "Difference vs 20BAR"), "—" if pd.isna(_delta) else f"{float(_delta):+,.0f} ₽".replace(",", " "), delta=None if pd.isna(_delta_pct) else f"{float(_delta_pct):+.1f}%", delta_color="inverse")
            _meta.caption(f"Ozon card ID: {_card_id}")
            if "final_price" in competitor_cards.columns and pd.notna(_row.get("final_price")):
                st.caption(f"final_price · {tr('справочно', 'reference only')}: {_row.get('final_price')}")
            if _url.startswith("http"):
                st.markdown(f"[{tr('Открыть карточку на Ozon ↗', 'Open Ozon card ↗')}]({_url})")
            if pd.isna(_price):
                st.caption(tr("В MPStats для этой карточки нет ozon_card_price.", "MPStats has no ozon_card_price for this card."))

    st.caption(tr(
        "Сравнение использует только o_sellers_product.ozon_card_price для выбранной карточки 20BAR и карточек других продавцов. final_price показан только справочно и не влияет на расчёт. Повторные строки одного продавца и Ozon card ID объединяются. Данные читаются без изменения таблиц.",
        "The comparison uses only o_sellers_product.ozon_card_price for the selected 20BAR card and other-seller cards. final_price is reference-only and does not affect the calculation. Duplicate rows for the same seller and Ozon card ID are deduplicated. Database access is read-only.",
    ))
    st.stop()
'''


CARD_PRICE_HELPER = r'''
@st.cache_data(ttl=180, show_spinner=False)
def load_mpstats_ozon_card_prices(cache_key: str, _engine, ozon_skus: list[str]) -> dict[str, float]:
    """Resolve WBLink.ozon_sku exactly to o_sellers_product.id and read ozon_card_price."""
    wanted = list(dict.fromkeys(str(value).strip() for value in ozon_skus if str(value).strip()))
    if not wanted:
        return {}
    try:
        cols = load_table_columns(cache_key, _engine, "o_sellers_product")
        by_lower = {str(col).casefold(): str(col) for col in cols}
        if "id" not in by_lower or "ozon_card_price" not in by_lower:
            return {}
        tick = chr(96)
        id_col = tick + by_lower["id"].replace(tick, "") + tick
        price_col = tick + by_lower["ozon_card_price"].replace(tick, "") + tick
        seller_col = by_lower.get("seller")
        params = {f"sku{i}": value for i, value in enumerate(wanted)}
        clause = ", ".join(f":{key}" for key in params)
        seller_select = (", " + tick + seller_col.replace(tick, "") + tick + " AS seller") if seller_col else ""
        query = text(
            f"SELECT {id_col} AS card_id, {price_col} AS card_price{seller_select} "
            f"FROM o_sellers_product WHERE TRIM(CAST({id_col} AS CHAR)) IN ({clause})"
        )
        frame = pd.read_sql(query, _engine, params=params)
        if frame.empty:
            return {}
        if "seller" in frame.columns:
            frame["_is_20bar"] = frame["seller"].fillna("").astype(str).str.strip().str.casefold().eq("20bar")
            frame = frame.sort_values("_is_20bar", ascending=False)
        result: dict[str, float] = {}
        for _, row in frame.iterrows():
            card_id = str(row.get("card_id") or "").strip()
            price = _clean_price_number(row.get("card_price"))
            if card_id and price is not None and price > 0 and card_id not in result:
                result[card_id] = float(price)
        return result
    except Exception:
        return {}
'''

CARD_PRICE_ENRICHMENT_CALL = r'''
    # WBLink.ozon_sku maps exactly to o_sellers_product.id.
    _wb_skus = [str(card.get("ozon_sku") or "").strip() for card in cards]
    _mp_card_prices = load_mpstats_ozon_card_prices(cache_key, _engine, _wb_skus)
    for _card in cards:
        _sku = str(_card.get("ozon_sku") or "").strip()
        if _sku in _mp_card_prices:
            _card["ozon_card_price"] = _mp_card_prices[_sku]
            _card["source_label"] = "MySQL · WBLink + MPStats"
'''



HOME_REDESIGN = r'''
    st.subheader(tr("Обзор за сегодня", "Today at a glance"))
    k1, k2, k3, k4, k5 = st.columns(5)
    render_home_metric(k1, "today_units", tr("Продано сегодня, шт.", "Units sold today"), f"{today_units:,}".replace(",", " "))
    render_home_metric(k2, "today_turnover", tr("Сумма продаж по данным Sale", "Recorded sales value"), f"{today_turnover:,.0f} ₽".replace(",", " "))
    render_home_metric(k3, "top_products", tr("Самый продаваемый товар · 30 дней", "Best-selling product · 30 days"), (f"{int(pd.to_numeric(top_30_detail.iloc[0]['units'], errors='coerce')):,}".replace(",", " ") if not top_30_detail.empty and pd.notna(pd.to_numeric(top_30_detail.iloc[0]['units'], errors='coerce')) else "—"))
    render_home_metric(k4, "today_products", tr("Товаров с продажами сегодня", "Products with sales today"), f"{today_products:,}".replace(",", " "))
    render_home_metric(k5, "in_stock", tr("Товаров в наличии", "Products in stock"), f"{products_in_stock:,}".replace(",", " "))

    st.divider()
    chart_col, attention_col = st.columns([1.8, 1], gap="large")
    with chart_col:
        with st.container(border=True):
            st.subheader(tr("Динамика продаж · 14 дней", "Sales trend · 14 days"))
            last_14_dates = pd.date_range(end=today, periods=14, freq="D")
            if daily_raw.empty:
                daily_14 = pd.DataFrame({"sale_date": last_14_dates, "units": 0})
            else:
                daily_14 = (
                    daily_raw[daily_raw["sale_date"].dt.date >= (today - timedelta(days=13))]
                    .groupby("sale_date", as_index=False)["units"].sum()
                )
                daily_14 = daily_14.set_index("sale_date").reindex(last_14_dates, fill_value=0)
                daily_14.index.name = "sale_date"
                daily_14 = daily_14.reset_index()
            daily_14["average_7d"] = pd.to_numeric(daily_14["units"], errors="coerce").fillna(0).rolling(7, min_periods=1).mean()
            home_fig = go.Figure()
            home_fig.add_trace(go.Bar(
                x=daily_14["sale_date"], y=daily_14["units"],
                name=tr("Продано, шт.", "Units sold"),
                marker=dict(color="#A8CDB8"),
                hovertemplate=tr("%{x|%d.%m}<br>Продано: %{y:,.0f} шт.<extra></extra>", "%{x|%d %b}<br>Units sold: %{y:,.0f}<extra></extra>"),
            ))
            home_fig.add_trace(go.Scatter(
                x=daily_14["sale_date"], y=daily_14["average_7d"],
                name=tr("Среднее за 7 дней", "7-day average"),
                mode="lines", line=dict(color="#005132", width=3),
                hovertemplate=tr("%{x|%d.%m}<br>Среднее: %{y:.1f}<extra></extra>", "%{x|%d %b}<br>7-day average: %{y:.1f}<extra></extra>"),
            ))
            home_fig.update_layout(
                height=330, template="plotly_white", hovermode="x unified",
                margin=dict(l=8, r=8, t=18, b=8),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                xaxis=dict(title=None, type="date", tickformat="%d.%m"),
                yaxis=dict(title=tr("Единицы", "Units"), rangemode="tozero"),
            )
            apply_20bar_chart_theme(home_fig)
            st.plotly_chart(home_fig, width="stretch", theme=None, config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})
            st.caption(tr("Сегодня включено и может быть неполным. Средняя линия — скользящее среднее за 7 дней.", "Today is included and may be incomplete. The line is a rolling 7-day average."))

    with attention_col:
        with st.container(border=True):
            st.subheader(tr("Требуют внимания", "Needs attention"))
            st.metric(tr("Товаров без остатка", "Products out of stock"), f"{products_without_stock:,}".replace(",", " "))
            if no_stock_detail_raw.empty:
                st.success(tr("Все товары имеют положительный остаток.", "All products have positive stock."))
            else:
                st.caption(tr("Первые товары без остатка в базе 20BAR", "First products with no stock in the 20BAR database"))
                for _, stock_row in no_stock_detail_raw.head(6).iterrows():
                    stock_code = str(stock_row.get("internal_id") or "—")
                    stock_name = str(stock_row.get("name") or "").strip()
                    stock_label = f"{stock_code} · {stock_name}" if stock_name else stock_code
                    st.markdown(f"- **{stock_code}** — {stock_name}" if stock_name else f"- **{stock_code}**")
                if len(no_stock_detail_raw) > 6:
                    st.caption(tr(f"И ещё {len(no_stock_detail_raw) - 6} товаров.", f"And {len(no_stock_detail_raw) - 6} more products."))
                if st.button(tr("Открыть список без остатка ↗", "View out-of-stock list ↗"), key="home_open_out_of_stock", width="stretch"):
                    show_home_metric_detail("out_of_stock")
            st.divider()
            st.caption(tr("Остатки берутся из Product.quantity в базе 20BAR, не из витрины Ozon.", "Stock is read from Product.quantity in the 20BAR database, not from the Ozon storefront."))
            stock_a, stock_b = st.columns(2)
            stock_a.metric(tr("Всего единиц", "Total units"), f"{total_stock_units:,}".replace(",", " "))
            stock_b.metric(tr("Всего товаров", "Tracked products"), f"{len(home_products):,}".replace(",", " "))

    st.divider()
    with st.container(border=True):
        st.subheader(tr("Самые продаваемые товары · Топ-20 · 30 полных дней", "Best-selling products · Top 20 · 30 complete days"))
        if top_30_detail.empty:
            st.info(tr("За последние 30 полных дней продаж не найдено.", "No sales found in the last 30 complete days."))
        else:
            top_rows = top_30_detail.head(20).copy()
            top_rows["units"] = pd.to_numeric(top_rows["units"], errors="coerce")
            max_units = max(float(top_rows["units"].max()), 1.0)
            for rank, (_, product_row) in enumerate(top_rows.iterrows(), start=1):
                product_code = str(product_row.get("product_id") or "—")
                product_name = str(product_row.get("name") or "").strip()
                units_value = pd.to_numeric(product_row.get("units"), errors="coerce")
                units = 0 if pd.isna(units_value) else int(units_value)
                turnover_value = pd.to_numeric(product_row.get("turnover"), errors="coerce")
                units_label = f"{units:,}".replace(",", " ")
                left, right = st.columns([4, 1])
                with left:
                    st.markdown(f"**{rank:02d} · {product_code}**  {product_name}")
                    st.progress(min(max(units / max_units, 0.0), 1.0))
                with right:
                    st.markdown(f"<div style='text-align:right;padding-top:5px;font-weight:700;color:#17432F'>{units_label} {tr('шт.', 'units')}</div>", unsafe_allow_html=True)
        st.caption(tr("Рейтинг рассчитан по сумме Sale.quantity за 30 завершённых календарных дней; сегодня не включено. Сумма продаж — Sale.price × Sale.quantity, не выплата Ozon и не прибыль.", "Ranked by summed Sale.quantity over the last 30 complete calendar days; today is excluded. Recorded value is Sale.price × Sale.quantity, not Ozon payout or profit."))

    st.caption(tr(
        f"Источник продаж: {', '.join(channel_choice)} · Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        f"Sales source: {', '.join(display_sales_source(source) for source in channel_choice)} · Updated: {datetime.now().strftime('%d %b %Y, %H:%M')}",
    ))

'''


def patch_app(app: str) -> str:
    version_anchor = 'APP_VERSION = "1.5.10"'
    app = replace_once(app, version_anchor, f'APP_VERSION = "{NEW_VERSION}"', "application version anchor")
    nav_pattern = re.compile(r"(?ms)^NAV_PAGES = \(\n.*?^\)\n")
    app, nav_count = nav_pattern.subn(
        'NAV_PAGES = (\n    "home",\n    "our_monitor",\n    "competitor_monitoring",\n    "settings",\n)\n',
        app, count=1
    )
    if nav_count != 1:
        raise SystemExit("Could not replace the navigation page registry.")
    app = replace_once(
        app,
        '        ("our_monitor", tr("📊 Наш мониторинг", "📊 Our Monitor")),\n',
        '        ("our_monitor", tr("📊 Наш мониторинг", "📊 Our Monitor")),\n'
        '        ("competitor_monitoring", tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitoring")),\n',
        "competitor navigation item",
    )
    competitor_items_pattern = re.compile(r"(?ms)^    competitor_items = \(\n.*?^    \)\n")
    app, menu_count = competitor_items_pattern.subn("", app, count=1)
    if menu_count != 1:
        raise SystemExit("Could not remove the legacy competitor navigation menu.")
    competitor_loop_pattern = re.compile(
        r"(?ms)^        for page, label in competitor_items:\n.*?^        st\.divider\(\)\n"
    )
    app, loop_count = competitor_loop_pattern.subn("", app, count=1)
    if loop_count != 1:
        raise SystemExit("Could not remove the legacy competitor navigation buttons.")
    app = app.replace(
        "def render_main_navigation(cfg: dict[str, str | int], unread_alerts: int = 0) -> None:",
        "def render_main_navigation(cfg: dict[str, str | int]) -> None:",
        1,
    )
    old_nav_call = (
        "unread_alerts_count = get_competitor_unread_alerts_count(db_cache_key, engine)\n"
        "render_main_navigation(cfg, unread_alerts_count)"
    )
    app = replace_once(app, old_nav_call, "render_main_navigation(cfg)", "main navigation call")

    start_marker = "# ----------------------------- 6 Competitor Monitor Pages"
    end_marker = "# Our Monitor keeps its three original tabs."
    start = app.find(start_marker)
    end = app.find(end_marker, start + 1)
    if start < 0 or end < 0:
        raise SystemExit("Could not isolate the legacy competitor pages.")
    app = app[:start] + COMPETITOR_PAGE + "\n\n" + app[end:]

    home_card_pattern = re.compile(r"(?ms)^    with entry_right:\n.*?(?=^    home_products =)")
    home_card = r'''    with entry_right:
        with st.container(border=True):
            st.markdown(f"**🔎 {tr('Мониторинг конкурентов', 'Competitor Monitoring')}**")
            st.write(tr(
                "Сравнение карточек конкурентов с выбранной карточкой 20BAR по данным MPStats.",
                "Compare competitor cards against a selected 20BAR card using MPStats data.",
            ))
            c_r1, c_r2 = st.columns([1.2, 1.4])
            c_r1.caption(tr("WBLink + MPStats · только чтение", "WBLink + MPStats · read-only"))
            with c_r2:
                st.button(
                    tr("Открыть мониторинг →", "Open monitoring →"),
                    key="home_open_mpstats_competitors",
                    on_click=go_to_page,
                    args=("competitor_monitoring",),
                    width="stretch",
                )

'''
    app, home_card_count = home_card_pattern.subn(lambda _match: home_card, app, count=1)
    if home_card_count != 1:
        raise SystemExit("Could not replace the Home competitor card.")

    home_display_pattern = re.compile(
        r'(?ms)^    st\.subheader\(tr\("Сводка за сегодня".*?(?=^if nav_page == "home":\n    st\.stop\(\))'
    )
    app, home_display_count = home_display_pattern.subn(lambda _match: HOME_REDESIGN + "\n", app, count=1)
    if home_display_count != 1:
        raise SystemExit("Could not replace the legacy Home dashboard layout.")
    app = replace_function(
        app, "fetch_ozon_public_card",
        'def fetch_ozon_public_card(sku_or_url: str) -> dict:\n'
        '    """Disabled: competitor card data is supplied by the MPStats database."""\n'
        '    return {"live_status": "disabled", "error": "Use MPStats o_sellers_product."}',
    )
    app = replace_function(
        app, "fetch_ozon_public_search",
        'def fetch_ozon_public_search(query_text: str) -> dict:\n'
        '    """Disabled: Ozon catalog scraping is no longer used by this dashboard."""\n'
        '    return {"status": "disabled", "items": [], "error": "Use MPStats o_sellers_product."}',
    )
    helper_anchor = "\ndef make_product_label("
    app = replace_once(app, helper_anchor, "\n" + MPSTATS_HELPER + "\n" + CARD_PRICE_HELPER + helper_anchor, "MPStats query helper insertion")
    lookup_return_anchor = '    return {\n        "cards": cards,'
    app = replace_once(app, lookup_return_anchor, CARD_PRICE_ENRICHMENT_CALL + lookup_return_anchor, "WBLink MPStats card price enrichment")
    forbidden = (
        "class _OzonPlaywrightWorker",
        "_fetch_ozon_product_with_playwright(sku)",
        'channel="msedge"',
    )
    for token in forbidden:
        if token in app:
            raise SystemExit(f"Unexpected active parser code remains: {token}")
    app = app.replace("</style>", "\n      /* 20BAR brand refresh — shared visual system across every dashboard page */\n      :root, .stApp, [data-testid=\"stAppViewContainer\"] {\n        color-scheme: light !important;\n        --primary-color: #005132 !important;\n        --background-color: #F4F7F5 !important;\n        --secondary-background-color: #FFFFFF !important;\n        --text-color: #172923 !important;\n      }\n      [data-testid=\"stAppViewContainer\"], [data-testid=\"stMain\"], .main {\n        background: #F4F7F5 !important;\n        color: #172923 !important;\n      }\n      [data-testid=\"stHeader\"] {\n        background: rgba(244,247,245,.94) !important;\n        border-bottom: 1px solid #E5ECE8 !important;\n        backdrop-filter: blur(10px);\n      }\n      .block-container {\n        max-width: 1480px !important;\n        padding-top: 2.5rem !important;\n        padding-bottom: 3rem !important;\n      }\n      [data-testid=\"stMain\"] h1, [data-testid=\"stMain\"] h2,\n      [data-testid=\"stMain\"] h3, [data-testid=\"stMain\"] h4 {\n        color: #142B21 !important;\n        letter-spacing: -.025em !important;\n        font-weight: 680 !important;\n      }\n      .page-header-title {\n        font-size: 1.9rem !important;\n        color: #142B21 !important;\n        letter-spacing: -.035em !important;\n        font-weight: 750 !important;\n      }\n      .page-header-sub {\n        color: #60736A !important;\n        font-size: .92rem !important;\n        line-height: 1.55 !important;\n        max-width: 880px;\n      }\n      [data-testid=\"stSidebar\"], [data-testid=\"stSidebar\"] > div:first-child {\n        background: #073B2B !important;\n        border-right: 1px solid #174C3A !important;\n      }\n      [data-testid=\"stSidebar\"] [data-testid=\"stSidebarContent\"] {\n        padding: 1.15rem .85rem !important;\n      }\n      [data-testid=\"stSidebar\"] p, [data-testid=\"stSidebar\"] label,\n      [data-testid=\"stSidebar\"] [data-testid=\"stMarkdownContainer\"],\n      [data-testid=\"stSidebar\"] [data-testid=\"stMarkdownContainer\"] * {\n        color: #DCEBE3 !important;\n      }\n      [data-testid=\"stSidebar\"] h1, [data-testid=\"stSidebar\"] h2,\n      [data-testid=\"stSidebar\"] h3, [data-testid=\"stSidebar\"] strong {\n        color: #FFFFFF !important;\n      }\n      .sidebar-brand {\n        background: rgba(255,255,255,.07) !important;\n        border: 1px solid rgba(255,255,255,.12) !important;\n        border-radius: 15px !important;\n        padding: 14px 15px !important;\n        margin: 0 0 1.1rem !important;\n      }\n      .sidebar-brand-icon {\n        background: #005132 !important;\n        border: 1px solid rgba(255,255,255,.2) !important;\n        border-radius: 10px !important;\n      }\n      .sidebar-brand-text {\n        color: #FFFFFF !important;\n        font-size: 1.35rem !important;\n        font-weight: 800 !important;\n        letter-spacing: -.045em !important;\n      }\n      [data-testid=\"stSidebar\"] button {\n        border-radius: 10px !important;\n        min-height: 2.55rem !important;\n        font-weight: 600 !important;\n        transition: background .15s ease, border-color .15s ease !important;\n      }\n      [data-testid=\"stSidebar\"] button[kind=\"primary\"] {\n        background: #FFFFFF !important;\n        color: #075238 !important;\n        border: 1px solid #FFFFFF !important;\n        box-shadow: 0 2px 8px rgba(0,0,0,.08) !important;\n      }\n      [data-testid=\"stSidebar\"] button[kind=\"secondary\"] {\n        background: transparent !important;\n        color: #E5F0E9 !important;\n        border: 1px solid transparent !important;\n      }\n      [data-testid=\"stSidebar\"] button[kind=\"secondary\"]:hover {\n        background: rgba(255,255,255,.09) !important;\n        border-color: rgba(255,255,255,.12) !important;\n      }\n      [data-testid=\"stSidebar\"] [data-baseweb=\"select\"] > div,\n      [data-testid=\"stSidebar\"] [data-baseweb=\"input\"] > div,\n      [data-testid=\"stSidebar\"] input {\n        background: #104A36 !important;\n        border-color: #28644D !important;\n        color: #FFFFFF !important;\n        border-radius: 10px !important;\n      }\n      [data-testid=\"stSidebar\"] [data-testid=\"stCaptionContainer\"] *,\n      [data-testid=\"stSidebar\"] .stCaption { color: #A9C6B7 !important; }\n      [data-testid=\"stSidebar\"] hr { border-color: rgba(255,255,255,.13) !important; }\n      [data-testid=\"stMetric\"], .preview-kpi-card {\n        background: #FFFFFF !important;\n        border: 1px solid #E2EBE5 !important;\n        border-radius: 15px !important;\n        padding: 15px 17px !important;\n        box-shadow: 0 2px 8px rgba(20,55,38,.035) !important;\n      }\n      [data-testid=\"stMetric\"] label, [data-testid=\"stMetricLabel\"] {\n        color: #63766B !important;\n        font-weight: 600 !important;\n      }\n      [data-testid=\"stMetricValue\"] {\n        color: #153D2B !important;\n        font-weight: 750 !important;\n        letter-spacing: -.03em !important;\n      }\n      .preview-kpi-card { border-radius: 16px !important; padding: 17px !important; }\n      .preview-kpi-icon { border-radius: 12px !important; }\n      .preview-kpi-value { color: #153D2B !important; font-weight: 750 !important; }\n      [data-testid=\"stVerticalBlockBorderWrapper\"] {\n        background: #FFFFFF !important;\n        border: 1px solid #E2EBE5 !important;\n        border-radius: 16px !important;\n        box-shadow: 0 2px 9px rgba(20,55,38,.035) !important;\n      }\n      [data-testid=\"stExpander\"] {\n        border: 1px solid #E2EBE5 !important;\n        border-radius: 13px !important;\n        background: #FFFFFF !important;\n      }\n      [data-testid=\"stTabs\"] [role=\"tab\"] {\n        color: #234C38 !important;\n        background: #E8F0EB !important;\n        border: 1px solid #B7CBBE !important;\n        border-radius: 9px 9px 0 0 !important;\n        font-weight: 700 !important;\n        opacity: 1 !important;\n      }\n      [data-testid=\"stTabs\"] [role=\"tab\"]:hover {\n        color: #103D29 !important; background: #D7E7DD !important;\n      }\n      [data-testid=\"stTabs\"] [role=\"tab\"][aria-selected=\"true\"] {\n        color: #FFFFFF !important;\n        background: #005132 !important;\n        border-color: #005132 !important;\n        box-shadow: inset 0 -3px 0 #A8D5B8 !important;\n      }\n      [data-testid=\"stTabs\"] [role=\"tab\"][aria-selected=\"true\"] * { color: #FFFFFF !important; }\n      [data-baseweb=\"tab-highlight\"] { background: #005132 !important; height: 3px !important; }\n      [data-testid=\"stTabs\"] [data-baseweb=\"tab-border\"] { background: #B7CBBE !important; }\n      [data-testid=\"stMain\"] button[kind=\"primary\"] {\n        background: #005132 !important;\n        border: 1px solid #005132 !important;\n        color: #FFFFFF !important;\n        border-radius: 10px !important;\n        font-weight: 650 !important;\n      }\n      [data-testid=\"stMain\"] button[kind=\"primary\"]:hover {\n        background: #006641 !important;\n        border-color: #006641 !important;\n      }\n      [data-testid=\"stMain\"] button[kind=\"secondary\"] {\n        border-radius: 10px !important;\n        border-color: #D5E2DA !important;\n        color: #234C38 !important;\n      }\n      [data-baseweb=\"input\"] > div, [data-baseweb=\"select\"] > div,\n      [data-testid=\"stDateInput\"] input, [data-testid=\"stTextArea\"] textarea {\n        border-radius: 10px !important;\n        border-color: #D5E2DA !important;\n      }\n      [data-testid=\"stDataFrame\"] {\n        border: 1px solid #E2EBE5 !important;\n        border-radius: 12px !important;\n        overflow: hidden !important;\n      }\n      [data-testid=\"stAlert\"] { border-radius: 12px !important; }\n      [data-testid=\"stCaptionContainer\"], .stCaption {\n        color: #687B70 !important;\n      }\n      a { color: #006341 !important; }\n      a:hover { color: #003F2A !important; }\n      @media (max-width: 768px) {\n        .block-container { padding-top: 1.25rem !important; }\n        .page-header-title { font-size: 1.55rem !important; }\n      }\n" + "</style>", 1);
    app = app.replace("</style>", """
      /* 20BAR accessibility pass: explicit contrast for every Streamlit button state */
      [data-testid="stMain"] button,
      [data-testid="stSidebar"] button,
      [role="dialog"] button,
      [data-testid="stPopover"] button {
        font-weight: 650 !important;
        text-shadow: none !important;
        opacity: 1 !important;
      }
      [data-testid="stMain"] button[kind="primary"],
      [data-testid="stMain"] button[kind="primary"]:hover,
      [data-testid="stMain"] button[kind="primary"]:focus,
      [data-testid="stMain"] button[kind="primary"]:active {
        background: #005132 !important;
        color: #FFFFFF !important;
        border: 1px solid #005132 !important;
      }
      [data-testid="stMain"] button[kind="secondary"],
      [data-testid="stMain"] button[kind="secondary"]:hover,
      [data-testid="stMain"] button[kind="secondary"]:focus,
      [data-testid="stMain"] button[kind="secondary"]:active {
        background: #FFFFFF !important;
        color: #17432F !important;
        border: 1px solid #9BB5A6 !important;
      }
      [data-testid="stSidebar"] button[kind="primary"],
      [data-testid="stSidebar"] button[kind="primary"]:hover,
      [data-testid="stSidebar"] button[kind="primary"]:focus {
        background: #FFFFFF !important;
        color: #06452F !important;
        border: 1px solid #FFFFFF !important;
      }
      [data-testid="stSidebar"] button[kind="secondary"],
      [data-testid="stSidebar"] button[kind="secondary"]:hover,
      [data-testid="stSidebar"] button[kind="secondary"]:focus {
        background: #104A36 !important;
        color: #FFFFFF !important;
        border: 1px solid #6F9A83 !important;
      }
      button:disabled, button[disabled],
      [data-testid="stMain"] button:disabled,
      [data-testid="stSidebar"] button:disabled {
        background: #E8EEEA !important;
        color: #53665B !important;
        border: 1px solid #B9C9BF !important;
        opacity: 1 !important;
        cursor: not-allowed !important;
      }
      button:focus-visible, [role="button"]:focus-visible {
        outline: 3px solid #A86600 !important;
        outline-offset: 3px !important;
        box-shadow: 0 0 0 2px #FFFFFF !important;
      }
      @media (prefers-contrast: more) {
        button, [role="button"] {
          border-width: 2px !important;
          text-decoration-thickness: 2px !important;
        }
      }
      @media (forced-colors: active) {
        button, [role="button"] {
          border: 2px solid ButtonText !important;
          color: ButtonText !important;
          background: ButtonFace !important;
          forced-color-adjust: auto !important;
        }
      }
""" + "</style>", 1)
    compile(app, "app.py", "exec")
    return app






def patch_update_utils(source: str) -> str:
    """Replace manifest retrieval with a cache-busting, no-cache request."""
    lines = source.splitlines()
    future_index = next(
        (i for i, line in enumerate(lines) if line.startswith("from __future__ import ")),
        -1,
    )
    insert_at = future_index + 1 if future_index >= 0 else 0
    lines[insert_at:insert_at] = [
        "import time",
        "import urllib.parse",
        "import urllib.request",
    ]
    source = chr(10).join(lines) + chr(10)

    replacement = '''def fetch_update_manifest(manifest_url: str, timeout: int = 15) -> dict[str, Any]:
    """Fetch and validate the latest update manifest, bypassing CDN caches."""
    url = _require_https(manifest_url, "Manifest URL")
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query.append(("_20bar_refresh", str(time.time_ns())))
    fresh_url = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query), parts.fragment)
    )
    request = urllib.request.Request(
        fresh_url,
        headers={
            "User-Agent": "20BAR-Ozon-Monitor-Updater/1.1",
            "Accept": "application/json",
            "Cache-Control": "no-cache, no-store, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read(MAX_MANIFEST_BYTES + 1)
    if len(payload) > MAX_MANIFEST_BYTES:
        raise ValueError("Update manifest is unexpectedly large.")
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Update manifest is not valid UTF-8 JSON.") from exc
    if not isinstance(data, dict):
        raise ValueError("Update manifest must be a JSON object.")

    version = str(data.get("version", "")).strip()
    parse_version(version)
    download_url = _require_https(data.get("download_url", ""), "Download URL")
    sha256 = str(data.get("sha256", "")).strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError("Manifest must contain a 64-character SHA-256 checksum.")

    return {
        "version": version,
        "download_url": download_url,
        "sha256": sha256,
        "release_notes": str(data.get("release_notes", "")).strip(),
        "release_notes_ru": str(data.get("release_notes_ru", "")).strip(),
        "release_notes_en": str(data.get("release_notes_en", "")).strip(),
    }
'''
    source = replace_function(source, "fetch_update_manifest", replacement)
    compile(source, "update_utils.py", "exec")
    if "_20bar_refresh" not in source or "no-cache, no-store" not in source:
        raise SystemExit("Manifest cache-bypass validation failed.")
    return source


def main() -> None:
    source_url = (
        f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/"
        "20BAR_Ozon_Monitor_Update.zip"
    )
    source_data = get_bytes(source_url)
    digest = hashlib.sha256(source_data).hexdigest()
    if digest.lower() != SOURCE_SHA256.lower():
        raise SystemExit(f"Source ZIP SHA-256 mismatch: expected {SOURCE_SHA256}, got {digest}")

    with zipfile.ZipFile(io.BytesIO(source_data), "r") as src:
        if set(src.namelist()) != FILES:
            raise SystemExit(f"Unexpected source ZIP contents: {sorted(src.namelist())}")
        if src.testzip():
            raise SystemExit("Source ZIP CRC validation failed.")
        members = {name: src.read(name) for name in FILES}

    app = members["app.py"].decode("utf-8")
    members["app.py"] = patch_app(app).encode("utf-8")
    update_utils = members["update_utils.py"].decode("utf-8")
    members["update_utils.py"] = patch_update_utils(update_utils).encode("utf-8")

    output = Path("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(FILES):
            dst.writestr(name, members[name])

    with zipfile.ZipFile(output, "r") as check:
        if set(check.namelist()) != FILES or check.testzip():
            raise SystemExit("Built ZIP failed inventory or CRC validation.")
        built_app = check.read("app.py").decode("utf-8")
        compile(built_app, "app.py", "exec")
        assert f'APP_VERSION = "{NEW_VERSION}"' in built_app
        assert "load_mpstats_competitor_rows" in built_app
        assert "o_sellers_product" in built_app
        assert "SELECT * FROM o_sellers_product" in built_app
        assert "WHERE TRIM(CAST(" in built_app
        assert "WBLink AS w INNER JOIN o_sellers_product" not in built_app
        assert "competitor_monitoring" in built_app
        assert "price_delta_pct_num" in built_app
        assert "load_mpstats_ozon_card_prices" in built_app
        assert "WBLink + MPStats" in built_app
        assert "st.container(border=True)" in built_app
        assert "st.dataframe(competitor_table" not in built_app
        assert '_seller_key"].eq("20bar")' in built_app
        assert "competitor_parser" not in built_app
        assert "competitor_overview" not in built_app
        assert "class _OzonPlaywrightWorker" not in built_app
        assert "playwright" not in check.read("requirements.txt").decode("utf-8").lower()

    archive_hash = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": archive_hash,
        "release_notes": "v1.5.28: Redesigns the Home dashboard with a four-metric overview, 14-day sales trend, stock attention panel, and 30-day product leaderboard. Preserves Our Monitor and the dedicated MPStats Competitor Monitoring page. Recorded sales value is Sale.price × Sale.quantity, not Ozon payout or profit. Read-only; no database writes.",
        "release_notes_ru": "v1.5.28: Переработана главная панель: четыре ключевых показателя, динамика продаж за 14 дней, блок внимания по остаткам и рейтинг товаров за 30 полных дней. Сохранены Наш мониторинг и отдельная страница сравнения конкурентов MPStats. Сумма продаж рассчитывается как Sale.price × Sale.quantity и не является выплатой Ozon или прибылью. Только чтение, без записи в БД.",
        "release_notes_en": "v1.5.28: Redesigns the Home dashboard with a four-metric overview, 14-day sales trend, stock attention panel, and 30-day product leaderboard. Preserves Our Monitor and the separate MPStats Competitor Monitoring page. Recorded sales value is Sale.price × Sale.quantity, not Ozon payout or profit. Read-only; no database writes.",
    }
    Path("latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built v{NEW_VERSION}; SHA-256={archive_hash}")


if __name__ == "__main__":
    main()
