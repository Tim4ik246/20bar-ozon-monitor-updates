#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.5.1 unified UI & Competitor Monitor update.

Reads the verified v1.5.0 update ZIP from commit 06bdc4014f836f13fdad19ff6ce19d1a7b76d698
(or a local --base-zip), preserves every existing v1.5.0 feature, MySQL query,
Windows Credential Manager setup, persistent settings, and updater files, and
applies the new unified navy/light-blue-grey design plus a live-DB-backed
6-section Competitor Monitor workspace.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
BASE_VERSION = "1.5.0"
BASE_COMMIT = "06bdc4014f836f13fdad19ff6ce19d1a7b76d698"
NEW_VERSION = "1.5.1"
FILES = {
    "app.py",
    "update_utils.py",
    "requirements.txt",
    "Run_20BAR.bat",
    "Update_20BAR.ps1",
}
EXPECTED_BASE_SHA256 = "eeed329e9844d032f776f8c0205ae495391896ebf28f01a0439248515bbe2649"


def get_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "20BAR-Release-Builder/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def replace_once(source: str, old: str, new: str, description: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected one {description}; found {count}.")
    return source.replace(old, new, 1)


UNIFIED_THEME_CSS = r'''st.markdown(
    """
    <style>
      /* 20BAR Unified Design Standard (v1.5.1) */
      [data-testid="stAppViewContainer"],
      [data-testid="stMain"],
      .main {
        background-color: #F3F6FA;
        color: #0F1E36;
      }
      [data-testid="stHeader"] {
        background-color: rgba(243, 246, 250, 0.92);
      }
      .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2.2rem;
      }

      /* Deep navy sidebar */
      [data-testid="stSidebar"] {
        background-color: #0B1D3A;
        border-right: 1px solid #162E54;
      }
      [data-testid="stSidebar"] p,
      [data-testid="stSidebar"] label,
      [data-testid="stSidebar"] .stCaption,
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {
        color: #E2E8F0;
      }
      [data-testid="stSidebar"] h1,
      [data-testid="stSidebar"] h2,
      [data-testid="stSidebar"] h3,
      [data-testid="stSidebar"] strong {
        color: #FFFFFF;
      }
      [data-testid="stSidebar"] [data-baseweb="select"] > div,
      [data-testid="stSidebar"] input {
        background-color: #13294E !important;
        border-color: #243E6B !important;
        color: #FFFFFF !important;
        border-radius: 10px !important;
      }
      [data-testid="stSidebar"] [data-baseweb="select"] span,
      [data-testid="stSidebar"] [data-baseweb="select"] svg {
        color: #FFFFFF !important;
        fill: #E2E8F0 !important;
      }
      [data-testid="stSidebar"] [data-baseweb="tag"] {
        background-color: #1664FF !important;
        color: #FFFFFF !important;
        border-radius: 6px !important;
      }
      [data-testid="stSidebar"] [data-baseweb="tag"] span,
      [data-testid="stSidebar"] [data-baseweb="tag"] svg {
        color: #FFFFFF !important;
      }
      [data-testid="stSidebar"] button[kind="secondary"] {
        background-color: #13294E;
        border: 1px solid #243E6B;
        color: #E2E8F0;
        border-radius: 10px;
      }
      [data-testid="stSidebar"] button[kind="secondary"]:hover {
        background-color: #1A3666;
        border-color: #3B82F6;
        color: #FFFFFF;
      }
      [data-testid="stSidebar"] button[kind="primary"] {
        background-color: #1664FF;
        border: 1px solid #1664FF;
        color: #FFFFFF;
        border-radius: 10px;
        font-weight: 600;
      }
      [data-testid="stSidebar"] [data-testid="stExpander"] {
        background-color: #102446;
        border: 1px solid #243E6B;
        border-radius: 12px;
      }
      [data-testid="stSidebar"] hr {
        border-color: rgba(255, 255, 255, 0.12);
      }

      /* Cards, metrics, tables & tabs */
      [data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        padding: 15px 18px;
        border-radius: 14px;
        box-shadow: 0 1px 3px rgba(15, 30, 54, 0.04);
      }
      [data-testid="stMetricValue"] {
        color: #0F1E36;
        font-variant-numeric: tabular-nums;
      }
      [data-testid="stMetricLabel"] {
        color: #64748B;
      }
      [data-testid="stVerticalBlockBorderWrapper"] {
        background: #FFFFFF;
        border-color: #E2E8F0 !important;
        border-radius: 14px !important;
        box-shadow: 0 1px 3px rgba(15, 30, 54, 0.04);
      }
      [data-testid="stExpander"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
      }
      div[data-testid="stDataFrame"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
      }
      [data-testid="stMain"] button[kind="primary"],
      .main button[kind="primary"] {
        background-color: #1664FF;
        border: 1px solid #1664FF;
        color: #FFFFFF;
        border-radius: 10px;
        font-weight: 600;
      }
      [data-testid="stMain"] button[kind="primary"]:hover,
      .main button[kind="primary"]:hover {
        background-color: #1254D9;
        border-color: #1254D9;
      }
      [data-testid="stMain"] button[kind="secondary"],
      .main button[kind="secondary"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        color: #0F1E36;
        border-radius: 10px;
        font-weight: 500;
      }
      [data-testid="stMain"] button[kind="secondary"]:hover,
      .main button[kind="secondary"]:hover {
        border-color: #CBD5E1;
        background-color: #F8FAFC;
      }
      [data-baseweb="tab-list"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 4px;
        gap: 4px;
      }
      [data-baseweb="tab"] {
        border-radius: 8px;
        padding: 8px 14px;
        font-weight: 600;
        color: #64748B;
      }
      [aria-selected="true"][data-baseweb="tab"] {
        background-color: #1664FF !important;
        color: #FFFFFF !important;
      }
      .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 4px 2px 10px 2px;
      }
      .sidebar-brand-icon {
        width: 32px;
        height: 32px;
        border-radius: 8px;
        background: #1664FF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        color: #FFFFFF;
        font-size: 14px;
      }
      .sidebar-brand-text {
        font-size: 1.2rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #FFFFFF;
      }
      .small-muted {font-size: .88rem; opacity: .75;}
    </style>
    """,
    unsafe_allow_html=True,
)'''


