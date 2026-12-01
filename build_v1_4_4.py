#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.4.4 persistent-settings update."""

import argparse
import hashlib
import json
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
BASE_VERSION = "1.4.3"
BASE_COMMIT = "6a92c740ae1c5f807491b78234729b9ee4f27375"
NEW_VERSION = "1.4.4"
FILES = {
    "app.py",
    "update_utils.py",
    "requirements.txt",
    "Run_20BAR.bat",
    "Update_20BAR.ps1",
}
EXPECTED_BASE_SHA256 = "9ff6dbf5fd015f888aa704996e88de99ce2624bc77cb7a38738b35983e6dec88"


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


def patch_app(app: str) -> str:
    app = replace_once(
        app,
        f'APP_VERSION = "{BASE_VERSION}"',
        f'APP_VERSION = "{NEW_VERSION}"',
        "app version declaration",
    )
    app = replace_once(
        app,
        "from sqlalchemy import create_engine, text",
        "from sqlalchemy import bindparam, create_engine, text",
        "SQLAlchemy import",
    )

    helper = r'''

@st.cache_data(ttl=300, show_spinner=False)
def load_candidate_stock_history(
    cache_key: str,
    _engine,
    product_ids: tuple[str, ...],
    start_date: date,
    end_date_exclusive: date,
) -> pd.DataFrame:
    """Load stock history for candidate products in one batched query.

    Include each product's last snapshot before the window, so daily forward-fill
    can correctly represent stock at the start of the 30-day period. The second
    part of the UNION loads all snapshots inside the window.
    """
    columns = ["product_id", "snapshot_at", "quantity", "total_qty"]
    if not product_ids:
        return pd.DataFrame(columns=columns)

    sql = text(
        """
        SELECT
            h.INTERNAL_ID AS product_id,
            h.`data` AS snapshot_at,
            h.quantity,
            h.total_qty
        FROM Product_History AS h
        INNER JOIN (
            SELECT INTERNAL_ID, MAX(`data`) AS last_snapshot_at
            FROM Product_History
            WHERE INTERNAL_ID IN :product_ids
              AND `data` < :start_datetime
            GROUP BY INTERNAL_ID
        ) AS previous_snapshot
          ON previous_snapshot.INTERNAL_ID = h.INTERNAL_ID
         AND previous_snapshot.last_snapshot_at = h.`data`

        UNION ALL

        SELECT
            INTERNAL_ID AS product_id,
            `data` AS snapshot_at,
            quantity,
            total_qty
        FROM Product_History
        WHERE INTERNAL_ID IN :product_ids
          AND `data` >= :start_datetime
          AND `data` < :end_datetime

        ORDER BY product_id, snapshot_at
        """
    ).bindparams(bindparam("product_ids", expanding=True))

    frame = pd.read_sql(
        sql,
        _engine,
        params={
            "product_ids": list(product_ids),
            "start_datetime": datetime.combine(start_date, datetime.min.time()),
            "end_datetime": datetime.combine(end_date_exclusive, datetime.min.time()),
        },
    )
    if frame.empty:
        return pd.DataFrame(columns=columns)

    frame["product_id"] = frame["product_id"].astype(str).str.strip()
    frame["snapshot_at"] = pd.to_datetime(frame["snapshot_at"], errors="coerce")
    frame["quantity"] = pd.to_numeric(frame["quantity"], errors="coerce")
    frame["total_qty"] = pd.to_numeric(frame["total_qty"], errors="coerce")
    return frame.dropna(subset=["snapshot_at"]).sort_values(
        ["product_id", "snapshot_at"]
    )


def count_low_stock_days(
    history: pd.DataFrame,
    start_date: date,
    end_date: date,
    minimum_stock: int,
) -> int | None:
    """Count known days below the minimum stock level; None means no history."""
    if history.empty:
        return None

    daily_stock = build_daily_stock_series(history, start_date, end_date)
    quantity = pd.to_numeric(daily_stock["quantity"], errors="coerce")
    known_days = quantity.notna()
    if not known_days.any():
        return None
    return int((quantity[known_days] < int(minimum_stock)).sum())
'''
    app = replace_once(
        app,
        "\ndef build_daily_stock_series(\n",
        helper + "\n\ndef build_daily_stock_series(\n",
        "historical stock helper insertion point",
    )

    old_settings = '''            min_previous_sales = st.number_input(
                tr("Минимум продаж в предыдущие 30 дней", "Minimum sales in previous 30 days"),
                min_value=1,
                max_value=500,
                value=5,
                step=1,
            )
        with monitor_right:
'''
    new_settings = '''            min_previous_sales = st.number_input(
                tr("Минимум продаж в предыдущие 30 дней", "Minimum sales in previous 30 days"),
                min_value=1,
                max_value=500,
                value=5,
                step=1,
            )
            minimum_stock_level = st.number_input(
                tr("Минимальный исторический остаток (шт.)", "Minimum historical stock (units)"),
                min_value=0,
                max_value=1000,
                value=5,
                step=1,
                help=tr(
                    "Если остаток ниже этого значения в течение заданного числа дней, товар исключается. 0 отключает проверку.",
                    "If stock is below this value for the selected number of days, the product is excluded. 0 disables this check.",
                ),
            )
        with monitor_right:
'''
    app = replace_once(app, old_settings, new_settings, "Detailed Monitoring minimum-stock control")

    old_stock_checkbox = '''            only_in_stock = st.checkbox(
                tr("Только товары с остатком больше 0", "Only products with stock above 0"),
                value=True,
            )
    st.caption(tr(
        "Эти настройки применяются только к разделу детального мониторинга.",
        "These settings apply only to the Detailed Monitoring section.",
    ))
'''
    new_stock_checkbox = '''            only_in_stock = st.checkbox(
                tr("Только товары с остатком больше 0", "Only products with stock above 0"),
                value=True,
            )
            low_stock_days_to_exclude = st.number_input(
                tr("Дней с низким остатком для исключения", "Low-stock days required for exclusion"),
                min_value=1,
                max_value=30,
                value=16,
                step=1,
                help=tr(
                    "Товар исключается, если остаток был ниже заданного минимума не менее этого числа дней из последних 30 полных дней.",
                    "A product is excluded when stock was below the selected minimum for at least this many of the latest 30 complete days.",
                ),
            )
    st.caption(tr(
        "Эти настройки применяются только к разделу детального мониторинга.",
        "These settings apply only to the Detailed Monitoring section.",
    ))
    st.caption(tr(
        "Историческая проверка использует Product_History.quantity (внутренний остаток из базы, а не подтверждённый остаток на карточке Ozon). Между снимками используется последнее известное значение. Если истории по товару нет, он не исключается по этому правилу.",
        "The historical check uses Product_History.quantity (internal database stock, not confirmed stock on the Ozon listing). The last known value is carried between snapshots. Products without history are not excluded by this rule.",
    ))
'''
    app = replace_once(app, old_stock_checkbox, new_stock_checkbox, "Detailed Monitoring low-stock days control")

    old_filter = '''            comparison = comparison[
                (comparison["sold_previous_30"] >= int(min_previous_sales))
                & (comparison["drop_percent"] >= int(min_drop_pct))
            ]
            if only_in_stock:
'''
    new_filter = '''            comparison = comparison[
                (comparison["sold_previous_30"] >= int(min_previous_sales))
                & (comparison["drop_percent"] >= int(min_drop_pct))
            ]

            # Exclude apparent sales declines that coincide with sustained low
            # internal stock during the latest 30 complete days. Missing stock
            # history is treated as unknown, not as zero stock.
            comparison["low_stock_days"] = float("nan")
            if int(minimum_stock_level) > 0 and not comparison.empty:
                candidate_ids = tuple(sorted(
                    comparison["product_id"].dropna().astype(str).unique().tolist()
                ))
                if candidate_ids:
                    try:
                        with st.spinner(tr("Проверяю историю остатков товаров...", "Checking product stock history...")):
                            candidate_stock_history = load_candidate_stock_history(
                                db_cache_key,
                                engine,
                                candidate_ids,
                                recent_start,
                                recent_end_exclusive,
                            )
                    except Exception as exc:
                        st.error(tr(
                            "Не удалось проверить исторические остатки. Список ценовых кандидатов остановлен, чтобы не показывать результаты без работающего фильтра остатков.",
                            "Could not check historical stock. Candidate results have been stopped so products are not shown without the requested stock filter.",
                        ))
                        st.code(str(exc))
                        st.stop()

                    low_stock_by_product = {}
                    if not candidate_stock_history.empty:
                        for product_id, product_history in candidate_stock_history.groupby("product_id", sort=False):
                            low_stock_by_product[str(product_id)] = count_low_stock_days(
                                product_history,
                                recent_start,
                                recent_end_exclusive - timedelta(days=1),
                                int(minimum_stock_level),
                            )
                    comparison["low_stock_days"] = comparison["product_id"].astype(str).map(low_stock_by_product)
                    comparison["low_stock_days"] = pd.to_numeric(
                        comparison["low_stock_days"], errors="coerce"
                    )
                    comparison = comparison[
                        comparison["low_stock_days"].isna()
                        | (comparison["low_stock_days"] < int(low_stock_days_to_exclude))
                    ]

            if only_in_stock:
'''
    app = replace_once(app, old_filter, new_filter, "candidate historical stock filter insertion point")

    old_table_start = '''                display = comparison[[
                    "product_id", "name", "sold_previous_30", "sold_last_30", "drop_percent",
                    "lost_sales", "current_stock", "cost", "price", "o_price_coef"
                ]].copy()
                display = display.rename(columns={
'''
    new_table_start = '''                display_columns = [
                    "product_id", "name", "sold_previous_30", "sold_last_30", "drop_percent",
                    "lost_sales", "current_stock", "cost", "price", "o_price_coef"
                ]
                if int(minimum_stock_level) > 0:
                    display_columns.insert(6, "low_stock_days")
                display = comparison[display_columns].copy()
                display = display.rename(columns={
'''
    app = replace_once(app, old_table_start, new_table_start, "candidate table display columns")
    old_rename = '''                    "current_stock": tr("Остаток", "Stock"),
                    "cost": tr("Себестоимость, ₽", "Cost, ₽"),
'''
    new_rename = '''                    "current_stock": tr("Остаток", "Stock"),
                    "low_stock_days": tr("Дней с низким остатком", "Low-stock days"),
                    "cost": tr("Себестоимость, ₽", "Cost, ₽"),
'''
    app = replace_once(app, old_rename, new_rename, "candidate low-stock days column label")

    old_metric = '''            m4.metric(tr("Кандидатов с падением", "Declining products"), f"{falling_count}", help=tr(f"Порог: падение не менее {min_drop_pct}% и минимум {min_previous_sales} продаж в предыдущем периоде.", f"Threshold: at least {min_drop_pct}% decline and {min_previous_sales} sales in the previous period."))
'''
    new_metric = '''            stock_metric_help = (
                tr(
                    f"Также исключаются товары с остатком ниже {int(minimum_stock_level)} шт. не менее {int(low_stock_days_to_exclude)} дней за последние 30 дней.",
                    f"Also excludes products with stock below {int(minimum_stock_level)} units for at least {int(low_stock_days_to_exclude)} of the latest 30 days.",
                )
                if int(minimum_stock_level) > 0
                else tr("Исторический фильтр остатков отключён.", "Historical stock filter is disabled.")
            )
            m4.metric(
                tr("Кандидатов с падением", "Declining products"),
                f"{falling_count}",
                help=tr(
                    f"Порог: падение не менее {min_drop_pct}% и минимум {min_previous_sales} продаж в предыдущем периоде. {stock_metric_help}",
                    f"Threshold: at least {min_drop_pct}% decline and {min_previous_sales} sales in the previous period. {stock_metric_help}",
                ),
            )
'''
    app = replace_once(app, old_metric, new_metric, "declining candidates metric help")

    compile(app, "app.py", "exec")
    return app



