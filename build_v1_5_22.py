#!/usr/bin/env python3
"""Build v1.5.22: dedicated 20BAR competitor comparison page using WBLink and MPStats."""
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
NEW_VERSION = "1.5.22"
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
    """Read MPStats cards linked to one exact 20BAR product through WBLink."""
    try:
        wb_cols = load_table_columns(cache_key, _engine, "WBLink")
        osp_cols = load_table_columns(cache_key, _engine, "o_sellers_product")
        wb_by_lower = {str(col).casefold(): str(col) for col in wb_cols}
        osp_by_lower = {str(col).casefold(): str(col) for col in osp_cols}
        if not all(name in wb_by_lower for name in ("product", "ozon_sku")):
            return pd.DataFrame(), "WBLink_required_columns_missing"
        if not all(name in osp_by_lower for name in ("id", "seller")):
            return pd.DataFrame(), "o_sellers_product_required_columns_missing"
        def quote_identifier(name: str) -> str:
            return chr(96) + str(name).replace(chr(96), "") + chr(96)
        wb_product = quote_identifier(wb_by_lower["product"])
        wb_sku = quote_identifier(wb_by_lower["ozon_sku"])
        osp_id = quote_identifier(osp_by_lower["id"])
        query = text(
            "SELECT osp.* FROM WBLink AS w INNER JOIN o_sellers_product AS osp "
            f"ON CAST(w.{wb_sku} AS CHAR) = CAST(osp.{osp_id} AS CHAR) "
            f"WHERE TRIM(CAST(w.{wb_product} AS CHAR)) = :product_code LIMIT 2000"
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
            "Select a 20BAR product and one of our Ozon cards. All other linked cards for that product are compared against the selected card.",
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
    with st.spinner(tr("Загружаю связанные карточки MPStats...", "Loading linked MPStats cards...")):
        competitor_rows, competitor_error = load_mpstats_competitor_rows(
            db_cache_key, engine, selected_product
        )
    if competitor_error:
        st.error(tr(
            f"Не удалось загрузить связанные карточки: {competitor_error}",
            f"Could not load linked cards: {competitor_error}",
        ))
        st.stop()
    if competitor_rows.empty:
        st.info(tr(
            f"Для товара {selected_product} не найдены связанные карточки через WBLink.",
            f"No cards linked through WBLink were found for product {selected_product}.",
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
        f"В выборке: {len(our_cards)} наших карточек 20BAR и {len(competitor_cards)} карточек других продавцов. Источник связи: WBLink.product → WBLink.ozon_sku = o_sellers_product.id.",
        f"Loaded {len(our_cards)} 20BAR cards and {len(competitor_cards)} cards from other sellers. Link: WBLink.product → WBLink.ozon_sku = o_sellers_product.id.",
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
    display_fields = [
        ("seller", tr("Продавец-конкурент", "Competitor seller")),
        ("name", tr("Название карточки", "Card title")),
        ("id", tr("Ozon card ID", "Ozon card ID")),
        ("ozon_card_price", tr("Цена Ozon · ozon_card_price", "Ozon price · ozon_card_price")),
        ("price_delta_display", tr("Разница с 20BAR, ₽", "Difference vs 20BAR, ₽")),
        ("price_delta_pct_display", tr("Разница с 20BAR, %", "Difference vs 20BAR, %")),
        ("final_price", tr("final_price · справочно", "final_price · reference only")),
        ("url", tr("Ссылка на карточку", "Card URL")),
    ]
    visible_fields = [(key, label) for key, label in display_fields if key in competitor_cards.columns]
    competitor_table = competitor_cards[[key for key, _ in visible_fields]].rename(
        columns={key: label for key, label in visible_fields}
    )
    st.dataframe(competitor_table, width="stretch", hide_index=True)
    st.caption(tr(
        "Сравнение использует только o_sellers_product.ozon_card_price для выбранной карточки 20BAR и карточек других продавцов. final_price показан только справочно и не влияет на расчёт. Повторные строки одного продавца и Ozon card ID объединяются. Данные читаются без изменения таблиц.",
        "The comparison uses only o_sellers_product.ozon_card_price for the selected 20BAR card and other-seller cards. final_price is reference-only and does not affect the calculation. Duplicate rows for the same seller and Ozon card ID are deduplicated. Database access is read-only.",
    ))
    st.stop()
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
    app = replace_once(app, helper_anchor, "\n" + MPSTATS_HELPER + helper_anchor, "MPStats query helper insertion")
    forbidden = (
        "class _OzonPlaywrightWorker",
        "_fetch_ozon_product_with_playwright(sku)",
        'channel="msedge"',
    )
    for token in forbidden:
        if token in app:
            raise SystemExit(f"Unexpected active parser code remains: {token}")
    compile(app, "app.py", "exec")
    return app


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
        assert "WBLink" in built_app and "ozon_sku" in built_app
        assert "competitor_monitoring" in built_app
        assert "price_delta_pct_num" in built_app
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
        "release_notes": "v1.5.22: Adds a dedicated Competitor Monitoring page. Users select a 20BAR product and one of its own Ozon cards; competitor cards are joined through WBLink.ozon_sku = o_sellers_product.id and compared using ozon_card_price. final_price is reference-only. Our Monitor remains separate. Read-only; no scraping or database writes.",
        "release_notes_ru": "v1.5.22: Добавлена отдельная страница мониторинга конкурентов. Пользователь выбирает товар 20BAR и одну из наших карточек Ozon; карточки конкурентов связываются через WBLink.ozon_sku = o_sellers_product.id и сравниваются по ozon_card_price. final_price отображается только справочно. Наш мониторинг остаётся отдельным. Только чтение, без парсинга и записи в БД.",
        "release_notes_en": "v1.5.22: Adds a dedicated Competitor Monitoring page. Users select a 20BAR product and one of its own Ozon cards; competitor cards are joined through WBLink.ozon_sku = o_sellers_product.id and compared using ozon_card_price. final_price is reference-only. Our Monitor remains separate. Read-only; no scraping or database writes.",
    }
    Path("latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built v{NEW_VERSION}; SHA-256={archive_hash}")


if __name__ == "__main__":
    main()