SIDEBAR_BRAND_BLOCK = r'''
st.sidebar.markdown(
    '<div class="sidebar-brand"><div class="sidebar-brand-icon">20</div><div class="sidebar-brand-text">20BAR</div></div>',
    unsafe_allow_html=True,
)
'''


CHART_THEME_HELPER = r'''
def apply_20bar_chart_theme(fig: go.Figure) -> go.Figure:
    """Apply consistent 20BAR light-surface blue-accent chart styling."""
    fig.update_layout(
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color="#0F1E36"),
    )
    fig.update_xaxes(showgrid=False, linecolor="#E2E8F0", tickfont=dict(color="#64748B"))
    fig.update_yaxes(gridcolor="#E2E8F0", zerolinecolor="#E2E8F0", tickfont=dict(color="#64748B"))
    return fig
'''


SIDEBAR_NAV_BLOCK = r'''# ----------------------------- Main navigation (v1.5.1) -----------------------------
def go_to_page(page: str) -> None:
    """Button callback: switch the main section (runs before the page redraws)."""
    if page in NAV_PAGES:
        st.session_state["nav_page"] = page


def render_main_navigation() -> None:
    current_page = st.session_state.get("nav_page", "home")
    items = (
        ("home", tr("🏠 Главная", "🏠 Home")),
        ("our_monitor", tr("📉 Наш мониторинг", "📉 Our Monitor")),
        ("competitor_monitor", tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor")),
    )
    with st.sidebar:
        st.markdown(f"**{tr('Навигация', 'Navigation')}**")
        for page, label in items:
            st.button(
                label,
                key=f"nav_button_{page}",
                type="primary" if current_page == page else "secondary",
                on_click=go_to_page,
                args=(page,),
                width="stretch",
            )
        st.divider()
'''


