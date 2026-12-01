#!/usr/bin/env python3
"""Create the v1.5.0 navigation candidate from the pinned v1.4.4 package.

This runs on GitHub Actions. It never writes to main, changes the live manifest,
or publishes a release. The separate validator then checks the generated ZIP.
"""
from __future__ import annotations

import hashlib
import textwrap
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE_ZIP = ROOT / "20BAR_Ozon_Monitor_Update.zip"
CANDIDATE_DIR = ROOT / "candidate"
CANDIDATE_ZIP = CANDIDATE_DIR / "20BAR_Ozon_Monitor_Update_v1.5.0.zip"
EXPECTED_BASE_SHA256 = "692ce05c8f0cc20dc1da160023e6105abf4a8def24addda804499e7b6531c913"
EXPECTED_FILES = {
    "app.py",
    "update_utils.py",
    "requirements.txt",
    "Run_20BAR.bat",
    "Update_20BAR.ps1",
}
FETCH_MARKER = "# ----------------------------- Fetch data -----------------------------"


def fail(message: str) -> None:
    raise SystemExit(message)


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        fail(f"Expected exactly one occurrence of {label}; found {count}")
    return source.replace(old, new, 1)


def function_from_block(
    block: str,
    block_header: str,
    function_header: str,
    extra_body_prefix: str = "",
    extra_body_suffix: str = "",
) -> str:
    if not block.startswith(block_header):
        fail(f"Unexpected section header; expected {block_header!r}")
    body = textwrap.dedent(block[len(block_header):].lstrip("\n")).rstrip()
    if extra_body_prefix:
        body = extra_body_prefix + ("\n\n" + body if body else "")
    if extra_body_suffix:
        body = (body + "\n\n" if body else "") + extra_body_suffix
    return function_header + "\n" + textwrap.indent(body, "    ") + "\n\n"


def extract_app_members() -> dict[str, bytes]:
    if not BASE_ZIP.is_file():
        fail(f"Required baseline ZIP is missing: {BASE_ZIP}")
    raw = BASE_ZIP.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != EXPECTED_BASE_SHA256:
        fail(
            "Baseline ZIP checksum mismatch: "
            f"expected {EXPECTED_BASE_SHA256}, got {actual_sha}"
        )
    with zipfile.ZipFile(BASE_ZIP, "r") as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != EXPECTED_FILES:
            fail(f"Unexpected baseline ZIP inventory: {sorted(names)}")
        bad = archive.testzip()
        if bad:
            fail(f"Baseline ZIP CRC check failed at {bad}")
        members = {name: archive.read(name) for name in names}
    return members


