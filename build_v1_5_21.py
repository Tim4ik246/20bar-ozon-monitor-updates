#!/usr/bin/env python3
"""Build v1.5.21: disable Ozon parsers and display MPStats competitor listings in pricing dashboard."""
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
NEW_VERSION = "1.5.21"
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
def load_mpstats_seller_rows(cache_key: str, _engine, product_code: str) -> tuple[pd.DataFrame, str]:
    """Read the MPStats competitor snapshot for one exact 20BAR product code."""
    try:
        columns = load_table_columns(cache_key, _engine, "o_sellers_product")
        by_lower = {str(col).casefold(): str(col) for col in columns}
        product_col = by_lower.get("product")
        seller_col = by_lower.get("seller")
        if not product_col or not seller_col:
            return pd.DataFrame(), "required_columns_missing"

        wanted = (
            "id", "name", "url", "thumb_middle", "brand", "seller", "seller_id",
            "final_price", "ozon_card_price", "balance", "sales",
            "sales_per_day_average", "revenue", "comments", "rating",
            "product", "mark", "model", "category",
        )
        selected = [name for name in wanted if name in by_lower]
        if "product" not in selected or "seller" not in selected:
            return pd.DataFrame(), "required_columns_missing"

        quote = chr(96)
        select_sql = ", ".join(
            f"{quote}{by_lower[name].replace(quote, '')}{quote} AS {quote}{name}{quote}"
            for name in selected
        )
        product_sql = f"{quote}{product_col.replace(quote, '')}{quote}"
        order_sql = ""
        if "final_price" in by_lower:
            price_sql = f"{quote}{by_lower['final_price'].replace(quote, '')}{quote}"
            order_sql = f" ORDER BY CAST({price_sql} AS DECIMAL(18,2)) ASC"
        query = text(
            f"SELECT {select_sql} FROM {quote}o_sellers_product{quote} "
            f"WHERE TRIM(CAST({product_sql} AS CHAR)) = :product_code"
            f"{order_sql} LIMIT 500"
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


def patch_app(app: str) -> str:
    version_anchor = 'APP_VERSION = "1.5.10"'
    app = replace_once(app, version_anchor, f'APP_VERSION = "{NEW_VERSION}"', "application version anchor")

    # Keep only the existing main dashboard sections in navigation.
    nav_pattern = re.compile(r"(?ms)^NAV_PAGES = \(\n.*?^\)\n")
    app, nav_count = nav_pattern.subn(
        'NAV_PAGES = (\n    "home",\n    "our_monitor",\n    "settings",\n)\n',
        app, count=1
    )
    if nav_count != 1:
        raise SystemExit("Could not replace the navigation page registry.")

    competitor_items_pattern = re.compile(r"(?ms)^    competitor_items = \(\n.*?^    \)\n")
    app, menu_count = competitor_items_pattern.subn("", app, count=1)
    if menu_count != 1:
        raise SystemExit("Could not remove the competitor navigation menu.")

    competitor_loop_pattern = re.compile(
        r"(?ms)^        for page, label in competitor_items:\n.*?^        st\.divider\(\)\n"
    )
    app, loop_count = competitor_loop_pattern.subn("", app, count=1)
    if loop_count != 1:
        raise SystemExit("Could not remove the competitor navigation buttons.")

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

    # Remove all standalone competitor pages, including parser UI and live parser entry points.
    start_marker = "# ----------------------------- 6 Competitor Monitor Pages"
    end_marker = "# Our Monitor keeps its three original tabs."
    start = app.find(start_marker)
    end = app.find(end_marker, start + 1)
    if start < 0 or end < 0:
        raise SystemExit("Could not isolate the standalone competitor pages.")
    app = app[:start] + app[end:]

    # Repoint the Home card to the integrated MPStats comparison instead of the removed parser pages.
    app = replace_once(
        app,
        'tr("Мониторинг конкурентов", "Competitor Monitor")',
        'tr("Цены конкурентов", "Competitor prices")',
        "Home competitor card title",
    )
    app = replace_once(
        app,
        'tr(\n                "Отслеживание товаров из базы Product, карточек Ozon через WBLink, контроля снижения цены Ozon и архитектуры парсера.",\n                "Track products from Product, WBLink-mapped Ozon cards, automatic Ozon price-drop flags, and the collector architecture.",\n            )',
        'tr(\n                "Сравнение карточек конкурентов из существующей базы MPStats в рекомендациях по цене.",\n                "Compare competitor listings from the existing MPStats database in Price recommendations.",\n            )',
        "Home competitor card description",
    )
    app = replace_once(
        app,
        'tr("6 разделов · WBLink + Live Ozon", "6 sections · WBLink + Live Ozon")',
        'tr("Источник: MPStats · o_sellers_product", "Source: MPStats · o_sellers_product")',
        "Home competitor card source label",
    )
    app = replace_once(
        app,
        'args=("competitor_overview",),',
        'args=("our_monitor",),',
        "Home competitor card navigation target",
    )

    # Replace public Ozon fetchers with disabled stubs so no page or future call can start a parser.
    app = replace_function(
        app,
        "fetch_ozon_public_card",
        'def fetch_ozon_public_card(sku_or_url: str) -> dict:\n'
        '    """Disabled: competitor card data is supplied by the MPStats database."""\n'
        '    return {"live_status": "disabled", "error": "Use MPStats o_sellers_product."}',
    )
    app = replace_function(
        app,
        "fetch_ozon_public_search",
        'def fetch_ozon_public_search(query_text: str) -> dict:\n'
        '    """Disabled: Ozon catalog scraping is no longer used by this dashboard."""\n'
        '    return {"status": "disabled", "items": [], "error": "Use MPStats o_sellers_product."}',
    )

    # Add a narrowly scoped, read-only MPStats query helper.
    helper_anchor = "\ndef make_product_label("
    app = replace_once(app, helper_anchor, "\n" + MPSTATS_HELPER + helper_anchor, "MPStats query helper insertion")

    # The selected SKU is also used by the competitor comparison block below.
    app = replace_once(
        app,
        "    if not pricing_product_ids:\n",
        "    pricing_selected_product = None\n    if not pricing_product_ids:\n",
        "pricing selection initialization",
    )

    # Replace the old 'not yet connected' placeholder with real MPStats data.
    start_marker = '    st.divider()\n    st.markdown(tr("**Сравнение с конкурентами**", "**Competitor comparison**"))'
    end_marker = '    st.caption(tr(\n        "Важно: цена Product.price'
    start = app.find(start_marker)
    end = app.find(end_marker, start + 1)
    if start < 0 or end < 0:
        raise SystemExit("Could not locate the old competitor comparison placeholder.")
    app = app[:start] + MPSTATS_DASHBOARD + "\n" + app[end:]

    # Guard against accidentally leaving the Playwright parser in the release.
    forbidden = (
        "class _OzonPlaywrightWorker",
        "_fetch_ozon_product_with_playwright(sku)",
        "channel=\"msedge\"",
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
        assert "load_mpstats_seller_rows" in built_app
        assert "o_sellers_product" in built_app
        assert 'str.casefold().eq("20bar")' in built_app
        assert "competitor_parser" not in built_app
        assert "class _OzonPlaywrightWorker" not in built_app
        assert "playwright" not in check.read("requirements.txt").decode("utf-8").lower()

    archive_hash = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": archive_hash,
        "release_notes": "v1.5.21: Stops Ozon card/search parsers and removes standalone competitor pages. The pricing dashboard now reads existing MPStats o_sellers_product rows by exact 20BAR product code, distinguishes seller=20BAR from competitors, and displays final_price, ozon_card_price, stock, sales, revenue and listing details. Read-only; no new scraper or database writes.",
        "release_notes_ru": "v1.5.21: Отключены парсеры карточек/поиска Ozon и удалены отдельные страницы конкурентов. Ценовой дашборд читает существующие строки MPStats o_sellers_product по точному коду товара 20BAR, отдельно показывает seller=20BAR и конкурентов, выводит final_price, ozon_card_price, остатки, продажи, выручку и данные карточек. Только чтение; новых парсеров и записей в БД нет.",
        "release_notes_en": "v1.5.21: Stops Ozon card/search parsers and removes standalone competitor pages. The pricing dashboard reads existing MPStats o_sellers_product rows by exact 20BAR product code, separates seller=20BAR from competitors, and displays final_price, ozon_card_price, stock, sales, revenue and listing details. Read-only; no new scraper or database writes.",
    }
    Path("latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built v{NEW_VERSION}; SHA-256={archive_hash}")


if __name__ == "__main__":
    main()
