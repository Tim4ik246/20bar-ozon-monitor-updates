#!/usr/bin/env python3
"""Build v1.5.35 with restored manifest cache bypass and read-only pricing suggestions."""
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
NEW_VERSION = "1.5.35"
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
if nav_page == "pricing_suggestions":
    render_page_header(tr("Рекомендации по ценам", "Pricing Suggestions"),
        tr("Сравнение нашей final_price с медианой final_price конкурентов. Изменения только вручную.",
           "Compare our final_price with the competitor final_price median. Changes are manual only."))
    if products.empty or "internal_id" not in products.columns:
        st.info(tr("Список товаров Product недоступен.", "The Product list is unavailable."))
        st.stop()
    product_rows = products.dropna(subset=["internal_id"]).drop_duplicates(subset=["internal_id"]).copy()
    product_rows["internal_id"] = product_rows["internal_id"].astype(str).str.strip()
    product_rows = product_rows[product_rows["internal_id"].ne("")].copy()
    signature = tuple(product_rows["internal_id"].tolist())
    if st.session_state.get("pricing_suggestions_product_signature") != signature:
        st.session_state["pricing_suggestions_product_signature"] = signature
        st.session_state["pricing_suggestions_results"] = []
        st.session_state["pricing_suggestions_errors"] = []
        st.session_state["pricing_suggestions_processed"] = 0

    batch_size = 50 if st.session_state["pricing_suggestions_processed"] == 0 else 15
    start_index = int(st.session_state["pricing_suggestions_processed"])
    end_index = min(start_index + batch_size, len(product_rows))
    results, errors = [], []
    progress = st.progress(0, text=tr("Сравниваю final_price...", "Comparing final_price values..."))
    total_products = max(1, end_index - start_index)
    for index, (_, product_row) in enumerate(product_rows.iloc[start_index:end_index].iterrows(), start=1):
        product_id = str(product_row.get("internal_id")).strip()
        raw_name = product_row.get("name")
        product_name = "" if pd.isna(raw_name) else str(raw_name).strip()
        own_stock = _number(product_row.get("current_stock"))
        if own_stock is not None and own_stock <= 0:
            progress.progress(index / total_products, text=f"{index}/{total_products}")
            continue
        mpstats_rows, mpstats_error = load_mpstats_competitor_rows(db_cache_key, engine, product_id)
        if mpstats_error:
            errors.append(f"{product_id}: {mpstats_error}")
        if mpstats_rows.empty or not {"id", "seller", "final_price"}.issubset(set(mpstats_rows.columns)):
            cards = pd.DataFrame(columns=["id", "seller", "final_price", "balance"])
        else:
            cards = mpstats_rows.copy()
        cards["seller"] = cards["seller"].fillna("").astype(str).str.strip()
        cards["_seller_key"] = cards["seller"].str.casefold()
        cards["_card_id"] = cards["id"].fillna("").astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
        cards["final_price_num"] = pd.to_numeric(cards["final_price"], errors="coerce")
        cards = cards[cards["final_price_num"].gt(0) & cards["_seller_key"].ne("")].copy()
        cards = cards.drop_duplicates(subset=["_seller_key", "_card_id"], keep="first")
        our_cards = cards[cards["_seller_key"].eq("20bar")].copy()
        competitor_cards = cards[~cards["_seller_key"].eq("20bar")].copy()
        if our_cards.empty:
            own_final_price, own_card_id = None, "—"
        else:
            our_cards = our_cards.sort_values(["final_price_num", "_card_id"], kind="stable")
            own_row = our_cards.iloc[0]
            own_final_price = _number(own_row.get("final_price_num"))
            own_card_id = str(own_row.get("_card_id") or "—")
        competitor_rows = competitor_cards.drop(columns=["final_price"]).rename(columns={"final_price_num": "final_price"}).to_dict("records")
        recommendation = make_recommendation(current_price=own_final_price, own_stock=own_stock,
                                             competitor_rows=competitor_rows)
        action = recommendation["action"]
        reason = recommendation["reason"]
        confidence = recommendation["confidence"]
        suggested_price = recommendation["recommended_price"]
        change_pct = recommendation["change_pct"]
        change_label = "—" if change_pct is None else f"{change_pct:+.2f}%"
        difference_pct = recommendation["difference_pct"]
        difference_label = "—" if difference_pct is None else f"{difference_pct:+.2f}%"
        results.append({
            "_confidence_order": 2 if confidence == "high" else 1,
            "_action_order": 0 if action in ("increase", "decrease") else 1,
            "_product_sort": product_name.casefold(),
            "Product ID": product_id, "Product": product_name or product_id,
            "Recommendation": tr({"increase": "РАССМОТРЕТЬ +5%", "decrease": "РАССМОТРЕТЬ −5%", "hold": "ОСТАВИТЬ ЦЕНУ"}.get(action, "ОСТАВИТЬ ЦЕНУ"),
                                 {"increase": "CONSIDER +5%", "decrease": "CONSIDER −5%", "hold": "KEEP PRICE"}.get(action, "KEEP PRICE")),
            "Confidence": tr("Высокая" if confidence == "high" else "Низкая", confidence.capitalize()),
            "Our final_price": own_final_price,
            "Competitor median final_price": recommendation["competitor_median_price"],
            "Difference vs median": difference_label,
            "Suggested final_price": suggested_price,
            "Change": change_label,
            "Competitors compared": recommendation["competitor_count"],
            "Our stock": own_stock, "Our card ID": own_card_id, "Reason": reason,
            "_copy_text": (f"{action.upper()}: {reason} Our final_price: "
                f"{'—' if own_final_price is None else f'{own_final_price:,.2f} ₽'} → "
                f"{'—' if suggested_price is None else f'{suggested_price:,.2f} ₽'} ({change_label}). "
                "Это только предложение для ручного рассмотрения; автоматическое изменение цены не выполняется."),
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
        st.warning(tr("Нет товаров с остатком больше нуля для рекомендаций.", "There are no in-stock products to recommend."))
        for error in all_errors[:30]:
            st.caption(error)
        st.stop()
    result_frame = pd.DataFrame(all_results)
    result_frame["_difference_order"] = pd.to_numeric(
        result_frame["Difference vs median"].astype(str).str.replace("%", "", regex=False).str.replace("+", "", regex=False),
        errors="coerce").abs().fillna(-1)
    result_frame = result_frame.sort_values(
        ["_action_order", "_difference_order", "_confidence_order", "_product_sort"],
        ascending=[True, False, False, True], kind="stable").reset_index(drop=True)
    actionable_count = int(result_frame["Recommendation"].astype(str).str.contains("5%").sum())
    hold_count = len(result_frame) - actionable_count
    m1, m2, m3 = st.columns(3)
    m1.metric(tr("Товаров с остатком", "In-stock products analysed"), len(result_frame))
    m2.metric(tr("Предложения изменить цену", "Price-change suggestions"), actionable_count)
    m3.metric(tr("Оставить цену", "Hold price"), hold_count)
    st.subheader(tr("Рекомендации", "Recommendations"))
    st.caption(tr(f"Обработано {int(st.session_state['pricing_suggestions_processed'])} из {len(product_rows)} товаров Product. Товары с нулевым остатком пропускаются.",
                  f"Processed {int(st.session_state['pricing_suggestions_processed'])} of {len(product_rows)} Product rows. Zero-stock products are skipped."))
    st.caption(tr("Сначала самые крупные отклонения от рынка и предложения изменить цену. Внизу — товары, где лучше оставить цену без изменений.",
                  "Largest gaps from the market and price-change suggestions come first. KEEP PRICE items are grouped at the bottom."))
    for _, item in result_frame.iterrows():
        action_key = "increase" if "РАССМОТРЕТЬ +5%" in str(item["Recommendation"]) or "CONSIDER +5%" in str(item["Recommendation"]) else (
            "decrease" if "РАССМОТРЕТЬ −5%" in str(item["Recommendation"]) or "CONSIDER −5%" in str(item["Recommendation"]) else "hold")
        with st.container(border=True):
            left, status, current, market, suggested = st.columns([3.0, 1.45, 1.5, 1.5, 1.55], vertical_alignment="center")
            with left:
                st.markdown(f"**{item['Product']}**")
                st.caption(f"ID: {item['Product ID']} · " + tr(f"Остаток: {item['Our stock']}", f"Stock: {item['Our stock']}"))
            with status:
                if action_key == "increase":
                    st.success(tr("ПОВЫСИТЬ", "INCREASE"))
                elif action_key == "decrease":
                    st.warning(tr("СНИЗИТЬ", "DECREASE"))
                else:
                    st.info(tr("ОСТАВИТЬ", "KEEP PRICE"))
                st.caption(str(item["Difference vs median"]))
            with current:
                st.caption(tr("НАША ЦЕНА", "OUR PRICE"))
                value = item["Our final_price"]
                st.markdown("**" + ("—" if pd.isna(value) else f"{value:,.2f} ₽") + "**")
            with market:
                st.caption(tr("МЕДИАНА КОНКУРЕНТОВ", "COMPETITOR MEDIAN"))
                value = item["Competitor median final_price"]
                st.markdown("**" + ("—" if pd.isna(value) else f"{value:,.2f} ₽") + "**")
            with suggested:
                st.caption(tr("ПРЕДЛОЖЕНИЕ", "SUGGESTED PRICE"))
                value = item["Suggested final_price"]
                st.markdown("**" + ("—" if pd.isna(value) else f"{value:,.2f} ₽") + "**")
                if action_key != "hold":
                    st.caption(str(item["Change"]))
            st.caption(str(item["Reason"]))
            st.caption(tr(f"Конкурентов: {item['Competitors compared']} · Уверенность: {item['Confidence']}",
                          f"Competitors: {item['Competitors compared']} · Confidence: {item['Confidence']}"))
    processed_count = int(st.session_state["pricing_suggestions_processed"])
    if processed_count < len(product_rows):
        st.button(tr(f"Загрузить ещё 15 товаров ({processed_count}/{len(product_rows)})", f"Load 15 more products ({processed_count}/{len(product_rows)})"),
                  key="pricing_suggestions_load_more", type="primary")
    else:
        st.success(tr("Все товары загружены.", "All products are loaded."))
    st.subheader(tr("Текст для отправки клиенту", "Copyable customer suggestion"))
    detail_options = result_frame.apply(lambda row: f"{row['Product ID']} · {row['Product']}", axis=1).tolist()
    selected_detail = st.selectbox(tr("Выберите товар для подробного текста", "Choose a product for its full text"),
                                   options=detail_options, key="pricing_suggestions_detail_product")
    detail_row = result_frame.iloc[detail_options.index(selected_detail)]
    st.write(detail_row["Reason"])
    st.text_area(tr("Текст для копирования", "Text to copy"), value=detail_row["_copy_text"],
                 height=120, key="pricing_suggestion_all_copy")
    if detail_row["_warnings"]:
        with st.expander(tr("Предупреждения по выбранному товару", "Warnings for selected product"), expanded=False):
            for warning in detail_row["_warnings"]:
                st.warning(warning)
    if all_errors:
        with st.expander(tr(f"Ошибки загрузки данных ({len(all_errors)})", f"Data-loading warnings ({len(all_errors)})"), expanded=False):
            for error in all_errors:
                st.caption(error)
    st.caption(tr("Сравнение: наша final_price и медиана final_price конкурентов из o_sellers_product. Порог — строго больше 1%; предложение — ±5% от нашей final_price. Товары с нулевым остатком пропускаются.",
                  "Comparison: our final_price versus the median competitor final_price from o_sellers_product. Trigger is strictly greater than 1%; suggested move is ±5% from our final_price. Zero-stock products are skipped."))
    st.info(tr("Все изменения выполняются вручную. Приложение не меняет цены, не записывает данные в базу и не отправляет обновления цен в Ozon.",
               "All changes are manual. No price is changed automatically; the app does not write to the database or send price updates to Ozon."))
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
        'APP_VERSION = "1.5.35"',
        "def make_recommendation(",
        'if nav_page == "pricing_suggestions":',
        "load_mpstats_competitor_rows",
        "ozon_card_price",
        "Product.price",
        "No price is changed automatically",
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
        "release_notes": "v1.5.35: Compare our final_price with the median competitor final_price. Differences strictly above 1% suggest a 5% move; zero-stock products are skipped. Suggestions are manual and read-only. Fresh manifest cache bypass retained.",
        "release_notes_ru": "v1.5.35: Сравнение нашей final_price с медианой final_price конкурентов. Разница строго больше 1% предлагает изменение на 5%; товары с нулевым остатком пропускаются. Только ручные рекомендации, без записи в базу или Ozon. Защита манифеста от кэша сохранена.",
        "release_notes_en": "v1.5.35: Compare our final_price with the median competitor final_price. Differences strictly above 1% suggest a 5% move; zero-stock products are skipped. Suggestions are manual and read-only. Fresh manifest cache bypass retained.",
    }
    Path("latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built v{NEW_VERSION}; SHA-256={archive_hash}")


if __name__ == "__main__":
    main()
