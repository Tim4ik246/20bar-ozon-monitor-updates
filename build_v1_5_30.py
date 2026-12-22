#!/usr/bin/env python3
"""Build v1.5.30 with read-only, human-reviewed pricing suggestions."""
from __future__ import annotations

import hashlib
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
SOURCE_COMMIT = "86160f9e6a3077756e133d4214766162d2a16aa1"
SOURCE_SHA256 = "a7586915db6d7f0bed071bd528f91b6d8251ce5473cc75ca674d73dd0330fa7a"
NEW_VERSION = "1.5.30"
FILES = {"app.py", "update_utils.py", "requirements.txt", "Run_20BAR.bat", "Update_20BAR.ps1"}


def get_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "20BAR-Release-Builder/1.0", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label}; found {count}.")
    return source.replace(old, new, 1)


def pricing_page() -> str:
    return r'''
# ----------------------------- Pricing Suggestions -----------------------------
if nav_page == "pricing_suggestions":
    render_page_header(
        tr("Рекомендации по ценам", "Pricing Suggestions"),
        tr(
            "Только текстовые предложения на основе Product.price, ozon_card_price, продаж и нашего остатка. Цены не меняются автоматически.",
            "Text-only suggestions using Product.price, ozon_card_price, sales and our stock. Prices are never changed automatically.",
        ),
    )
    if products.empty or "internal_id" not in products.columns:
        st.info(tr("Список товаров Product недоступен.", "The Product list is unavailable."))
        st.stop()

    product_rows = products.dropna(subset=["internal_id"]).drop_duplicates(subset=["internal_id"]).copy()
    product_ids = sorted(
        str(value).strip() for value in product_rows["internal_id"].tolist()
        if str(value).strip()
    )
    product_lookup = {
        str(row.get("internal_id")): {"name": row.get("name"), "price": row.get("price")}
        for _, row in product_rows.iterrows()
    }
    if not product_ids:
        st.info(tr("В таблице Product нет товаров для выбора.", "There are no products to select."))
        st.stop()

    selected_product = st.selectbox(
        tr("Товар 20BAR", "20BAR product"),
        options=product_ids,
        format_func=lambda value: make_product_label(value, product_lookup),
        key="pricing_suggestions_product",
    )
    selected_rows = product_rows[
        product_rows["internal_id"].astype(str).str.strip().eq(str(selected_product))
    ]
    if selected_rows.empty:
        st.warning(tr("Товар не найден в текущем списке Product.", "The product was not found in the current Product list."))
        st.stop()
    product_row = selected_rows.iloc[0]
    product_price = _clean_price_number(product_row.get("price"))
    own_stock = _clean_price_number(product_row.get("current_stock"))

    with st.spinner(tr("Загружаю снимок MPStats...", "Loading the MPStats snapshot...")):
        mpstats_rows, mpstats_error = load_mpstats_competitor_rows(
            db_cache_key, engine, selected_product
        )
    if mpstats_error:
        st.error(tr(
            f"Не удалось прочитать MPStats: {mpstats_error}",
            f"Could not read MPStats: {mpstats_error}",
        ))
        st.stop()
    if mpstats_rows.empty:
        st.info(tr(
            f"В o_sellers_product нет строк для {selected_product}.",
            f"No o_sellers_product rows were found for {selected_product}.",
        ))
        st.stop()
    if not {"id", "seller"}.issubset(set(mpstats_rows.columns)):
        st.error(tr(
            "В o_sellers_product отсутствует столбец id или seller.",
            "o_sellers_product is missing the id or seller column.",
        ))
        st.stop()

    cards = mpstats_rows.copy()
    cards["seller"] = cards["seller"].fillna("").astype(str).str.strip()
    cards["_seller_key"] = cards["seller"].str.casefold()
    cards["_card_id"] = cards["id"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    cards = cards[cards["_card_id"].ne("")].drop_duplicates(
        subset=["_seller_key", "_card_id"], keep="first"
    ).copy()
    if "ozon_card_price" in cards.columns:
        cards["ozon_card_price_num"] = pd.to_numeric(cards["ozon_card_price"], errors="coerce")
    else:
        cards["ozon_card_price_num"] = pd.Series(index=cards.index, dtype="float64")

    our_cards = cards[cards["_seller_key"].eq("20bar")].copy()
    competitor_cards = cards[~cards["_seller_key"].eq("20bar")].copy()
    if our_cards.empty:
        st.warning(tr(
            "Не найдена наша карточка с seller = 20BAR. Без неё нельзя корректно определить позицию по ozon_card_price.",
            "No 20BAR listing (seller = 20BAR) was found. Without it, ranking by ozon_card_price cannot be calculated.",
        ))
        st.stop()

    our_cards = our_cards.sort_values("_card_id")
    own_ids = our_cards["_card_id"].tolist()
    own_labels = {}
    for _, own_row in our_cards.iterrows():
        card_title = str(own_row.get("name") or "").strip()
        card_price = own_row.get("ozon_card_price_num")
        card_price_text = "—" if pd.isna(card_price) else f"{float(card_price):,.0f} ₽".replace(",", " ")
        own_labels[str(own_row["_card_id"])] = f"{own_row['_card_id']} · {card_title[:60]} · {card_price_text}"

    selected_own_id = st.selectbox(
        tr("Наша карточка для сравнения", "Our listing to compare"),
        options=own_ids,
        format_func=lambda value: own_labels.get(str(value), str(value)),
        key=f"pricing_own_card_{re.sub(r'[^A-Za-z0-9_-]', '_', selected_product)}",
    )
    own_row = our_cards[our_cards["_card_id"].eq(str(selected_own_id))].iloc[0]
    own_card_price = _clean_price_number(own_row.get("ozon_card_price_num"))

    # Sale is aggregated by product/day. Use the last 7 complete calendar days only.
    sales_7d = None
    if isinstance(daily_raw, pd.DataFrame) and {"product_id", "sale_date", "units"}.issubset(daily_raw.columns):
        sales_for_product = daily_raw[
            daily_raw["product_id"].astype(str).str.strip().eq(str(selected_product))
        ].copy()
        sales_for_product["sale_date"] = pd.to_datetime(
            sales_for_product["sale_date"], errors="coerce"
        ).dt.normalize()
        sales_for_product["units"] = pd.to_numeric(
            sales_for_product["units"], errors="coerce"
        ).fillna(0)
        today_for_sales = pd.Timestamp(date.today()).normalize()
        start_for_sales = today_for_sales - pd.Timedelta(days=7)
        recent_sales = sales_for_product[
            sales_for_product["sale_date"].ge(start_for_sales)
            & sales_for_product["sale_date"].lt(today_for_sales)
        ]
        sales_7d = float(recent_sales["units"].sum())

    competitor_rows = competitor_cards.copy()
    competitor_rows["balance_num"] = (
        pd.to_numeric(competitor_rows["balance"], errors="coerce")
        if "balance" in competitor_rows.columns
        else pd.Series(index=competitor_rows.index, dtype="float64")
    )
    competitor_rows = competitor_rows[
        competitor_rows["ozon_card_price_num"].gt(0)
        & (competitor_rows["balance_num"].isna() | competitor_rows["balance_num"].gt(0))
    ].copy()

    recommendation = make_recommendation(
        current_price=product_price,
        own_ozon_card_price=own_card_price,
        own_stock=own_stock,
        sales_7d=sales_7d,
        competitor_rows=competitor_rows.to_dict("records"),
    )

    def _pricing_money(value):
        return "—" if value is None or pd.isna(value) else f"{float(value):,.0f} ₽".replace(",", " ")

    rank_label = "—" if recommendation["competitor_rank"] is None else f'{recommendation["competitor_rank"]} / {recommendation["eligible_competitor_count"] + 1}'
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(tr("Product.price", "Product.price"), _pricing_money(product_price))
    k2.metric(tr("Наша ozon_card_price", "Our ozon_card_price"), _pricing_money(own_card_price))
    k3.metric(tr("Позиция по Ozon Card", "Ozon Card rank"), rank_label)
    k4.metric(tr("Продажи за 7 полных дней", "Sales in last 7 complete days"), "—" if sales_7d is None else f"{sales_7d:,.0f}".replace(",", " "))

    s1, s2, s3 = st.columns(3)
    s1.metric(tr("Наш остаток Product.quantity", "Our Product.quantity stock"), _pricing_money(own_stock))
    s2.metric(tr("4-я цена конкурента", "4th competitor price"), _pricing_money(recommendation["fourth_cheapest_competitor_price"]))
    s3.metric(tr("Карточек конкурентов в сравнении", "Competitor listings compared"), str(recommendation["eligible_competitor_count"]))

    action = recommendation["action"]
    if recommendation["blockers"]:
        reason_text = tr(
            "Недостаточно подтверждённых данных. Цену пока оставить без изменений.",
            "There is not enough verified data. Keep the current price for now.",
        )
    elif own_stock is not None and own_stock <= 0:
        reason_text = tr(
            "Наш остаток равен нулю. Изменение цены сейчас не предлагается.",
            "Our own stock is zero. No price change is suggested right now.",
        )
    elif action == "increase":
        reason_text = tr(
            f"За последние 7 полных дней было {sales_7d:.0f} продаж, а наш остаток ниже 10 единиц. Можно рассмотреть повышение.",
            f"There were {sales_7d:.0f} sales in the last 7 complete days while our stock is below 10 units. Consider an increase.",
        )
    elif action == "decrease":
        reason_text = tr(
            "Наша карточка Ozon Card дороже как минимум четырёх доступных карточек конкурентов. Можно рассмотреть снижение.",
            "Our Ozon Card listing is more expensive than at least four available competitor listings. Consider a decrease.",
        )
    elif recommendation["competitor_rank"] is not None and recommendation["competitor_rank"] <= 4 and sales_7d is not None and sales_7d >= 7:
        reason_text = tr(
            "Наша карточка уже входит в топ-4, а продажи за неделю сильные. Рекомендуется оставить цену.",
            "Our listing is already in the top four and weekly sales are strong. Keep the current price.",
        )
    else:
        reason_text = tr(
            "Текущая позиция и данные продаж не дают достаточного основания менять цену.",
            "The current market position and sales data do not provide a strong reason to change the price.",
        )

    if action == "increase":
        suggested_price = recommendation["recommended_price"]
        change_label = f"+{abs(recommendation['change_pct']):.2f}%"
        st.success(tr("ПРЕДЛОЖЕНИЕ: РАССМОТРЕТЬ ПОВЫШЕНИЕ", "SUGGESTION: CONSIDER AN INCREASE"))
    elif action == "decrease":
        suggested_price = recommendation["recommended_price"]
        change_label = f"{recommendation['change_pct']:.2f}%"
        st.warning(tr("ПРЕДЛОЖЕНИЕ: РАССМОТРЕТЬ СНИЖЕНИЕ", "SUGGESTION: CONSIDER A DECREASE"))
    else:
        suggested_price = recommendation["recommended_price"]
        change_label = "0.00%" if recommendation["change_pct"] is not None else "—"
        st.info(tr("ПРЕДЛОЖЕНИЕ: ОСТАВИТЬ ЦЕНУ", "SUGGESTION: KEEP THE PRICE"))

    with st.container(border=True):
        st.subheader(tr("Текстовая рекомендация", "Text recommendation"))
        st.write(reason_text)
        r1, r2 = st.columns(2)
        r1.metric(tr("Текущая Product.price", "Current Product.price"), _pricing_money(product_price))
        r2.metric(tr("Предлагаемая Product.price", "Suggested Product.price"), _pricing_money(suggested_price), delta=change_label)
        localized_suggestion = tr(
            f"{action.upper()}: {reason_text} Product.price: {_pricing_money(product_price)} → {_pricing_money(suggested_price)} ({change_label}). Это только предложение для ручного рассмотрения; автоматическое изменение цены не выполняется.",
            f"{action.upper()}: {reason_text} Product.price: {_pricing_money(product_price)} → {_pricing_money(suggested_price)} ({change_label}). This is a manual suggestion only; no price is changed automatically.",
        )
        st.text_area(
            tr("Текст для копирования", "Text to copy"),
            value=localized_suggestion,
            height=130,
            key=f"pricing_suggestion_copy_{re.sub(r'[^A-Za-z0-9_-]', '_', selected_product)}",
        )
        st.caption(tr(
            "Базовая цена для суммы предложения — Product.price. Рейтинг карточек рассчитывается только по ozon_card_price. Никакие цены, настройки акций или записи базы данных не изменяются.",
            "The suggested amount is based on Product.price. Listing rank uses ozon_card_price only. No prices, promotion settings, or database records are changed.",
        ))

    if recommendation["warnings"]:
        with st.expander(tr("Предупреждения и ограничения данных", "Data warnings and limitations"), expanded=True):
            for warning in recommendation["warnings"]:
                st.warning(warning)

    st.subheader(tr("Карточки конкурентов, учтённые в сравнении", "Competitor listings used in the comparison"))
    if competitor_rows.empty:
        st.info(tr("Нет доступных карточек конкурентов с корректной ценой и положительным/неизвестным остатком.", "No competitor listings have a valid card price and positive/unknown stock."))
    else:
        display_columns = [
            column for column in ("seller", "name", "ozon_card_price", "balance", "sales", "url")
            if column in competitor_rows.columns
        ]
        competitor_display = competitor_rows.sort_values("ozon_card_price_num", na_position="last")
        st.dataframe(
            competitor_display[display_columns].rename(columns={
                "seller": tr("Продавец", "Seller"),
                "name": tr("Карточка", "Listing"),
                "ozon_card_price": "ozon_card_price · ₽",
                "balance": tr("Остаток", "Stock"),
                "sales": tr("Продажи MPStats", "MPStats sales"),
                "url": "Ozon URL",
            }),
            width="stretch",
            hide_index=True,
        )
    st.caption(tr(
        "Источник: o_sellers_product (MPStats) и существующие таблицы Product / Sale. Продажи считаются по Sale.quantity за 7 завершённых календарных дней. Неизвестный остаток конкурента сохраняется с предупреждением; нулевой остаток исключается.",
        "Sources: o_sellers_product (MPStats) and the existing Product / Sale tables. Sales use Sale.quantity over the last 7 complete calendar days. Competitor listings with unknown stock are retained with a warning; zero-stock listings are excluded.",
    ))
    st.info(tr(
        "Это помощник для подготовки текстовых предложений. Он не меняет цены, не отправляет запросы в Ozon и не записывает изменения в базу данных.",
        "This is a helper for preparing text suggestions. It does not change prices, send price requests to Ozon, or write changes to the database.",
    ))
    st.stop()
'''