COMPETITOR_MONITOR_BLOCK = r'''if nav_page == "competitor_monitor":
    st.subheader(tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor"))
    st.caption(tr(
        "Отдельный раздел от «Нашего мониторинга». Отображает реальные товары из вашей базы Product и состояние таблиц o_sellers_product / WBLink без вымышленных данных.",
        "Separate section from Our Monitor. Shows real products from your Product table and o_sellers_product / WBLink status without fabricated data.",
    ))

    comp_products = products.drop_duplicates(subset=["internal_id"]).copy()
    comp_stock_num = pd.to_numeric(comp_products["current_stock"], errors="coerce").fillna(0)
    comp_in_stock = int((comp_stock_num > 0).sum())

    try:
        o_sellers_cols = load_table_columns(db_cache_key, engine, "o_sellers_product")
        wblink_cols = load_table_columns(db_cache_key, engine, "WBLink")
        comp_obs_cols = load_table_columns(db_cache_key, engine, "competitor_observations")
    except SQLAlchemyError:
        o_sellers_cols = []
        wblink_cols = []
        comp_obs_cols = []

    comp_tabs = st.tabs([
        tr("📊 Обзор", "📊 Overview"),
        tr("📦 Товары и SKU", "📦 Products & SKUs"),
        tr("💰 История цен", "💰 Price History"),
        tr("📈 Продажи и остатки", "📈 Sales & Stock"),
        tr("🔔 Уведомления", "🔔 Alerts"),
        tr("⚙️ Парсер и схема БД", "⚙️ Parser & DB Plan"),
    ])

    with comp_tabs[0]:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(tr("Товаров 20BAR в Product", "20BAR products in Product"), f"{len(comp_products):,}".replace(",", " "))
        c2.metric(tr("Товаров в наличии (>0)", "Products in stock (>0)"), f"{comp_in_stock:,}".replace(",", " "))
        c3.metric(
            tr("Таблица o_sellers_product", "o_sellers_product table"),
            tr("Найдена", "Detected") if o_sellers_cols else tr("Не найдена", "Not found"),
            help=", ".join(o_sellers_cols) if o_sellers_cols else None,
        )
        c4.metric(
            tr("Наблюдения конкурентов", "Competitor observations"),
            tr("Подключено", "Connected") if comp_obs_cols else tr("Ожидает парсера", "Awaiting parser"),
        )

        st.info(tr(
            "Сбор публичных данных конкурентов Ozon и таблицы competitor_* запланированы для следующего этапа. Все цифры выше загружены в реальном времени из вашей базы MySQL.",
            "Public Ozon competitor collection and competitor_* tables are scheduled for the next stage. All metrics above are loaded live from your MySQL database.",
        ))

    with comp_tabs[1]:
        comp_search = st.text_input(
            tr("Поиск по коду или названию товара 20BAR", "Search 20BAR SKU or product name"),
            placeholder=tr("Например: TY5043", "e.g. TY5043"),
            key="comp_product_filter",
        )
        view_df = comp_products[["internal_id", "name", "price", "current_stock", "zavod"]].copy()
        if comp_search.strip():
            q = comp_search.strip().casefold()
            mask = (
                view_df["internal_id"].astype(str).str.casefold().str.contains(q, na=False)
                | view_df["name"].astype(str).str.casefold().str.contains(q, na=False)
            )
            view_df = view_df[mask]
        view_df = view_df.rename(columns={
            "internal_id": tr("Наш SKU (internal_id)", "Our SKU (internal_id)"),
            "name": tr("Название товара", "Product name"),
            "price": tr("Цена Product.price, ₽", "Product.price, ₽"),
            "current_stock": tr("Остаток 20BAR", "20BAR Stock"),
            "zavod": tr("Поставщик / завод", "Supplier / plant"),
        })
        st.dataframe(view_df, width="stretch", hide_index=True)

        with st.expander(tr("Структура существующих таблиц связей (o_sellers_product / WBLink)", "Existing link table structure (o_sellers_product / WBLink)")):
            st.markdown("**o_sellers_product**")
            st.code(", ".join(o_sellers_cols) if o_sellers_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))
            st.markdown("**WBLink**")
            st.code(", ".join(wblink_cols) if wblink_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))

    with comp_tabs[2]:
        st.markdown(tr("**Реальная история цен продажи (Sale) и цены Product по выбранному товару**", "**Actual Sale recorded price & Product.price for selected product**"))
        comp_ids = sorted(comp_products["internal_id"].dropna().astype(str).unique().tolist())
        if not comp_ids:
            st.info(tr("В таблице Product нет товаров.", "No products found in Product."))
        else:
            typed_comp_sku = st.text_input(
                tr("Код товара 20BAR", "20BAR Product ID"),
                value=comp_ids[0],
                key="comp_price_history_sku",
            )
            matched_sku = resolve_product_code(typed_comp_sku, comp_ids)
            if matched_sku is None:
                st.warning(tr("Товар с таким кодом не найден.", "No product with that ID was found."))
            else:
                sku_sales = build_daily_series(daily_raw, matched_sku, chart_start, today)
                sku_price_points = sku_sales.dropna(subset=["weighted_avg_price"])
                sku_row = comp_products[comp_products["internal_id"] == matched_sku].iloc[0]
                if sku_price_points.empty:
                    st.info(tr(
                        f"Для {matched_sku} за выбранный период нет записей цены продажи в Sale. Текущая базовая цена Product.price: {sku_row.get('price')}.",
                        f"No recorded Sale.price entries for {matched_sku} in this period. Current Product.price: {sku_row.get('price')}.",
                    ))
                else:
                    comp_price_fig = go.Figure()
                    comp_price_fig.add_trace(go.Scatter(
                        x=sku_price_points["sale_date"],
                        y=sku_price_points["weighted_avg_price"],
                        name=tr("Средняя цена продажи 20BAR (Sale), ₽", "20BAR avg recorded price (Sale), ₽"),
                        mode="lines+markers",
                        line=dict(color="#1664FF", width=3),
                    ))
                    if pd.notna(sku_row.get("price")):
                        comp_price_fig.add_hline(
                            y=float(sku_row["price"]),
                            line_dash="dash",
                            line_color="#60A5FA",
                            annotation_text=tr("Базовая Product.price", "Base Product.price"),
                        )
                    comp_price_fig.update_layout(
                        height=380,
                        template="plotly_white",
                        hovermode="x unified",
                        margin=dict(l=20, r=25, t=30, b=20),
                        xaxis=dict(title=tr("Дата", "Date"), type="date", tickformat="%d.%m.%Y"),
                        yaxis=dict(title=tr("Цена, ₽", "Price, ₽")),
                    )
                    apply_20bar_chart_theme(comp_price_fig)
                    st.plotly_chart(comp_price_fig, width="stretch", config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})
        st.caption(tr(
            "Кривая цены конкурента появится на этом графике после подключения таблицы competitor_observations.",
            "Competitor price series will overlay on this chart once competitor_observations is populated.",
        ))

    with comp_tabs[3]:
        st.markdown(tr("**Прозрачность по остаткам и продажам конкурентов**", "**Competitor stock & sales transparency policy**"))
        st.info(tr(
            "Мы разделяем точные факты и оценки: если Ozon не раскрывает точный остаток, отображается «Неизвестно», а не вымышленное число. Продажи конкурентов также помечаются как «Неизвестно» до проверки надёжной методики.",
            "We separate confirmed facts from estimates: if Ozon does not expose an exact stock count, Unknown is shown rather than an invented figure. Competitor sales remain Unknown until a validated method is established.",
        ))
        comp_ids_ss = sorted(comp_products["internal_id"].dropna().astype(str).unique().tolist())
        if comp_ids_ss:
            typed_ss_sku = st.text_input(
                tr("Посмотреть реальную историю остатков 20BAR (Product_History)", "Inspect real 20BAR stock history (Product_History)"),
                value=comp_ids_ss[0],
                key="comp_stock_history_sku",
            )
            matched_ss = resolve_product_code(typed_ss_sku, comp_ids_ss)
            if matched_ss:
                ss_hist = load_product_history(db_cache_key, engine, matched_ss, today + timedelta(days=1))
                ss_daily = build_daily_stock_series(ss_hist, chart_start, today)
                if ss_hist.empty or ss_daily[["quantity", "total_qty"]].notna().sum().sum() == 0:
                    st.info(tr(f"Нет записей Product_History для {matched_ss}.", f"No Product_History records for {matched_ss}."))
                else:
                    ss_fig = go.Figure()
                    ss_fig.add_trace(go.Scatter(
                        x=ss_daily["stock_date"], y=ss_daily["quantity"],
                        name=tr("Остаток 20BAR quantity", "20BAR stock quantity"),
                        mode="lines+markers", line=dict(color="#1664FF", width=3),
                    ))
                    ss_fig.add_trace(go.Scatter(
                        x=ss_daily["stock_date"], y=ss_daily["total_qty"],
                        name=tr("Общий остаток total_qty", "Total stock (total_qty)"),
                        mode="lines+markers", line=dict(color="#60A5FA", width=2, dash="dot"),
                    ))
                    ss_fig.update_layout(
                        height=350, template="plotly_white", hovermode="x unified",
                        margin=dict(l=20, r=25, t=25, b=20),
                        xaxis=dict(title=tr("Дата", "Date"), type="date", tickformat="%d.%m.%Y"),
                        yaxis=dict(title=tr("Количество, шт.", "Quantity, units"), rangemode="tozero"),
                    )
                    apply_20bar_chart_theme(ss_fig)
                    st.plotly_chart(ss_fig, width="stretch", config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})

    with comp_tabs[4]:
        st.markdown(tr("**Настраиваемые пороги уведомлений (подготовка)**", "**Configurable alert thresholds (preparation)**"))
        a1, a2 = st.columns(2)
        a1.number_input(tr("Порог снижения цены конкурента, %", "Competitor price drop threshold, %"), min_value=1, max_value=80, value=10, key="comp_alert_drop_pct")
        a2.number_input(tr("Порог роста цены конкурента, %", "Competitor price rise threshold, %"), min_value=1, max_value=80, value=15, key="comp_alert_rise_pct")
        st.info(tr(
            "Активных уведомлений пока нет — фоновый парсер ещё не запущен. После запуска здесь будут отображаться изменения цен, появление акций, пропадание наличия и ошибки сбора.",
            "No live alerts yet — the background collector is not active. Once enabled, price changes, new promotions, availability drops, and parser errors will appear here.",
        ))

    with comp_tabs[5]:
        st.markdown(tr("**План архитектуры парсера и раздельных таблиц БД**", "**Parser architecture & isolated DB tables plan**"))
        st.write(tr(
            "1. Регистрация ссылки/SKU и связка с нашим internal_id (уровень уверенности).\n"
            "2. Сбор только разрешённой публичной информации (без обхода CAPTCHA и блокировок).\n"
            "3. Извлечение цены, цены Ozon Карты, старой цены, акций и наличия.\n"
            "4. Валидация результата (сбой никогда не перезаписывает предыдущую валидную цену).\n"
            "5. Сохранение исторического снимка с отметкой времени в отдельные таблицы `competitor_*`.\n"
            "6. Расчёт изменений и отправка уведомлений коллегам.",
            "1. Register Ozon URL/SKU and match to our internal_id with match confidence.\n"
            "2. Collect permitted public information only (no CAPTCHA or anti-bot bypasses).\n"
            "3. Extract current price, Ozon Card price, old price, promotions, and availability.\n"
            "4. Validate observation (failures never overwrite valid previous prices).\n"
            "5. Save timestamped snapshots into isolated `competitor_*` tables.\n"
            "6. Compute deltas and trigger colleague alerts.",
        ))
        proposed_tables_df = pd.DataFrame([
            ("competitor_products", tr("Отслеживаемые ссылки и Ozon SKU", "Tracked competitor URLs & Ozon SKUs")),
            ("competitor_matches", tr("Связи с Product.internal_id и уверенность", "Links to Product.internal_id & match confidence")),
            ("competitor_observations", tr("История цен, Ozon Карты, акций и наличия", "Timestamped price, Ozon Card, promo & availability")),
            ("competitor_stock_history", tr("Наблюдаемые остатки и надёжность", "Stock snapshots & reliability flags")),
            ("competitor_sales_estimates", tr("Оценки продаж и методика (Уровень 3)", "Sales estimates & method (Level 3)")),
            ("competitor_parser_logs", tr("Ошибки и журнал сборов", "Errors and collection history")),
            ("competitor_alerts", tr("Сформированные уведомления", "Generated alerts")),
            ("competitor_settings", tr("Интервалы (1–3 ч) и пороги", "Polling intervals (1–3h) & thresholds")),
        ], columns=[tr("Таблица", "Table"), tr("Назначение", "Purpose")])
        st.dataframe(proposed_tables_df, width="stretch", hide_index=True)

    st.stop()
'''


