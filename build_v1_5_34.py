#!/usr/bin/env python3
"""Build v1.5.34 with restored manifest cache bypass and read-only pricing suggestions."""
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
NEW_VERSION = "1.5.34"
FILES = {"app.py", "update_utils.py", "requirements.txt", "Run_20BAR.bat", "Update_20BAR.ps1"}


def get_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "20BAR-Release-Builder/1.0", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def replace_function(source: str, function_name: str, replacement: str) -> str:
    """Replace one top-level function while preserving the surrounding module."""
    start_match = re.search(r"(?m)^def " + re.escape(function_name) + r"\(", source)
    if not start_match:
        raise SystemExit(f"Could not locate function {function_name}.")
    next_match = re.search(r"(?m)^def ", source[start_match.end():])
    end = start_match.end() + next_match.start() if next_match else len(source)
    return source[:start_match.start()] + replacement.rstrip() + "\n\n" + source[end:]


def patch_update_utils(source: str) -> str:
    """Restore the verified v1.5.25 cache-bypass behaviour in the generated package."""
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
    for marker in ("_20bar_refresh", "no-cache, no-store, max-age=0", '"Pragma": "no-cache"', '"Expires": "0"'):
        if marker not in source:
            raise SystemExit(f"Manifest cache-bypass validation failed: {marker}")
    return source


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
            "Все товары 20BAR в одном списке. Сначала самые уверенные рекомендации; цены меняются только вручную.",
            "All 20BAR products in one list, ranked by confidence. Any price change remains manual.",
        ),
    )
    if products.empty or "internal_id" not in products.columns:
        st.info(tr("Список товаров Product недоступен.", "The Product list is unavailable."))
        st.stop()

    product_rows = products.dropna(subset=["internal_id"]).drop_duplicates(subset=["internal_id"]).copy()
    product_rows["internal_id"] = product_rows["internal_id"].astype(str).str.strip()
    product_rows = product_rows[product_rows["internal_id"].ne("")].copy()
    if product_rows.empty:
        st.info(tr("В таблице Product нет товаров для анализа.", "There are no Product rows to analyse."))
        st.stop()

    # Build the seven-complete-day sales totals once, then look them up per product.
    sales_by_product = {}
    if isinstance(daily_raw, pd.DataFrame) and {"product_id", "sale_date", "units"}.issubset(daily_raw.columns):
        sales_source = daily_raw[["product_id", "sale_date", "units"]].copy()
        sales_source["product_id"] = sales_source["product_id"].astype(str).str.strip()
        sales_source["sale_date"] = pd.to_datetime(sales_source["sale_date"], errors="coerce").dt.normalize()
        sales_source["units"] = pd.to_numeric(sales_source["units"], errors="coerce").fillna(0)
        today_for_sales = pd.Timestamp(date.today()).normalize()
        start_for_sales = today_for_sales - pd.Timedelta(days=7)
        sales_source = sales_source[
            sales_source["sale_date"].ge(start_for_sales)
            & sales_source["sale_date"].lt(today_for_sales)
        ]
        sales_by_product = sales_source.groupby("product_id")["units"].sum().to_dict()

    # Keep completed work in the Streamlit session so reruns do not re-query prior products.
    product_signature = tuple(product_rows["internal_id"].tolist())
    if st.session_state.get("pricing_suggestions_product_signature") != product_signature:
        st.session_state["pricing_suggestions_product_signature"] = product_signature
        st.session_state["pricing_suggestions_results"] = []
        st.session_state["pricing_suggestions_errors"] = []
        st.session_state["pricing_suggestions_processed"] = 0

    batch_size = 50 if st.session_state["pricing_suggestions_processed"] == 0 else 15
    start_index = int(st.session_state["pricing_suggestions_processed"])
    end_index = min(start_index + batch_size, len(product_rows))
    results = []
    errors = []
    progress = st.progress(0, text=tr("Анализирую следующую группу товаров...", "Analysing the next batch of products..."))
    total_products = max(0, end_index - start_index)

    for index, (_, product_row) in enumerate(product_rows.iloc[start_index:end_index].iterrows(), start=1):
        product_id = str(product_row.get("internal_id")).strip()
        raw_product_name = product_row.get("name")
        product_name = "" if pd.isna(raw_product_name) else str(raw_product_name).strip()
        product_price = _clean_price_number(product_row.get("price"))
        # Stock is a quantity, not a price: zero is a valid, important stock value.
        own_stock = _number(product_row.get("current_stock"))
        sales_data_available = (
            isinstance(daily_raw, pd.DataFrame)
            and {"product_id", "sale_date", "units"}.issubset(daily_raw.columns)
        )
        # A successful Sale query with no rows for this product means zero sales.
        sales_7d = float(sales_by_product.get(product_id, 0.0)) if sales_data_available else None

        mpstats_rows, mpstats_error = load_mpstats_competitor_rows(db_cache_key, engine, product_id)
        mpstats_note = None
        if mpstats_error:
            mpstats_note = str(mpstats_error)
            errors.append(f"{product_id}: {mpstats_error}")
        if mpstats_rows.empty or not {"id", "seller"}.issubset(set(mpstats_rows.columns)):
            if not mpstats_note:
                mpstats_note = tr("нет строк MPStats или обязательных столбцов", "no MPStats rows or required columns")
                errors.append(f"{product_id}: {mpstats_note}")
            cards = pd.DataFrame(columns=["id", "seller", "ozon_card_price"])
        else:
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
        # Products without a matching 20BAR listing remain in the full report as low-confidence holds.
        # Use the lowest valid Ozon Card price among our listings as the comparable offer.
        # This is deterministic and avoids asking the user to select a card for every product.
        if our_cards.empty:
            own_row = None
            own_card_price = None
            own_card_id = "—"
        else:
            our_cards["_valid_own_price"] = our_cards["ozon_card_price_num"].where(
                our_cards["ozon_card_price_num"].gt(0)
            )
            our_cards = our_cards.sort_values(
                ["_valid_own_price", "_card_id"], ascending=[True, True], na_position="last"
            )
            own_row = our_cards.iloc[0]
            own_card_price = _clean_price_number(own_row.get("ozon_card_price_num"))
            own_card_id = str(own_row.get("_card_id"))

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
        if mpstats_note:
            recommendation["warnings"].append(str(mpstats_note))
        confidence_order = {"high": 3, "medium": 2, "low": 1}
        action_order = {"increase": 0, "decrease": 0, "hold": 1}
        action = recommendation["action"]
        reason = recommendation["reason"]
        if recommendation["blockers"]:
            reason = tr(
                "Недостаточно подтверждённых данных: " + "; ".join(recommendation["blockers"]),
                "Insufficient verified data: " + "; ".join(recommendation["blockers"]),
            )
        elif action == "increase":
            reason = tr(
                "Продажи за 7 полных дней высокие при небольшом нашем остатке. Можно рассмотреть повышение.",
                "Seven-day sales are strong relative to our low stock. Consider an increase.",
            )
        elif action == "decrease":
            reason = tr(
                "Наша карточка дороже как минимум четырёх доступных карточек конкурентов. Можно рассмотреть снижение.",
                "Our listing is more expensive than at least four available competitor listings. Consider a decrease.",
            )
        elif recommendation["confidence"] == "high":
            reason = tr(
                "Наша карточка уже в топ-4, а продажи за неделю сильные. Рекомендуется сохранить цену.",
                "Our listing is already in the top four and weekly sales are strong. Keep the current price.",
            )
        else:
            reason = tr(
                "Данные не дают достаточно сильного основания менять цену. Пока оставить без изменений.",
                "The evidence is not strong enough to change the price. Hold for now.",
            )

        suggested_price = recommendation["recommended_price"]
        change_pct = recommendation["change_pct"]
        change_label = "—" if change_pct is None else f"{change_pct:+.2f}%"
        results.append({
            "_confidence_order": confidence_order.get(recommendation["confidence"], 0),
            "_action_order": action_order.get(action, 2),
            "_product_sort": product_name.casefold(),
            "Product ID": product_id,
            "Product": product_name or product_id,
            "Recommendation": tr(
                {"increase": "РАССМОТРЕТЬ +5%", "decrease": "РАССМОТРЕТЬ −5%", "hold": "ОСТАВИТЬ ЦЕНУ"}.get(action, "ОСТАВИТЬ ЦЕНУ"),
                {"increase": "CONSIDER +5%", "decrease": "CONSIDER −5%", "hold": "KEEP PRICE"}.get(action, "KEEP PRICE"),
            ),
            "Confidence": tr(
                {"high": "Высокая", "medium": "Средняя", "low": "Низкая"}.get(recommendation["confidence"], "Низкая"),
                recommendation["confidence"].capitalize(),
            ),
            "Current Product.price": product_price,
            "Suggested Product.price": suggested_price,
            "Change": change_label,
            "Ozon Card rank": recommendation["competitor_rank"],
            "Sales · 7 days": sales_7d,
            "Our stock": own_stock,
            "Our card ID": own_card_id,
            "Our Ozon Card price": own_card_price,
            "Reason": reason,
            "_copy_text": (
                f"{action.upper()}: {reason} Product.price: "
                f"{'—' if product_price is None else f'{product_price:,.2f} ₽'} → "
                f"{'—' if suggested_price is None else f'{suggested_price:,.2f} ₽'} ({change_label}). "
                "Это только предложение для ручного рассмотрения; автоматическое изменение цены не выполняется."
            ),
            "_warnings": recommendation["warnings"],
        })
        progress.progress(index / total_products, text=f"{index}/{total_products}")

    progress.empty()
    st.session_state["pricing_suggestions_results"].extend(results)
    st.session_state["pricing_suggestions_errors"].extend(errors)
    st.session_state["pricing_suggestions_processed"] = end_index
    all_results = st.session_state["pricing_suggestions_results"]
    all_errors = st.session_state["pricing_suggestions_errors"]
    if not all_results:
        st.warning(tr(
            "Не удалось сформировать рекомендации. Проверьте ошибки MPStats ниже.",
            "No recommendations could be produced. Check the MPStats errors below.",
        ))
        for error in all_errors[:30]:
            st.caption(error)
        st.stop()

    result_frame = pd.DataFrame(all_results).sort_values(
        ["_confidence_order", "_action_order", "_product_sort"],
        ascending=[False, True, True],
        kind="stable",
    ).reset_index(drop=True)
    actionable_count = int(result_frame["Recommendation"].astype(str).str.contains("5%").sum())
    high_confidence_count = int(result_frame["Confidence"].astype(str).isin(["Высокая", "High"]).sum())
    hold_count = len(result_frame) - actionable_count

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(tr("Товаров проанализировано", "Products analysed"), len(result_frame))
    m2.metric(tr("Предложения изменить цену", "Price-change suggestions"), actionable_count)
    m3.metric(tr("Высокая уверенность", "High confidence"), high_confidence_count)
    m4.metric(tr("Оставить цену", "Hold price"), hold_count)

    st.subheader(tr("Рекомендации по мере загрузки", "Progressively loaded recommendations"))
    st.caption(tr(
        f"Загружено {len(result_frame)} из {len(product_rows)} товаров. Первые 50 анализируются при открытии; затем каждая следующая группа содержит 15. Сортировка по уверенности применяется ко всем уже загруженным товарам; окончательный глобальный порядок будет доступен после загрузки всех товаров.",
        f"Loaded {len(result_frame)} of {len(product_rows)} products. The first 50 are analysed on opening; each subsequent batch contains 15. Confidence sorting applies to all products loaded so far; the final global ranking is available after all products have been loaded.",
    ))
    st.caption(tr(
        "Порядок загрузки пакетный, поэтому пока не загружены все товары, ещё не проверенные товары могут получить более высокую уверенность. Для точного глобального рейтинга загрузите все группы.",
        "Batches are analysed progressively, so unprocessed products may still receive higher confidence. Load every batch to see the exact global ranking.",
    ))
    display_columns = [
        "Product ID", "Product", "Recommendation", "Confidence",
        "Current Product.price", "Suggested Product.price", "Change",
        "Ozon Card rank", "Sales · 7 days", "Our stock", "Our card ID",
        "Our Ozon Card price", "Reason",
    ]
    st.dataframe(
        result_frame[display_columns],
        width="stretch",
        hide_index=True,
        column_config={
            "Current Product.price": st.column_config.NumberColumn(format="%.2f ₽"),
            "Suggested Product.price": st.column_config.NumberColumn(format="%.2f ₽"),
            "Our Ozon Card price": st.column_config.NumberColumn(format="%.2f ₽"),
            "Sales · 7 days": st.column_config.NumberColumn(format="%.0f"),
            "Our stock": st.column_config.NumberColumn(format="%.0f"),
        },
    )

    processed_count = int(st.session_state["pricing_suggestions_processed"])
    if processed_count < len(product_rows):
        st.button(
            tr(f"Загрузить ещё 15 товаров ({processed_count}/{len(product_rows)})", f"Load 15 more products ({processed_count}/{len(product_rows)})"),
            key="pricing_suggestions_load_more",
            type="primary",
        )
    else:
        st.success(tr("Все товары загружены. Показан полный глобальный рейтинг.", "All products are loaded. The complete global ranking is shown."))

    st.subheader(tr("Текст для отправки клиенту", "Copyable customer suggestion"))
    detail_options = result_frame.apply(
        lambda row: f"{row['Product ID']} · {row['Product']}", axis=1
    ).tolist()
    selected_detail = st.selectbox(
        tr("Выберите товар для подробного текста", "Choose a product for its full text"),
        options=detail_options,
        key="pricing_suggestions_detail_product",
    )
    detail_row = result_frame.iloc[detail_options.index(selected_detail)]
    st.write(detail_row["Reason"])
    st.text_area(
        tr("Текст для копирования", "Text to copy"),
        value=detail_row["_copy_text"],
        height=120,
        key="pricing_suggestion_all_copy",
    )
    if detail_row["_warnings"]:
        with st.expander(tr("Предупреждения по выбранному товару", "Warnings for selected product"), expanded=False):
            for warning in detail_row["_warnings"]:
                st.warning(warning)

    if all_errors:
        with st.expander(tr(
            f"Товары с предупреждениями по данным ({len(all_errors)})",
            f"Products with data warnings ({len(all_errors)})",
        ), expanded=False):
            for error in all_errors:
                st.caption(error)

    st.caption(tr(
        "Источник: Product, Sale и o_sellers_product (MPStats). Продажи — Sale.quantity за 7 завершённых календарных дней. Рекомендации ограничены ±5% от Product.price. Никакие цены, акции или записи базы данных не изменяются.",
        "Sources: Product, Sale and o_sellers_product (MPStats). Sales use Sale.quantity over the last 7 complete calendar days. Suggestions are capped at ±5% of Product.price. No prices, promotions or database records are changed.",
    ))
    st.info(tr(
        "Это помощник для текстовых предложений. Все изменения цен выполняются вручную вами; приложение не меняет цены и не отправляет запросы в Ozon.",
        "This is a text-suggestion assistant. You make all price changes manually; the app never changes prices or sends price updates to Ozon.",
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
        'APP_VERSION = "1.5.34"',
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
    updater_source = patch_update_utils(members["update_utils.py"].decode("utf-8"))
    members["update_utils.py"] = updater_source.encode("utf-8")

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
        built_updater = check.read("update_utils.py").decode("utf-8")
        if "_20bar_refresh" not in built_updater or "no-cache, no-store, max-age=0" not in built_updater:
            raise SystemExit("The update manifest cache-bypass fix is missing from the generated ZIP.")
        updater = check.read("Update_20BAR.ps1").decode("utf-8")
        if "$files = @('app.py', 'update_utils.py', 'requirements.txt', 'Run_20BAR.bat', 'Update_20BAR.ps1')" not in updater:
            raise SystemExit("The update ZIP inventory no longer matches the installed updater.")

    archive_hash = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": archive_hash,
        "release_notes": "v1.5.34: Restores the verified fresh-manifest cache bypass from v1.5.25. Each manual check adds a unique _20bar_refresh query parameter and sends no-cache headers. Also retains v1.5.33 Pricing Suggestions data fixes: reads exact product-linked MPStats rows from o_sellers_product, accepts zero Product.quantity as valid stock, and treats no matching rows in a successful Sale query as zero sales. Competitor-based decreases still require four valid offers. Progressive loading and manual-only pricing are retained.",
        "release_notes_ru": "v1.5.34: Восстановлена проверенная защита от устаревшего кэша манифеста из v1.5.25: каждая ручная проверка добавляет уникальный параметр _20bar_refresh и отправляет no-cache заголовки. Также сохранены исправления загрузки рекомендаций v1.5.33: строки MPStats выбираются из o_sellers_product по точному коду товара, нулевой Product.quantity считается корректным остатком, а отсутствие строк продаж для товара при успешном запросе Sale трактуется как 0 продаж. Для снижения цены по конкурентам по-прежнему нужны четыре корректные карточки. Пакетная загрузка и ручное изменение цен сохранены.",
        "release_notes_en": "v1.5.34: Restores the verified fresh-manifest cache bypass from v1.5.25. Each manual check adds a unique _20bar_refresh query parameter and sends no-cache headers. Also retains v1.5.33 Pricing Suggestions data fixes: reads exact product-linked MPStats rows from o_sellers_product, accepts zero Product.quantity as valid stock, and treats no matching rows in a successful Sale query as zero sales. Competitor-based decreases still require four valid offers. Progressive loading and manual-only pricing are retained.",
    }
    Path("latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built v{NEW_VERSION}; SHA-256={archive_hash}")


if __name__ == "__main__":
    main()