def patch_app(app: str, logic_source: str) -> str:
    app = replace_once(app, 'APP_VERSION = "1.5.28"', f'APP_VERSION = "{NEW_VERSION}"', "application version")
    nav_registry = '''NAV_PAGES = (
    "home",
    "our_monitor",
    "competitor_monitoring",
    "settings",
)
'''
    nav_registry_new = '''NAV_PAGES = (
    "home",
    "our_monitor",
    "competitor_monitoring",
    "pricing_suggestions",
    "settings",
)
'''
    app = replace_once(app, nav_registry, nav_registry_new, "navigation registry")
    nav_item = '        ("competitor_monitoring", tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitoring")),\n'
    app = replace_once(
        app,
        nav_item,
        nav_item + '        ("pricing_suggestions", tr("💡 Рекомендации по ценам", "💡 Pricing Suggestions")),\n',
        "pricing suggestions navigation item",
    )
    app = replace_once(app, "\ndef tr(", "\n" + logic_source.rstrip() + "\n\n\ndef tr(", "pricing logic insertion")
    page_anchor = "# Our Monitor keeps its three original tabs."
    app = replace_once(app, page_anchor, pricing_page().rstrip() + "\n\n" + page_anchor, "pricing suggestions page insertion")

    # Preserve the pending v1.5.29 fixes: MPStats fallback price and selected-sidebar text contrast.
    old_price = '''    cur_p = _clean_price_number(card.get("current_price"))
    card_p = _clean_price_number(card.get("ozon_card_price"))
    old_p = _clean_price_number(card.get("old_price"))'''
    new_price = '''    cur_p = _clean_price_number(card.get("current_price"))
    card_p = _clean_price_number(card.get("ozon_card_price"))
    # MPStats is the trusted fallback when live Ozon buyer-price retrieval is unavailable.
    display_price = cur_p if cur_p and cur_p > 0 else card_p
    old_p = _clean_price_number(card.get("old_price"))'''
    app = replace_once(app, old_price, new_price, "Ozon card price block")
    old_status = '''    if cur_p:
        cur_txt = f"{cur_p:,.0f} ₽".replace(",", " ")
    elif card.get("live_status") == "blocked":'''
    new_status = '''    if cur_p and cur_p > 0:
        cur_txt = f"{cur_p:,.0f} ₽".replace(",", " ")
    elif card_p and card_p > 0:
        cur_txt = f"{card_p:,.0f} ₽ · MPStats".replace(",", " ")
    elif card.get("live_status") == "blocked":'''
    app = replace_once(app, old_status, new_status, "Ozon price display fallback")
    css_anchor = '''      [data-testid="stSidebar"] button[kind="primary"],
      [data-testid="stSidebar"] button[kind="primary"]:hover,
      [data-testid="stSidebar"] button[kind="primary"]:focus {
        background: #FFFFFF !important;
        color: #06452F !important;
        border: 1px solid #FFFFFF !important;
      }'''
    css_fix = css_anchor + '''
      [data-testid="stSidebar"] button[kind="primary"] *,
      [data-testid="stSidebar"] button[kind="primary"] p,
      [data-testid="stSidebar"] button[kind="primary"] span,
      [data-testid="stSidebar"] button[kind="primary"] div {
        color: #06452F !important;
        -webkit-text-fill-color: #06452F !important;
        opacity: 1 !important;
      }
      [data-testid="stSidebar"] button[kind="primary"] svg {
        color: #06452F !important;
        fill: currentColor !important;
      }'''
    app = replace_once(app, css_anchor, css_fix, "selected sidebar contrast CSS")
    compile(app, "app.py", "exec")
    required = (
        'APP_VERSION = "1.5.30"',
        "def make_recommendation(",
        'if nav_page == "pricing_suggestions":',
        "load_mpstats_competitor_rows",
        "ozon_card_price",
        "Product.price",
        "no price is changed automatically",
        "button[kind=\"primary\"] *",
    )
    for token in required:
        if token not in app:
            raise SystemExit(f"Built app is missing required feature marker: {token}")
    return app


