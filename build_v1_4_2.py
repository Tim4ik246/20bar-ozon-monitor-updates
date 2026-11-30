#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.4.2 test update."""

import hashlib
import json
import urllib.request
import zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
BASE_VERSION = "1.4.1"
BASE_COMMIT = "19e8dea252c8895a3964427baf195bbef7c34428"
NEW_VERSION = "1.4.2"
FILES = {
    "app.py",
    "update_utils.py",
    "requirements.txt",
    "Run_20BAR.bat",
    "Update_20BAR.ps1",
}


def get_bytes(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "20BAR-Release-Builder/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def replace_once(source, old, new, description):
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected one {description}; found {count}.")
    return source.replace(old, new, 1)


# Start only from the published, checksum-verified 1.4.1 release.
manifest_url = f"https://raw.githubusercontent.com/{REPO}/{BASE_COMMIT}/latest.json"
source_manifest = json.loads(get_bytes(manifest_url).decode("utf-8"))
if source_manifest.get("version") != BASE_VERSION:
    raise SystemExit(
        f"Expected source version {BASE_VERSION}; found {source_manifest.get('version')!r}."
    )

source_zip_url = f"https://raw.githubusercontent.com/{REPO}/{BASE_COMMIT}/20BAR_Ozon_Monitor_Update.zip"
source_data = get_bytes(source_zip_url)
source_hash = hashlib.sha256(source_data).hexdigest()
if source_hash.lower() != str(source_manifest.get("sha256", "")).lower():
    raise SystemExit("Published source ZIP SHA-256 does not match latest.json.")

source_zip = Path("source_update.zip")
source_zip.write_bytes(source_data)

with zipfile.ZipFile(source_zip, "r") as src:
    if set(src.namelist()) != FILES:
        raise SystemExit(f"Unexpected source ZIP contents: {sorted(src.namelist())}")
    bad = src.testzip()
    if bad:
        raise SystemExit(f"Source ZIP CRC failure: {bad}")
    members = {info.filename: (info, src.read(info.filename)) for info in src.infolist()}

app = members["app.py"][1].decode("utf-8")
app = replace_once(
    app,
    f'APP_VERSION = "{BASE_VERSION}"',
    f'APP_VERSION = "{NEW_VERSION}"',
    "app version declaration",
)

sidebar_controls = "\n".join([
    '    lookback_days = st.selectbox(tr("Период графика", "Chart period"), [60, 90, 180, 365], index=2, format_func=lambda x: tr(f"Последние {x} дней", f"Last {x} days"))',
    '    min_previous_sales = st.number_input(tr("Минимум продаж в предыдущие 30 дней", "Minimum sales in previous 30 days"), min_value=1, max_value=500, value=5, step=1)',
    '    min_drop_pct = st.slider(tr("Минимальное падение для списка кандидатов", "Minimum decline for candidate list"), min_value=10, max_value=90, value=30, step=5)',
    '    only_in_stock = st.checkbox(tr("Только товары с остатком больше 0", "Only products with stock above 0"), value=True)',
]) + "\n"
app = replace_once(app, sidebar_controls, "", "four sidebar monitoring controls")

tabs_block = "\n".join([
    "# Home is deliberately the first tab, so it opens when the dashboard starts.",
    "home_tab, sales_tab, weekly_tab, pricing_tab = st.tabs([",
    '    tr("🏠 Главная", "🏠 Welcome"),',
    '    tr("📉 Детальный мониторинг", "📉 Detailed monitoring"),',
    '    tr("📊 Недельные продажи Ozon", "📊 Weekly Ozon sales"),',
    '    tr("💡 Рекомендации по цене", "💡 Price recommendations"),',
    "])",
]) + "\n\n"
app = replace_once(app, tabs_block, "", "original tab declaration")

settings_block = "\n".join([
    "# Home is deliberately the first tab, so it opens when the dashboard starts.",
    "# Declare tabs before fetching data because the Detailed Monitoring controls",
    "# determine the date range requested from the database.",
    "home_tab, sales_tab, weekly_tab, pricing_tab = st.tabs([",
    '    tr("🏠 Главная", "🏠 Welcome"),',
    '    tr("📉 Детальный мониторинг", "📉 Detailed monitoring"),',
    '    tr("📊 Недельные продажи Ozon", "📊 Weekly Ozon sales"),',
    '    tr("💡 Рекомендации по цене", "💡 Price recommendations"),',
    "])",
    "",
    "with sales_tab:",
    '    st.subheader(tr("Настройки детального мониторинга", "Detailed monitoring settings"))',
    "    with st.container(border=True):",
    "        monitor_left, monitor_right = st.columns(2)",
    "        with monitor_left:",
    "            lookback_days = st.selectbox(",
    '                tr("Период графика", "Chart period"),',
    "                [60, 90, 180, 365],",
    "                index=2,",
    '                format_func=lambda x: tr(f"Последние {x} дней", f"Last {x} days"),',
    "            )",
    "            min_previous_sales = st.number_input(",
    '                tr("Минимум продаж в предыдущие 30 дней", "Minimum sales in previous 30 days"),',
    "                min_value=1,",
    "                max_value=500,",
    "                value=5,",
    "                step=1,",
    "            )",
    "        with monitor_right:",
    "            min_drop_pct = st.slider(",
    '                tr("Минимальное падение для списка кандидатов", "Minimum decline for candidate list"),',
    "                min_value=10,",
    "                max_value=90,",
    "                value=30,",
    "                step=5,",
    "            )",
    "            only_in_stock = st.checkbox(",
    '                tr("Только товары с остатком больше 0", "Only products with stock above 0"),',
    "                value=True,",
    "            )",
    "    st.caption(tr(",
    '        "Эти настройки применяются только к разделу детального мониторинга.",',
    '        "These settings apply only to the Detailed Monitoring section.",',
    "    ))",
    "",
]) + "\n"

fetch_marker = "# ----------------------------- Fetch data -----------------------------\n"
app = replace_once(app, fetch_marker, settings_block + fetch_marker, "fetch-data insertion point")

old_caption = 'st.caption(tr("Сравнение двух последовательных полных 30-дневных периодов. Список обновляется при изменении фильтров слева.", "Compares two consecutive complete 30-day periods. The list updates when the sidebar filters change."))'
new_caption = 'st.caption(tr("Сравнение двух последовательных полных 30-дневных периодов. Список обновляется при изменении настроек выше.", "Compares two consecutive complete 30-day periods. The list updates when the settings above change."))'
app = replace_once(app, old_caption, new_caption, "candidate list caption")

checks = [
    f'APP_VERSION = "{NEW_VERSION}"',
    'tr("Период графика", "Chart period")',
    'tr("Минимум продаж в предыдущие 30 дней", "Minimum sales in previous 30 days")',
    'tr("Минимальное падение для списка кандидатов", "Minimum decline for candidate list")',
    'tr("Только товары с остатком больше 0", "Only products with stock above 0")',
]
for value in checks:
    if app.count(value) != 1:
        raise SystemExit(f"App validation failed: {value}")
if app.index('with sales_tab:\n    st.subheader(tr("Настройки детального мониторинга"') > app.index(fetch_marker):
    raise SystemExit("Detailed Monitoring settings were not moved before data fetch.")
compile(app, "app.py", "exec")
members["app.py"] = (members["app.py"][0], app.encode("utf-8"))

# Preserve the known-good updater from the checksum-verified 1.4.1 source ZIP.
updater_bytes = members["Update_20BAR.ps1"][1]
updater = updater_bytes.decode("utf-8-sig")
updater = replace_once(
    updater,
    '    if ($null -ne $pipOutput) { $pipOutput | Out-File -LiteralPath $logPath -Append -Encoding UTF8 }',
    '    # Keep pip output captured in memory; do not write to the updater log from this child process.',
    "pip output logging (avoid updater log file lock)",
)
for check in [
    "$stagedArchive = $null",
    "$originalArchivePath = $ArchivePath",
    "Copy-Item -LiteralPath $originalArchivePath -Destination $stagedArchive -Force",
    "Get-FileHash -LiteralPath $stagedArchive -Algorithm SHA256",
    "Updater readiness marker written after staging verification",
    "20BAR-Update-Staging",
    "# Keep pip output captured in memory; do not write to the updater log from this child process.",
]:
    if check not in updater:
        raise SystemExit(f"Updater is missing required logic: {check}")

# IMPORTANT: write the corrected updater back into the package members.
# Without this assignment, the ZIP would still contain the original, broken updater.
members["Update_20BAR.ps1"] = (
    members["Update_20BAR.ps1"][0],
    updater.encode("utf-8"),
)

if "Start-Process -FilePath 'notepad.exe'" in updater:
    raise SystemExit("Updater must not open Notepad automatically.")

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
    if f'APP_VERSION = "{NEW_VERSION}"' not in built_app:
        raise SystemExit("Built ZIP has the wrong application version.")
    if "Detailed monitoring settings" not in built_app:
        raise SystemExit("Built ZIP is missing the new settings panel.")
    if "Updater readiness marker written after staging verification" not in built_updater:
        raise SystemExit("Built ZIP is missing the v1.4.1 updater.")
    if "# Keep pip output captured in memory; do not write to the updater log from this child process." not in built_updater:
        raise SystemExit("Built ZIP is missing the updater log-lock fix.")
    if "Out-File -LiteralPath $logPath -Append -Encoding UTF8" in built_updater:
        raise SystemExit("Built ZIP still writes pip output to the locked updater log.")

sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()
new_manifest = {
    "version": NEW_VERSION,
    "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
    "sha256": sha256,
    "release_notes": "Moves the Detailed Monitoring filters from the main sidebar into the Detailed Monitoring tab. Keeps verified TEMP staging for safe automatic updates.",
    "release_notes_ru": "Настройки периода графика, минимальных продаж, порога падения и наличия перенесены из боковой панели в раздел «Детальный мониторинг». Сохранено безопасное обновление через проверенную временную копию ZIP.",
    "release_notes_en": "Moves chart period, minimum sales, decline threshold and in-stock filters from the sidebar into the Detailed Monitoring tab. Keeps verified TEMP staging for safe automatic updates.",
}
Path("latest.json").write_text(
    json.dumps(new_manifest, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
source_zip.unlink(missing_ok=True)
print(f"Built {NEW_VERSION}; SHA-256={sha256}; ZIP size={output_zip.stat().st_size} bytes")