def patch_settings_persistence(app: str) -> str:
    """Give dashboard preferences stable identities, persistence and scoped resets."""
    def rep(old: str, new: str, label: str) -> None:
        nonlocal app
        app = replace_once(app, old, new, label)

    app = replace_once(app, 'APP_VERSION = "1.4.3"', 'APP_VERSION = "1.4.4"', "app version")

    persistence_block = r'''

# ----------------------------- Persistent dashboard settings -----------------------------
DASHBOARD_SETTINGS_FILE = APP_CONFIG_DIR / "dashboard_settings.json"
DASHBOARD_SETTING_DEFAULTS = {
    "sales_source_choice": ["Озон"],
    "setting_chart_period_days": 180,
    "setting_min_previous_sales": 5,
    "setting_minimum_stock_level": 5,
    "setting_min_drop_pct": 30,
    "setting_only_in_stock": True,
    "setting_low_stock_days_to_exclude": 16,
    "detail_product_search": "",
    "show_average_sale_price": False,
    "pricing_product_search": "",
}


def load_dashboard_settings() -> dict:
    """Load per-Windows-user dashboard preferences, with safe defaults."""
    try:
        loaded = json.loads(DASHBOARD_SETTINGS_FILE.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            loaded = {}
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        loaded = {}

    result = dict(DASHBOARD_SETTING_DEFAULTS)
    sources = loaded.get("sales_source_choice", result["sales_source_choice"])
    if isinstance(sources, list):
        result["sales_source_choice"] = [value for value in sources if value in ("Озон", "Озон2")]

    try:
        value = int(loaded.get("setting_chart_period_days", result["setting_chart_period_days"]))
        if value in (60, 90, 180, 365):
            result["setting_chart_period_days"] = value
    except (TypeError, ValueError):
        pass

    for key, low, high in (
        ("setting_min_previous_sales", 1, 500),
        ("setting_minimum_stock_level", 0, 1000),
        ("setting_min_drop_pct", 10, 90),
        ("setting_low_stock_days_to_exclude", 1, 30),
    ):
        try:
            value = int(loaded.get(key, result[key]))
            if low <= value <= high:
                result[key] = value
        except (TypeError, ValueError):
            pass

    for key in ("setting_only_in_stock", "show_average_sale_price"):
        if isinstance(loaded.get(key), bool):
            result[key] = loaded[key]

    for key in ("detail_product_search", "pricing_product_search"):
        value = loaded.get(key, result[key])
        if isinstance(value, str):
            result[key] = value[:120]
    return result


def save_dashboard_settings() -> None:
    """Persist current dashboard settings without storing credentials."""
    settings = {
        key: st.session_state.get(key, default)
        for key, default in DASHBOARD_SETTING_DEFAULTS.items()
    }
    selected_sources = settings.get("sales_source_choice", ["Озон"])
    if not isinstance(selected_sources, (list, tuple)):
        selected_sources = []
    settings["sales_source_choice"] = [
        value for value in selected_sources
        if value in ("Озон", "Озон2")
    ]
    for key in ("detail_product_search", "pricing_product_search"):
        settings[key] = str(settings[key] or "")[:120]

    APP_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temp_file = DASHBOARD_SETTINGS_FILE.with_suffix(".tmp")
    temp_file.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp_file.replace(DASHBOARD_SETTINGS_FILE)


def persist_dashboard_settings() -> None:
    """Widget callback: save values before Streamlit reruns the script."""
    try:
        save_dashboard_settings()
        st.session_state.pop("dashboard_settings_save_error", None)
    except Exception as exc:
        st.session_state["dashboard_settings_save_error"] = str(exc)


def reset_setting_group(values: dict) -> None:
    """Reset only the selected settings group."""
    for key, value in values.items():
        st.session_state[key] = value
    persist_dashboard_settings()


def reset_sales_source_settings() -> None:
    reset_setting_group({"sales_source_choice": ["Озон"]})


def reset_detailed_monitoring_settings() -> None:
    reset_setting_group({
        "setting_chart_period_days": 180,
        "setting_min_previous_sales": 5,
        "setting_minimum_stock_level": 5,
        "setting_min_drop_pct": 30,
        "setting_only_in_stock": True,
        "setting_low_stock_days_to_exclude": 16,
    })


def reset_product_detail_settings() -> None:
    reset_setting_group({
        "detail_product_search": "",
        "show_average_sale_price": False,
    })


def reset_pricing_settings() -> None:
    reset_setting_group({"pricing_product_search": ""})
'''
    rep(
        "\n\n# ----------------------------- Page setup -----------------------------",
        persistence_block + "\n\n# ----------------------------- Page setup -----------------------------",
        "persistent settings helpers",
    )
    rep(
        '''if "language_choice" not in st.session_state:
    st.session_state["language_choice"] = BOOT_LANGUAGE


''',
        '''if "language_choice" not in st.session_state:
    st.session_state["language_choice"] = BOOT_LANGUAGE

if "_dashboard_settings_initialized" not in st.session_state:
    for setting_key, setting_value in load_dashboard_settings().items():
        st.session_state[setting_key] = setting_value
    st.session_state["_dashboard_settings_initialized"] = True


''',
        "settings initialization",
    )
    rep(
        '''                placeholder="https://raw.githubusercontent.com/OWNER/REPO/main/latest.json",
                help=tr(''',
        '''                placeholder="https://raw.githubusercontent.com/OWNER/REPO/main/latest.json",
                key="update_manifest_url_input",
                help=tr(''',
        "stable update URL widget key",
    )
    rep(
        '''        current_url = load_update_manifest_url()
        with st.form("update_channel_form"):''',
        '''        current_url = load_update_manifest_url()
        if "update_manifest_url_input" not in st.session_state:
            st.session_state["update_manifest_url_input"] = current_url
        with st.form("update_channel_form"):''',
        "update URL state initialization",
    )
    rep(
        '''                value=current_url,
                placeholder="https://raw.githubusercontent.com/OWNER/REPO/main/latest.json",''',
        '''                placeholder="https://raw.githubusercontent.com/OWNER/REPO/main/latest.json",''',
        "update URL value removal",
    )
    rep(
        '''    defaults = existing or {}
    with st.form("db_connection_setup"):''',
        '''    defaults = existing or {}
    connection_widget_defaults = {
        "db_host_input": str(defaults.get("host", "")),
        "db_port_input": int(defaults.get("port", 3306)),
        "db_name_input": str(defaults.get("database", "")),
        "db_username_input": str(defaults.get("username", "")),
    }
    for widget_key, default_value in connection_widget_defaults.items():
        if widget_key not in st.session_state:
            st.session_state[widget_key] = default_value
    with st.form("db_connection_setup"):''',
        "database form state initialization",
    )
    rep(
        '''        host = st.text_input(tr("Хост базы данных", "Database host"), value=str(defaults.get("host", "")), placeholder="db.example.com")
        port = st.number_input(tr("Порт", "Port"), min_value=1, max_value=65535, value=int(defaults.get("port", 3306)), step=1)
        database = st.text_input(tr("Имя базы данных", "Database name"), value=str(defaults.get("database", "")))
        username = st.text_input(tr("Ваш логин MySQL", "Your MySQL username"), value=str(defaults.get("username", "")))
        password = st.text_input(tr("Ваш пароль MySQL", "Your MySQL password"), type="password", autocomplete="new-password")''',
        '''        host = st.text_input(tr("Хост базы данных", "Database host"), placeholder="db.example.com", key="db_host_input")
        port = st.number_input(tr("Порт", "Port"), min_value=1, max_value=65535, step=1, key="db_port_input")
        database = st.text_input(tr("Имя базы данных", "Database name"), key="db_name_input")
        username = st.text_input(tr("Ваш логин MySQL", "Your MySQL username"), key="db_username_input")
        password = st.text_input(tr("Ваш пароль MySQL", "Your MySQL password"), type="password", autocomplete="new-password", key="db_password_input")''',
        "database form stable keys",
    )
    rep(
        '''    channel_choice = st.multiselect(
        tr("Источник продаж", "Sales source"),
        options=["Озон", "Озон2"],
        default=["Озон"],
        format_func=lambda value: tr(value, "Ozon" if value == "Озон" else "Ozon2"),
        help=tr(
            "По умолчанию учитывается только client_from = 'Озон'. Добавляй 'Озон2' только если Алексей подтвердит, что это тоже продажи Ozon.",
            "By default, only client_from = 'Озон' is included. Add 'Озон2' only if Alexey confirms it is also Ozon sales.",
        ),
    )
    refresh = st.button(tr("↻ Обновить данные", "↻ Refresh data"), type="primary", width="stretch")''',
        '''    source_col, source_reset_col = st.columns([3, 1])
    with source_col:
        channel_choice = st.multiselect(
            tr("Источник продаж", "Sales source"),
            options=["Озон", "Озон2"],
            format_func=lambda value: tr(value, "Ozon" if value == "Озон" else "Ozon2"),
            help=tr(
                "По умолчанию учитывается только client_from = 'Озон'. Добавляй 'Озон2' только если Алексей подтвердит, что это тоже продажи Ozon.",
                "By default, only client_from = 'Озон' is included. Add 'Озон2' only if Alexey confirms it is also Ozon sales.",
            ),
            key="sales_source_choice",
            on_change=persist_dashboard_settings,
        )
    with source_reset_col:
        st.button(
            tr("Сброс", "Reset"),
            key="reset_sales_source_button",
            help=tr("Вернуть источник продаж по умолчанию: только Ozon.", "Restore the default source: Ozon only."),
            on_click=reset_sales_source_settings,
            width="stretch",
        )
    refresh = st.button(tr("↻ Обновить данные", "↻ Refresh data"), type="primary", width="stretch")''',
        "sales source widget and reset button",
    )
    rep(
        '''if refresh:
    st.cache_data.clear()
    st.rerun()''',
        '''if refresh:
    # Refresh the data cache only; never reset user preferences here.
    st.cache_data.clear()
    st.rerun()''',
        "refresh data behavior",
    )
    rep(
        '''with sales_tab:
    st.subheader(tr("Настройки детального мониторинга", "Detailed monitoring settings"))
    with st.container(border=True):''',
        '''with sales_tab:
    monitor_title_col, monitor_reset_col = st.columns([4, 1])
    with monitor_title_col:
        st.subheader(tr("Настройки детального мониторинга", "Detailed monitoring settings"))
    with monitor_reset_col:
        st.button(
            tr("↺ Сбросить", "↺ Reset"),
            key="reset_detailed_monitoring_button",
            help=tr("Сбросить только настройки детального мониторинга.", "Reset only Detailed Monitoring settings."),
            on_click=reset_detailed_monitoring_settings,
            width="stretch",
        )
    with st.container(border=True):''',
        "Detailed Monitoring reset button",
    )

    replacements = [
        (
            '''            lookback_days = st.selectbox(
                tr("Период графика", "Chart period"),
                [60, 90, 180, 365],
                index=2,
                format_func=lambda x: tr(f"Последние {x} дней", f"Last {x} days"),
            )''',
            '''            lookback_days = st.selectbox(
                tr("Период графика", "Chart period"),
                [60, 90, 180, 365],
                format_func=lambda x: tr(f"Последние {x} дней", f"Last {x} days"),
                key="setting_chart_period_days",
                on_change=persist_dashboard_settings,
            )''',
            "chart period stable key",
        ),
        (
            '''            min_previous_sales = st.number_input(
                tr("Минимум продаж в предыдущие 30 дней", "Minimum sales in previous 30 days"),
                min_value=1,
                max_value=500,
                value=5,
                step=1,
            )''',
            '''            min_previous_sales = st.number_input(
                tr("Минимум продаж в предыдущие 30 дней", "Minimum sales in previous 30 days"),
                min_value=1,
                max_value=500,
                step=1,
                key="setting_min_previous_sales",
                on_change=persist_dashboard_settings,
            )''',
            "minimum previous sales stable key",
        ),
        (
            '''            minimum_stock_level = st.number_input(
                tr("Минимальный исторический остаток (шт.)", "Minimum historical stock (units)"),
                min_value=0,
                max_value=1000,
                value=5,
                step=1,
                help=tr(''',
            '''            minimum_stock_level = st.number_input(
                tr("Минимальный исторический остаток (шт.)", "Minimum historical stock (units)"),
                min_value=0,
                max_value=1000,
                step=1,
                key="setting_minimum_stock_level",
                on_change=persist_dashboard_settings,
                help=tr(''',
            "historical stock stable key",
        ),
        (
            '''            min_drop_pct = st.slider(
                tr("Минимальное падение для списка кандидатов", "Minimum decline for candidate list"),
                min_value=10,
                max_value=90,
                value=30,
                step=5,
            )''',
            '''            min_drop_pct = st.slider(
                tr("Минимальное падение для списка кандидатов", "Minimum decline for candidate list"),
                min_value=10,
                max_value=90,
                step=5,
                key="setting_min_drop_pct",
                on_change=persist_dashboard_settings,
            )''',
            "minimum decline stable key",
        ),
        (
            '''            only_in_stock = st.checkbox(
                tr("Только товары с остатком больше 0", "Only products with stock above 0"),
                value=True,
            )''',
            '''            only_in_stock = st.checkbox(
                tr("Только товары с остатком больше 0", "Only products with stock above 0"),
                key="setting_only_in_stock",
                on_change=persist_dashboard_settings,
            )''',
            "in-stock stable key",
        ),
        (
            '''            low_stock_days_to_exclude = st.number_input(
                tr("Дней с низким остатком для исключения", "Low-stock days required for exclusion"),
                min_value=1,
                max_value=30,
                value=16,
                step=1,
                help=tr(''',
            '''            low_stock_days_to_exclude = st.number_input(
                tr("Дней с низким остатком для исключения", "Low-stock days required for exclusion"),
                min_value=1,
                max_value=30,
                step=1,
                key="setting_low_stock_days_to_exclude",
                on_change=persist_dashboard_settings,
                help=tr(''',
            "low stock days stable key",
        ),
    ]
    for old, new, label in replacements:
        rep(old, new, label)

    rep(
        '''st.caption(tr(
        "Историческая проверка использует Product_History.quantity (внутренний остаток из базы, а не подтверждённый остаток на карточке Ozon). Между снимками используется последнее известное значение. Если истории по товару нет, он не исключается по этому правилу.",
        "The historical check uses Product_History.quantity (internal database stock, not confirmed stock on the Ozon listing). The last known value is carried between snapshots. Products without history are not excluded by this rule.",
    ))''',
        '''st.caption(tr(
        "Историческая проверка использует Product_History.quantity (внутренний остаток из базы, а не подтверждённый остаток на карточке Ozon). Между снимками используется последнее известное значение. Если истории по товару нет, он не исключается по этому правилу.",
        "The historical check uses Product_History.quantity (internal database stock, not confirmed stock on the Ozon listing). The last known value is carried between snapshots. Products without history are not excluded by this rule.",
    ))
    if st.session_state.get("dashboard_settings_save_error"):
        st.warning(tr(
            "Не удалось сохранить настройки пользователя. Проверь права на запись в папку AppData.",
            "Could not save your settings. Check write access to your AppData folder.",
        ))''',
        "settings write error message",
    )

    rep(
        '''            st.subheader(tr("Детальный график по товару", "Product detail chart"))

            product_options''',
        '''            detail_title_col, detail_reset_col = st.columns([4, 1])
            with detail_title_col:
                st.subheader(tr("Детальный график по товару", "Product detail chart"))
            with detail_reset_col:
                st.button(
                    tr("↺ Сбросить", "↺ Reset"),
                    key="reset_product_detail_button",
                    help=tr("Сбросить только выбранный товар и настройку средней цены на графике.", "Reset only the selected product and the average-price chart option."),
                    on_click=reset_product_detail_settings,
                    width="stretch",
                )

            product_options''',
        "product chart reset button",
    )
    rep(
        '''                typed_product = st.text_input(
                    tr("Выбрать товар", "Choose product"),
                    value=default_product,
                    placeholder=tr("Введите код, например TY5043", "Type a product ID, e.g. TY5043"),
                    help=tr("Введите внутренний код детали. Поиск не зависит от выпадающего списка.", "Enter the internal product ID. You can type it directly; no dropdown is required."),
                    key="detail_product_search",
                )''',
        '''                if not st.session_state.get("detail_product_search"):
                    st.session_state["detail_product_search"] = default_product
                    persist_dashboard_settings()
                typed_product = st.text_input(
                    tr("Выбрать товар", "Choose product"),
                    placeholder=tr("Введите код, например TY5043", "Type a product ID, e.g. TY5043"),
                    help=tr("Введите внутренний код детали. Поиск не зависит от выпадающего списка.", "Enter the internal product ID. You can type it directly; no dropdown is required."),
                    key="detail_product_search",
                    on_change=persist_dashboard_settings,
                )''',
        "product chart search persistence",
    )
    rep(
        '''                    show_price = st.checkbox(tr("Показывать среднюю цену продажи из Sale (если заполнена)", "Show average sale price from Sale (if available)"), value=False)''',
        '''                    show_price = st.checkbox(
                        tr("Показывать среднюю цену продажи из Sale (если заполнена)", "Show average sale price from Sale (if available)"),
                        key="show_average_sale_price",
                        on_change=persist_dashboard_settings,
                    )''',
        "average price checkbox persistence",
    )
    rep(
        '''with pricing_tab:
    st.subheader(tr("Рекомендация по цене для выбранного товара", "Price recommendation for selected product"))
    st.caption(tr(''',
        '''with pricing_tab:
    pricing_title_col, pricing_reset_col = st.columns([4, 1])
    with pricing_title_col:
        st.subheader(tr("Рекомендация по цене для выбранного товара", "Price recommendation for selected product"))
    with pricing_reset_col:
        st.button(
            tr("↺ Сбросить", "↺ Reset"),
            key="reset_pricing_settings_button",
            help=tr("Сбросить только товар, выбранный для ценовой рекомендации.", "Reset only the product selected for the pricing recommendation."),
            on_click=reset_pricing_settings,
            width="stretch",
        )
    st.caption(tr(''',
        "pricing recommendation reset button",
    )
    rep(
        '''        typed_pricing_product = st.text_input(
            tr("Выбрать товар для рекомендации", "Choose product for recommendation"),
            value=default_pricing_product,
            placeholder=tr("Введите код, например TY5043", "Type a product ID, e.g. TY5043"),
            help=tr("Введите внутренний код детали для ценовой подсказки.", "Enter the internal product ID for a pricing suggestion."),
            key="pricing_product_search",
        )''',
        '''        if not st.session_state.get("pricing_product_search"):
            st.session_state["pricing_product_search"] = default_pricing_product
            persist_dashboard_settings()
        typed_pricing_product = st.text_input(
            tr("Выбрать товар для рекомендации", "Choose product for recommendation"),
            placeholder=tr("Введите код, например TY5043", "Type a product ID, e.g. TY5043"),
            help=tr("Введите внутренний код детали для ценовой подсказки.", "Enter the internal product ID for a pricing suggestion."),
            key="pricing_product_search",
            on_change=persist_dashboard_settings,
        )''',
        "pricing product search persistence",
    )
    return app

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-zip",
        type=Path,
        help="Local verified v1.4.2 update ZIP; omit in GitHub Actions to fetch the pinned release.",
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

    with zipfile.ZipFile(__import__("io").BytesIO(source_data), "r") as src:
        if set(src.namelist()) != FILES:
            raise SystemExit(f"Unexpected source ZIP contents: {sorted(src.namelist())}")
        bad = src.testzip()
        if bad:
            raise SystemExit(f"Source ZIP CRC failure: {bad}")
        members = {info.filename: (info, src.read(info.filename)) for info in src.infolist()}

    app = members["app.py"][1].decode("utf-8")
    patched_app = patch_app(app)
    patched_app = patch_settings_persistence(patched_app)
    members["app.py"] = (members["app.py"][0], patched_app.encode("utf-8"))

    checks = [
        f'APP_VERSION = "{NEW_VERSION}"',
        'tr("Минимальный исторический остаток (шт.)", "Minimum historical stock (units)")',
        'tr("Дней с низким остатком для исключения", "Low-stock days required for exclusion")',
        "def load_candidate_stock_history(",
        "def count_low_stock_days(",
        "comparison[\"low_stock_days\"]",
    ]
    for value in checks:
        if value not in patched_app:
            raise SystemExit(f"Patched app validation failed: {value}")

    output_zip = Path("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(FILES):
            info, data = members[name]
            dst.writestr(info, data)

    with zipfile.ZipFile(output_zip, "r") as check:
        if set(check.namelist()) != FILES or check.testzip() is not None:
            raise SystemExit("Built ZIP failed inventory or CRC validation.")
        built_app = check.read("app.py").decode("utf-8")
        built_updater = check.read("Update_20BAR.ps1").decode("utf-8-sig")
        compile(built_app, "app.py", "exec")
        if f'APP_VERSION = "{NEW_VERSION}"' not in built_app:
            raise SystemExit("Built ZIP has the wrong application version.")
        if "# Keep pip output captured in memory; do not write to the updater log from this child process." not in built_updater:
            raise SystemExit("Built ZIP is missing the corrected updater log handling.")
        if "Out-File -LiteralPath $logPath -Append -Encoding UTF8" in built_updater:
            raise SystemExit("Built ZIP still writes pip output to the locked updater log.")

    sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    new_manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": sha256,
        "release_notes": "Persists dashboard preferences across language changes, data refreshes and app restarts; adds separate reset buttons for sales source, Detailed Monitoring, product chart and pricing recommendation settings.",
        "release_notes_ru": "Настройки сохраняются при смене языка, обновлении данных и перезапуске приложения. Добавлены отдельные кнопки сброса для источника продаж, детального мониторинга, графика товара и ценовых рекомендаций.",
        "release_notes_en": "Keeps settings when switching languages, refreshing data or restarting the app. Adds separate reset buttons for each settings group.",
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