def main() -> None:
    source_url = f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/20BAR_Ozon_Monitor_Update.zip"
    source_data = get_bytes(source_url)
    digest = hashlib.sha256(source_data).hexdigest()
    if digest.lower() != SOURCE_SHA256.lower():
        raise SystemExit(f"Source ZIP SHA-256 mismatch: expected {SOURCE_SHA256}, got {digest}")

    with zipfile.ZipFile(io.BytesIO(source_data), "r") as src:
        if set(src.namelist()) != FILES or src.testzip():
            raise SystemExit(f"Unexpected or corrupt source ZIP: {src.namelist()}")
        members = {name: src.read(name) for name in FILES}

    logic_path = Path("future/pricing_recommendations.py")
    if not logic_path.is_file():
        raise SystemExit("Missing future/pricing_recommendations.py")
    logic_source = logic_path.read_text(encoding="utf-8")
    app = patch_app(members["app.py"].decode("utf-8"), logic_source)
    members["app.py"] = app.encode("utf-8")

    output = Path("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(FILES):
            dst.writestr(name, members[name])
    with zipfile.ZipFile(output, "r") as check:
        if set(check.namelist()) != FILES or check.testzip():
            raise SystemExit("Built update ZIP failed inventory or CRC validation.")
        built_app = check.read("app.py").decode("utf-8")
        compile(built_app, "app.py", "exec")
        if f'APP_VERSION = "{NEW_VERSION}"' not in built_app:
            raise SystemExit("Built app version marker is incorrect.")
        if "pricing_suggestions" not in built_app or "make_recommendation" not in built_app:
            raise SystemExit("Pricing Suggestions page is missing from the built ZIP.")
        updater = check.read("Update_20BAR.ps1").decode("utf-8")
        if "$files = @('app.py', 'update_utils.py', 'requirements.txt', 'Run_20BAR.bat', 'Update_20BAR.ps1')" not in updater:
            raise SystemExit("The update ZIP inventory no longer matches the installed updater.")

    archive_hash = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": archive_hash,
        "release_notes": "v1.5.30: Adds a bilingual, read-only Pricing Suggestions page. It ranks the selected 20BAR Ozon listing against MPStats competitors using ozon_card_price, then calculates any suggested ±5% adjustment from Product.price. Uses Sale.quantity and Product.quantity for context. No database writes or automatic price changes.",
        "release_notes_ru": "v1.5.30: Добавлена двуязычная страница рекомендаций по ценам в режиме только чтения. Позиция выбранной карточки 20BAR сравнивается с конкурентами по ozon_card_price MPStats, а предлагаемое изменение в пределах ±5% рассчитывается от Product.price. Для контекста используются Sale.quantity и Product.quantity. Записи в БД и автоматического изменения цен нет.",
        "release_notes_en": "v1.5.30: Adds a bilingual, read-only Pricing Suggestions page. It ranks the selected 20BAR Ozon listing against MPStats competitors using ozon_card_price, then calculates any suggested ±5% adjustment from Product.price. Uses Sale.quantity and Product.quantity for context. No database writes or automatic price changes.",
    }
    Path("latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built v{NEW_VERSION}; SHA-256={archive_hash}")


if __name__ == "__main__":
    main()