def patch_v1_5_1(app: str) -> str:
    app = replace_once(
        app,
        f'APP_VERSION = "{BASE_VERSION}"',
        f'APP_VERSION = "{NEW_VERSION}"',
        "APP_VERSION declaration",
    )

    # 1) Upgrade CSS to the 20BAR unified design standard
    old_css = '''st.markdown(
    """
    <style>
      .block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
      [data-testid="stMetric"] {background: rgba(128,128,128,.07); padding: 14px 16px; border-radius: 12px;}
      div[data-testid="stDataFrame"] {border: 1px solid rgba(128,128,128,.2); border-radius: 10px;}
      .small-muted {font-size: .88rem; opacity: .75;}
    </style>
    """,
    unsafe_allow_html=True,
)'''
    app = replace_once(app, old_css, UNIFIED_THEME_CSS, "global CSS theme block")

    # 2) Add brand header at the top of the deep navy sidebar
    app = replace_once(
        app,
        "# Language selector is available even before the first database connection.",
        SIDEBAR_BRAND_BLOCK + "\n# Language selector is available even before the first database connection.",
        "sidebar brand insertion",
    )

    # 3) Wrap connection setup form cleanly inside a white bordered container
    old_conn_start = '''def render_connection_setup(existing: dict[str, str | int] | None = None) -> None:
    """First-run and edit form. Credentials are tested before being saved."""
    st.header(tr("🔐 Подключение к базе данных", "🔐 Database connection"))'''
    new_conn_start = '''def render_connection_setup(existing: dict[str, str | int] | None = None) -> None:
    """First-run and edit form. Credentials are tested before being saved."""
    with st.container(border=True):
        _render_connection_setup_inner(existing)


def _render_connection_setup_inner(existing: dict[str, str | int] | None = None) -> None:
    st.header(tr("🔐 Подключение к базе данных", "🔐 Database connection"))'''
    app = replace_once(app, old_conn_start, new_conn_start, "connection setup card wrapper")

    # 4) Insert chart theme helper right before load_table_columns
    app = replace_once(
        app,
        "@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        CHART_THEME_HELPER + "\n\n@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        "chart theme helper insertion",
    )

    # 5) Move main navigation into the deep navy sidebar (before Settings header)
    old_sidebar_start = '''# ----------------------------- Sidebar controls -----------------------------
st.sidebar.header(tr("Настройки", "Settings"))'''
    app = replace_once(
        app,
        old_sidebar_start,
        SIDEBAR_NAV_BLOCK + "\nrender_main_navigation()\nnav_page = st.session_state[\"nav_page\"]\n\n# ----------------------------- Sidebar controls -----------------------------\nst.sidebar.header(tr(\"Настройки\", \"Settings\"))",
        "move navigation to sidebar",
    )

    # 6) Remove the old horizontal top-bar navigation & placeholder block from before Fetch data
    old_top_nav_and_placeholder = '''# ----------------------------- Main navigation (v1.5.0) -----------------------------
def go_to_page(page: str) -> None:
    """Button callback: switch the main section (runs before the page redraws)."""
    if page in NAV_PAGES:
        st.session_state["nav_page"] = page


def render_main_navigation() -> None:
    current_page = st.session_state.get("nav_page", "home")
    items = (
        ("home", tr("🏠 Главная", "🏠 Home")),
        ("our_monitor", tr("📉 Наш мониторинг", "📉 Our Monitor")),
        ("competitor_monitor", tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor")),
    )
    for column, (page, label) in zip(st.columns(len(items)), items):
        with column:
            st.button(
                label,
                key=f"nav_button_{page}",
                type="primary" if current_page == page else "secondary",
                on_click=go_to_page,
                args=(page,),
                width="stretch",
            )
    st.divider()


render_main_navigation()
nav_page = st.session_state["nav_page"]

if nav_page == "competitor_monitor":
    st.subheader(tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor"))
    st.info(tr(
        "Раздел в разработке. Он будет работать отдельно от раздела «Наш мониторинг»: свои страницы, свои данные и свои расчёты. Данные конкурентов пока не собираются.",
        "This section is under development. It will work separately from Our Monitor, with its own pages, data and calculations. No competitor data is being collected yet.",
    ))
    st.caption(tr(
        "Раздел «Наш мониторинг» не затронут и работает как раньше.",
        "Our Monitor is unchanged and works as before.",
    ))
    st.stop()'''
    app = replace_once(app, old_top_nav_and_placeholder, "", "remove old horizontal top nav")

    # 7) Insert the real-DB-backed 6-section Competitor Monitor right before Our Monitor tabs
    old_our_monitor_marker = '''if nav_page == "home":
    st.stop()

# Our Monitor keeps its three original tabs.'''
    new_our_monitor_marker = '''if nav_page == "home":
    st.stop()

''' + COMPETITOR_MONITOR_BLOCK + '''

# Our Monitor keeps its three original tabs.'''
    app = replace_once(app, old_our_monitor_marker, new_our_monitor_marker, "insert live-DB Competitor Monitor")

    # 8) Style existing Plotly charts with 20BAR blue palette & light surface theme
    app = replace_once(
        app,
        '''        home_fig.add_trace(go.Bar(
            x=daily_14["sale_date"], y=daily_14["units"], name=tr("Продажи, шт.", "Units sold"),
            hovertemplate=tr("%{x|%d.%m}<br>Продано: %{y:,.0f} шт.<extra></extra>", "%{x|%d.%m}<br>Units sold: %{y:,.0f}<extra></extra>"),
        ))
        home_fig.add_trace(go.Scatter(
            x=daily_14["sale_date"], y=daily_14["average_7d"], name=tr("Среднее за 7 дней", "7-day average"),
            mode="lines", line=dict(width=3),
            hovertemplate=tr("%{x|%d.%m}<br>Среднее за 7 дней: %{y:.1f}<extra></extra>", "%{x|%d.%m}<br>7-day average: %{y:.1f}<extra></extra>"),
        ))''',
        '''        home_fig.add_trace(go.Bar(
            x=daily_14["sale_date"], y=daily_14["units"], name=tr("Продажи, шт.", "Units sold"),
            marker=dict(color="#93C5FD"),
            hovertemplate=tr("%{x|%d.%m}<br>Продано: %{y:,.0f} шт.<extra></extra>", "%{x|%d.%m}<br>Units sold: %{y:,.0f}<extra></extra>"),
        ))
        home_fig.add_trace(go.Scatter(
            x=daily_14["sale_date"], y=daily_14["average_7d"], name=tr("Среднее за 7 дней", "7-day average"),
            mode="lines", line=dict(color="#1664FF", width=3),
            hovertemplate=tr("%{x|%d.%m}<br>Среднее за 7 дней: %{y:.1f}<extra></extra>", "%{x|%d.%m}<br>7-day average: %{y:.1f}<extra></extra>"),
        ))''',
        "home_fig blue colors",
    )
    app = replace_once(
        app,
        '''        st.plotly_chart(home_fig, width="stretch", config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        '''        apply_20bar_chart_theme(home_fig)
        st.plotly_chart(home_fig, width="stretch", config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        "home_fig theme call",
    )

    app = replace_once(
        app,
        '''        weekly_fig.add_trace(go.Bar(
            x=weekly_totals["week_start"],
            y=weekly_totals["units"],
            name=tr("Продажи за неделю, шт.", "Weekly sales, units"),
            marker=dict(opacity=0.7),
            hovertemplate=tr("Неделя с %{x|%d.%m.%Y}<br>Продано: %{y:,.0f} шт.<extra></extra>", "Week starting %{x|%d.%m.%Y}<br>Sold: %{y:,.0f} units<extra></extra>"),
        ))
        weekly_fig.add_trace(go.Scatter(
            x=weekly_totals["week_start"],
            y=weekly_totals["four_week_avg"],
            name=tr("Среднее за 4 недели", "4-week average"),
            mode="lines+markers",
            line=dict(width=3),''',
        '''        weekly_fig.add_trace(go.Bar(
            x=weekly_totals["week_start"],
            y=weekly_totals["units"],
            name=tr("Продажи за неделю, шт.", "Weekly sales, units"),
            marker=dict(color="#93C5FD", opacity=0.85),
            hovertemplate=tr("Неделя с %{x|%d.%m.%Y}<br>Продано: %{y:,.0f} шт.<extra></extra>", "Week starting %{x|%d.%m.%Y}<br>Sold: %{y:,.0f} units<extra></extra>"),
        ))
        weekly_fig.add_trace(go.Scatter(
            x=weekly_totals["week_start"],
            y=weekly_totals["four_week_avg"],
            name=tr("Среднее за 4 недели", "4-week average"),
            mode="lines+markers",
            line=dict(color="#1664FF", width=3),''',
        "weekly_fig blue colors",
    )
    app = replace_once(
        app,
        '''        st.plotly_chart(
            weekly_fig,
            width="stretch",
            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
        )''',
        '''        apply_20bar_chart_theme(weekly_fig)
        st.plotly_chart(
            weekly_fig,
            width="stretch",
            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
        )''',
        "weekly_fig theme call",
    )

    app = replace_once(
        app,
        '''                    fig.add_trace(go.Bar(
                        x=chart_data["sale_date"],
                        y=chart_data["units"],
                        name=tr("Продажи за день, шт.", "Daily sales, units"),
                        marker=dict(opacity=0.62),
                        hovertemplate=tr("%{x|%d.%m.%Y}<br>Продано: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Sold: %{y} units<extra></extra>"),
                    ))
                    fig.add_trace(go.Scatter(
                        x=chart_data["sale_date"],
                        y=chart_data["rolling_7d"],
                        name=tr("Среднее за 7 дней", "7-day average"),
                        mode="lines",
                        line=dict(width=3),''',
        '''                    fig.add_trace(go.Bar(
                        x=chart_data["sale_date"],
                        y=chart_data["units"],
                        name=tr("Продажи за день, шт.", "Daily sales, units"),
                        marker=dict(color="#93C5FD", opacity=0.8),
                        hovertemplate=tr("%{x|%d.%m.%Y}<br>Продано: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Sold: %{y} units<extra></extra>"),
                    ))
                    fig.add_trace(go.Scatter(
                        x=chart_data["sale_date"],
                        y=chart_data["rolling_7d"],
                        name=tr("Среднее за 7 дней", "7-day average"),
                        mode="lines",
                        line=dict(color="#1664FF", width=3),''',
        "detail fig blue colors",
    )
    app = replace_once(
        app,
        '''                    st.plotly_chart(fig, width="stretch", config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        '''                    apply_20bar_chart_theme(fig)
                    st.plotly_chart(fig, width="stretch", config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        "detail fig theme call",
    )

    app = replace_once(
        app,
        '''                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["quantity"],
                            name=tr("Остаток quantity", "Stock quantity"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(width=3),
                            hovertemplate=tr("%{x|%d.%m.%Y}<br>Остаток: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Stock: %{y} units<extra></extra>"),
                        ))
                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["total_qty"],
                            name=tr("Общий остаток total_qty", "Total stock (total_qty)"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(width=3, dash="dot"),''',
        '''                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["quantity"],
                            name=tr("Остаток quantity", "Stock quantity"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(color="#1664FF", width=3),
                            hovertemplate=tr("%{x|%d.%m.%Y}<br>Остаток: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Stock: %{y} units<extra></extra>"),
                        ))
                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["total_qty"],
                            name=tr("Общий остаток total_qty", "Total stock (total_qty)"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(color="#60A5FA", width=2.5, dash="dot"),''',
        "stock_fig blue colors",
    )
    app = replace_once(
        app,
        '''                        st.plotly_chart(
                            stock_fig,
                            width="stretch",
                            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
                        )''',
        '''                        apply_20bar_chart_theme(stock_fig)
                        st.plotly_chart(
                            stock_fig,
                            width="stretch",
                            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
                        )''',
        "stock_fig theme call",
    )

    compile(app, "app.py", "exec")
    return app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-zip",
        type=Path,
        help="Local verified v1.5.0 update ZIP; omit in GitHub Actions to fetch the pinned release.",
    )
    args = parser.parse_args()

    if args.base_zip:
        source_data = args.base_zip.read_bytes()
    else:
        manifest_url = f"https://raw.githubusercontent.com/{REPO}/{BASE_COMMIT}/latest.json"
        source_manifest = json.loads(get_bytes(manifest_url).decode("utf-8"))
        if source_manifest.get("version") != BASE_VERSION:
            raise SystemExit(
                f"Expected source version {BASE_VERSION}; found {source_manifest.get('version')!r}."
            )
        source_zip_url = f"https://raw.githubusercontent.com/{REPO}/{BASE_COMMIT}/20BAR_Ozon_Monitor_Update.zip"
        source_data = get_bytes(source_zip_url)

    source_hash = hashlib.sha256(source_data).hexdigest()
    if source_hash.lower() != EXPECTED_BASE_SHA256.lower():
        raise SystemExit(
            f"Published source ZIP SHA-256 mismatch: expected {EXPECTED_BASE_SHA256}, got {source_hash}."
        )

    with zipfile.ZipFile(io.BytesIO(source_data), "r") as src:
        if set(src.namelist()) != FILES:
            raise SystemExit(f"Unexpected source ZIP contents: {sorted(src.namelist())}")
        bad = src.testzip()
        if bad:
            raise SystemExit(f"Source ZIP CRC failure: {bad}")
        members = {info.filename: (info, src.read(info.filename)) for info in src.infolist()}

    app = members["app.py"][1].decode("utf-8")
    patched_app = patch_v1_5_1(app)
    members["app.py"] = (members["app.py"][0], patched_app.encode("utf-8"))

    output_zip = Path("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(FILES):
            info, data = members[name]
            dst.writestr(info, data)

    with zipfile.ZipFile(output_zip, "r") as check:
        if set(check.namelist()) != FILES or check.testzip() is not None:
            raise SystemExit("Built ZIP failed inventory or CRC validation.")
        for name in FILES - {"app.py"}:
            if check.read(name) != members[name][1]:
                raise SystemExit(f"{name} changed unexpectedly.")
        built_app = check.read("app.py").decode("utf-8")
        compile(built_app, "app.py", "exec")

    sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    new_manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": sha256,
        "release_notes": "Applies the unified navy and light blue-grey 20BAR visual design across Home, Our Monitor, Competitor Monitor, sidebar, and DB login while preserving every v1.5.0 feature, setting, and calculation. Connects Competitor Monitor to real MySQL Product and link tables.",
        "release_notes_ru": "Обновлён единый дизайн 20BAR (тёмно-синяя боковая панель, светлый фон, белые карточки и синие графики) для всех разделов и окна входа. Все функции, настройки и расчёты v1.5.0 полностью сохранены; в «Мониторинге конкурентов» подключены реальные товары из базы.",
        "release_notes_en": "Unified 20BAR visual design across all pages and login with all v1.5.0 features preserved and real Product data wired into Competitor Monitor.",
    }
    Path("latest.json").write_text(
        json.dumps(new_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Built {NEW_VERSION}; SHA-256={sha256}; "
        f"ZIP size={output_zip.stat().st_size} bytes"
    )


if __name__ == "__main__":
    main()