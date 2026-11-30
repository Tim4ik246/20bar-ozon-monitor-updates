#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.4.3 stock-aware candidate update."""

import argparse
import hashlib
import json
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
BASE_VERSION = "1.4.2"
BASE_COMMIT = "c26190e8a6f5957e307009b6838ae010579e16b0"
NEW_VERSION = "1.4.3"
FILES = {
    "app.py",
    "update_utils.py",
    "requirements.txt",
    "Run_20BAR.bat",
    "Update_20BAR.ps1",
}
EXPECTED_BASE_SHA256 = "b83edb2d0003ab7b476a561d5824b25293294c592da399f05cdd748eaa6dd56a"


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
        "release_notes": "Adds adjustable historical-stock filtering to Detailed Monitoring. Products with stock below the selected minimum for the configured number of days in the latest 30 complete days are excluded from price-drop candidates.",
        "release_notes_ru": "В «Детальный мониторинг» добавлена настройка исторических остатков: можно задать минимальный остаток и число дней с остатком ниже порога, после которых товар исключается из кандидатов на падение продаж.",
        "release_notes_en": "Adds adjustable historical-stock filtering to Detailed Monitoring: set the minimum stock and the number of low-stock days required to exclude a product from price-drop candidates.",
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