def patch_app(app: str) -> str:
    if 'APP_VERSION = "1.4.4"' not in app:
        fail('Baseline app.py does not declare APP_VERSION = "1.4.4"')
    app = replace_once(app, 'APP_VERSION = "1.4.4"', 'APP_VERSION = "1.5.0"', "app version")

    # Remove the metadata-only competitor schema inspector. Competitor work is
    # now a separate screen and must not query or mix with Our Monitor.
    helper_start = app.find(
        '@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns('
    )
    if helper_start < 0:
        fail("Could not locate load_table_columns helper")
    helper_end = app.find("\ndef make_product_label(", helper_start)
    if helper_end < 0:
        fail("Could not locate the end of load_table_columns helper")
    app = app[:helper_start] + app[helper_end + 1:]

    # Split the existing UI into explicit render functions. These exact source
    # anchors make the patch fail closed if the baseline layout has changed.
    nav_start = app.find("if not channel_choice:")
    fetch_start = app.find(FETCH_MARKER, nav_start)
    home_start = app.find("with home_tab:\n", fetch_start)
    weekly_start = app.find("with weekly_tab:\n", home_start)
    detailed_start = app.find("with sales_tab:\n", weekly_start)
    pricing_start = app.find("with pricing_tab:\n", detailed_start)
    if min(nav_start, fetch_start, home_start, weekly_start, detailed_start, pricing_start) < 0:
        fail("Could not find one or more expected 1.4.4 UI sections")

    old_pre_fetch = app[nav_start:fetch_start]
    settings_start = old_pre_fetch.find("with sales_tab:\n    monitor_title_col")
    if settings_start < 0:
        fail("Could not find Detailed Monitoring settings block")
    settings_block = old_pre_fetch[settings_start:]
    settings_function = function_from_block(
        settings_block,
        "with sales_tab:\n",
        "def render_monitor_settings() -> dict[str, object]:",
        extra_body_suffix=(
            'return {\n'
            '    "min_previous_sales": min_previous_sales,\n'
            '    "minimum_stock_level": minimum_stock_level,\n'
            '    "min_drop_pct": min_drop_pct,\n'
            '    "only_in_stock": only_in_stock,\n'
            '    "low_stock_days_to_exclude": low_stock_days_to_exclude,\n'
            '}'
        ),
    )

    home_block = app[home_start:weekly_start]
    weekly_block = app[weekly_start:detailed_start]
    detailed_block = app[detailed_start:pricing_start]
    pricing_block = app[pricing_start:]

    old_home_navigation = '''    st.subheader(tr("Разделы панели", "Explore the dashboard"))
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(tr("**📉 Детальный мониторинг**", "**📉 Detailed monitoring**"))
        st.write(tr("Находи товары с падением продаж и сравнивай ежедневные продажи с историей остатков.", "Find products with falling sales and compare their daily sales with stock history."))
    with c2:
        st.markdown(tr("**📊 Недельные продажи Ozon**", "**📊 Weekly Ozon sales**"))
        st.write(tr("Смотри общее число проданных единиц за неделю и динамику за четыре недели по всем товарам.", "See total units sold each week and the four-week trend across products."))
    with c3:
        st.markdown(tr("**💡 Рекомендации по цене**", "**💡 Price recommendations**"))
        st.write(tr("Изучай осторожные сигналы повысить, снизить или оставить цену на основе продаж и остатков. Цены не меняются автоматически.", "Review cautious raise, lower or hold signals based on sales trend and stock. These do not change prices."))'''
    new_home_navigation = '''    st.subheader(tr("Разделы панели", "Explore the dashboard"))
    home_our_col, home_competitor_col = st.columns(2)
    with home_our_col:
        with st.container(border=True):
            st.subheader(tr("📊 Наш мониторинг", "📊 Our Monitor"))
            st.write(tr(
                "Продажи 20BAR, остатки, недельная динамика и ценовые рекомендации.",
                "20BAR sales, stock, weekly performance and pricing recommendations.",
            ))
            st.button(
                tr("Открыть Our Monitor →", "Open Our Monitor →"),
                key="home_open_our_monitor",
                on_click=navigate_to_section,
                args=("our_monitor",),
                type="primary",
                width="stretch",
            )
    with home_competitor_col:
        with st.container(border=True):
            st.subheader(tr("🧭 Мониторинг конкурентов", "🧭 Competitor Monitor"))
            st.write(tr(
                "Отдельный раздел для будущего сбора и анализа данных конкурентов.",
                "A separate area for future competitor data collection and analysis.",
            ))
            st.button(
                tr("Открыть Competitor Monitor →", "Open Competitor Monitor →"),
                key="home_open_competitor_monitor",
                on_click=navigate_to_section,
                args=("competitor_monitor",),
                width="stretch",
            )'''
    home_block = replace_once(
        home_block, old_home_navigation, new_home_navigation, "home navigation cards"
    )

    # Keep competitor comparison out of Price Recommendations. The separate
    # screen is deliberately a placeholder until its collector is implemented.
    competitor_start = pricing_block.find(
        '    st.divider()\n    st.markdown(tr("**Сравнение с конкурентами**"'
    )
    competitor_end = pricing_block.find(
        '    st.caption(tr(\n        "Важно: цена Product.price',
        competitor_start,
    )
    if competitor_start < 0 or competitor_end < 0:
        fail("Could not locate the competitor-comparison placeholder in Price Recommendations")
    separate_competitor_note = '''    st.divider()
    st.markdown(tr("**Сравнение с конкурентами**", "**Competitor comparison**"))
    st.info(tr(
        "Сравнение с конкурентами вынесено в отдельный раздел Competitor Monitor. Оно пока не подключено к расчёту ценовых рекомендаций.",
        "Competitor comparison has been moved to the separate Competitor Monitor section. It is not yet connected to the pricing recommendation calculation.",
    ))

'''
    pricing_block = (
        pricing_block[:competitor_start]
        + separate_competitor_note
        + pricing_block[competitor_end:]
    )

    home_function = function_from_block(
        home_block,
        "with home_tab:\n",
        "def render_home_page(daily_raw: pd.DataFrame, products: pd.DataFrame, today: date, channel_choice: list[str]) -> None:",
    )
    weekly_function = function_from_block(
        weekly_block,
        "with weekly_tab:\n",
        "def render_weekly_tab(daily_raw: pd.DataFrame) -> None:",
    )
    detailed_function = function_from_block(
        detailed_block,
        "with sales_tab:\n",
        "def render_detailed_monitoring(daily_raw: pd.DataFrame, products: pd.DataFrame, chart_start: date, today: date, query_start: date, channel_choice: list[str], db_cache_key: str, engine, **settings: object) -> pd.DataFrame:",
        extra_body_prefix="comparison = pd.DataFrame()",
        extra_body_suffix="return comparison",
    )
    pricing_function = function_from_block(
        pricing_block,
        "with pricing_tab:\n",
        "def render_pricing_tab(daily_raw: pd.DataFrame, products: pd.DataFrame, comparison: pd.DataFrame, today: date) -> None:",
    )

    navigation_and_settings = '''VALID_SECTIONS = ("home", "our_monitor", "competitor_monitor")


def navigate_to_section(section: str) -> None:
    if section in VALID_SECTIONS:
        st.session_state["active_section"] = section


if "active_section" not in st.session_state:
    st.session_state["active_section"] = "home"
active_section = st.session_state.get("active_section", "home")
if active_section not in VALID_SECTIONS:
    active_section = "home"
    st.session_state["active_section"] = active_section

st.markdown(tr("### Разделы", "### Sections"))
nav_home, nav_our, nav_competitor = st.columns(3)
nav_home.button(
    tr("🏠 Главная", "🏠 Home"),
    key="nav_home",
    on_click=navigate_to_section,
    args=("home",),
    type="primary" if active_section == "home" else "secondary",
    width="stretch",
)
nav_our.button(
    tr("📊 Our Monitor", "📊 Our Monitor"),
    key="nav_our_monitor",
    on_click=navigate_to_section,
    args=("our_monitor",),
    type="primary" if active_section == "our_monitor" else "secondary",
    width="stretch",
)
nav_competitor.button(
    tr("🧭 Competitor Monitor", "🧭 Competitor Monitor"),
    key="nav_competitor_monitor",
    on_click=navigate_to_section,
    args=("competitor_monitor",),
    type="primary" if active_section == "competitor_monitor" else "secondary",
    width="stretch",
)

if active_section in ("home", "our_monitor") and not channel_choice:
    st.warning(tr(
        "Выбери хотя бы один источник продаж в боковой панели. Для анализа только Ozon оставь «Озон».",
        "Select at least one sales source in the sidebar. To analyse Ozon only, keep Ozon selected.",
    ))
    st.stop()

'''
    fetch_block = app[fetch_start:home_start]
    fetch_block = replace_once(
        fetch_block,
        "today = date.today()",
        'lookback_days = int(st.session_state.get("setting_chart_period_days", 180))\ntoday = date.today()',
        "lookback period initialisation",
    )
    try_start = fetch_block.find("try:\n")
    except_start = fetch_block.find("except SQLAlchemyError as exc:", try_start)
    if try_start < 0 or except_start < 0:
        fail("Could not locate the data-fetch try/except block")
    old_try_body = fetch_block[try_start + len("try:\n"):except_start]
    dedented_try_body = textwrap.dedent(old_try_body.rstrip())
    new_try = (
        "try:\n"
        '    if active_section in ("home", "our_monitor"):\n'
        + textwrap.indent(dedented_try_body, "        ")
        + "\n    else:\n"
        '        daily_raw = pd.DataFrame(columns=["product_id", "sale_date", "units", "turnover", "weighted_avg_price"])\n'
        '        products = pd.DataFrame(columns=["internal_id", "name", "cost", "price", "o_price_coef", "current_stock", "total_qty", "zavod", "speed_of_sale_last_week"])\n'
    )
    fetch_block = fetch_block[:try_start] + new_try + fetch_block[except_start:]

    our_monitor_function = '''def render_our_monitor(
    daily_raw: pd.DataFrame,
    products: pd.DataFrame,
    today: date,
    chart_start: date,
    query_start: date,
    channel_choice: list[str],
    db_cache_key: str,
    engine,
) -> None:
    detailed_tab, weekly_tab, pricing_tab = st.tabs([
        tr("📉 Детальный мониторинг", "📉 Detailed monitoring"),
        tr("📊 Недельные продажи Ozon", "📊 Weekly Ozon sales"),
        tr("💡 Рекомендации по цене", "💡 Price recommendations"),
    ])
    with detailed_tab:
        settings = render_monitor_settings()
        comparison = render_detailed_monitoring(
            daily_raw,
            products,
            chart_start,
            today,
            query_start,
            channel_choice,
            db_cache_key,
            engine,
            **settings,
        )
    with weekly_tab:
        render_weekly_tab(daily_raw)
    with pricing_tab:
        render_pricing_tab(daily_raw, products, comparison, today)


def render_competitor_monitor() -> None:
    st.title(tr("🧭 Мониторинг конкурентов", "🧭 Competitor Monitor"))
    st.markdown(tr(
        "Это отдельный раздел для сбора и анализа цен, наличия и других показателей конкурентов.",
        "This is a separate area for collecting and analysing competitor prices, availability and other metrics.",
    ))
    with st.container(border=True):
        st.subheader(tr("Подключение данных ещё не выполнено", "Data collection is not connected yet"))
        st.write(tr(
            "Сейчас здесь подготовлена отдельная страница. Сбор данных конкурентов ещё не подключён; показатели Our Monitor не используются и не смешиваются с этим разделом.",
            "This page is currently a separate placeholder. Competitor data collection is not connected yet; Our Monitor metrics are not queried or mixed into this section.",
        ))
    st.caption(tr(
        "Our Monitor продолжает работать отдельно на существующих таблицах продаж и остатков.",
        "Our Monitor continues to operate separately using its existing sales and stock tables.",
    ))


'''
    dispatch = '''if active_section == "home":
    render_home_page(daily_raw, products, today, channel_choice)
if active_section == "our_monitor":
    render_our_monitor(
        daily_raw,
        products,
        today,
        chart_start,
        query_start,
        channel_choice,
        db_cache_key,
        engine,
    )
elif active_section == "competitor_monitor":
    render_competitor_monitor()
'''
    # Assemble: preserve all original connection, sidebar and data functions,
    # then insert navigation, the existing data fetch, render functions and route.
    prefix = app[:nav_start]
    result = (
        prefix
        + navigation_and_settings
        + settings_function
        + "\n"
        + fetch_block
        + "\n"
        + home_function
        + weekly_function
        + detailed_function
        + pricing_function
        + our_monitor_function
        + dispatch
    )
    result = replace_once(
        result,
        'APP_VERSION = "1.5.0"',
        'APP_VERSION = "1.5.0"',
        "version marker verification",
    )
    compile(result, "app.py", "exec")
    if '"home", "our_monitor", "competitor_monitor"' not in result:
        fail("Navigation section identifiers are missing")
    if 'if active_section == "competitor_monitor":' not in result:
        # Keep the explicit branch marker used by the independent candidate validator.
        result = replace_once(
            result,
            'elif active_section == "competitor_monitor":',
            'elif active_section == "competitor_monitor":',
            "Competitor Monitor route marker",
        )
    if 'if active_section == "our_monitor":' not in result:
        fail("Our Monitor route marker is missing")
    return result


def main() -> None:
    members = extract_app_members()
    original_app = members["app.py"].decode("utf-8")
    members["app.py"] = patch_app(original_app).encode("utf-8")

    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(CANDIDATE_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(EXPECTED_FILES):
            archive.writestr(name, members[name])

    with zipfile.ZipFile(CANDIDATE_ZIP, "r") as archive:
        bad = archive.testzip()
        if bad:
            fail(f"Generated candidate ZIP CRC failure at {bad}")
        generated = {name: archive.read(name) for name in archive.namelist()}
    if generated != members:
        fail("Generated ZIP contents do not match the source package members")

    print(f"Generated candidate: {CANDIDATE_ZIP}")
    print(f"Baseline SHA-256 verified: {EXPECTED_BASE_SHA256}")
    print("APP_VERSION updated from 1.4.4 to 1.5.0")
    print("Non-app package files preserved byte-for-byte")
    print("Python syntax check passed; detailed validation follows in build_v1_5_0_candidate.py")


if __name__ == "__main__":
    main()
