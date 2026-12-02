#!/usr/bin/env python3
"""Build 20BAR Ozon Monitor v1.5.0: main Home page + two separate sections.

Only navigation changes. Login/connection screen, sidebar, calculations, SQL,
settings files and the updater are NOT modified.
"""

import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
BASE_VERSION = "1.4.4"
NEW_VERSION = "1.5.0"
# SHA-256 of the published v1.4.4 ZIP (from latest.json). The build stops if
# the ZIP currently published on main is anything else.
EXPECTED_BASE_SHA256 = "692ce05c8f0cc20dc1da160023e6105abf4a8def24addda804499e7b6531c913"
FILES = {"app.py", "update_utils.py", "requirements.txt", "Run_20BAR.bat", "Update_20BAR.ps1"}


def get_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "20BAR-Release-Builder/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def replace_once(source: str, old: str, new: str, description: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected one {description}; found {count}.")
    return source.replace(old, new, 1)


def cut(source: str, start: str, end: str, description: str):
    """Return (before, chunk, after) where chunk = source[start:end)."""
    if source.count(start) != 1:
        raise SystemExit(f"Expected one start marker for {description}; found {source.count(start)}.")
    a = source.index(start)
    if source.count(end) != 1:
        raise SystemExit(f"Expected one end marker for {description}; found {source.count(end)}.")
    b = source.index(end)
    if b <= a:
        raise SystemExit(f"Markers for {description} are in the wrong order.")
    return source[:a], source[a:b], source[b:]


NAV_STATE_BLOCK = '''
# ----------------------------- Main navigation state (v1.5.0) -----------------------------
NAV_PAGES = ("home", "our_monitor", "competitor_monitor")
if st.session_state.get("nav_page") not in NAV_PAGES:
    st.session_state["nav_page"] = "home"  # the app always opens on the Home page

# Streamlit forgets the value of a keyed widget in any run where that widget is
# not drawn. Only one section is drawn at a time now, so re-assign every saved
# setting at the top of each run to keep it alive. Values are not changed.
for _setting_key in DASHBOARD_SETTING_DEFAULTS:
    if _setting_key in st.session_state:
        st.session_state[_setting_key] = st.session_state[_setting_key]
'''

NAV_RENDER_BLOCK = '''# ----------------------------- Main navigation (v1.5.0) -----------------------------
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
    st.stop()

# The chart period lives in a widget that is only drawn inside Our Monitor, but
# its saved value is available in session state on every page, so the data
# range can be fetched before any section is drawn.
try:
    lookback_days = int(st.session_state.get("setting_chart_period_days", 180))
except (TypeError, ValueError):
    lookback_days = 180
if lookback_days not in (60, 90, 180, 365):
    lookback_days = 180

'''

HOME_ENTRY_BLOCK = '''    st.divider()
    st.subheader(tr("Разделы 20BAR", "Explore 20BAR"))
    entry_left, entry_right = st.columns(2)
    with entry_left:
        with st.container(border=True):
            st.markdown(tr("**📉 Наш мониторинг**", "**📉 Our Monitor**"))
            st.write(tr(
                "Детальный мониторинг падения продаж и остатков, недельные продажи Ozon и осторожные ценовые рекомендации. Цены не меняются автоматически.",
                "Detailed monitoring of falling sales and stock, weekly Ozon sales, and cautious price recommendations. Prices are never changed automatically.",
            ))
            st.button(
                tr("Открыть «Наш мониторинг» →", "Open Our Monitor →"),
                key="home_open_our_monitor",
                on_click=go_to_page,
                args=("our_monitor",),
                type="primary",
                width="stretch",
            )
    with entry_right:
        with st.container(border=True):
            st.markdown(tr("**🔎 Мониторинг конкурентов**", "**🔎 Competitor Monitor**"))
            st.write(tr(
                "Отдельный раздел для наблюдения за товарами конкурентов. Сейчас в разработке: данные пока не собираются.",
                "A separate section for watching competitor products. Currently under development: no data is collected yet.",
            ))
            st.button(
                tr("Открыть «Мониторинг конкурентов» →", "Open Competitor Monitor →"),
                key="home_open_competitor_monitor",
                on_click=go_to_page,
                args=("competitor_monitor",),
                width="stretch",
            )

'''

OUR_MONITOR_TABS = '''# Our Monitor keeps its three original tabs. All three are drawn together on
# this page, exactly as before, so their shared variables keep working.
sales_tab, weekly_tab, pricing_tab = st.tabs([
    tr("📉 Детальный мониторинг", "📉 Detailed monitoring"),
    tr("📊 Недельные продажи Ozon", "📊 Weekly Ozon sales"),
    tr("💡 Рекомендации по цене", "💡 Price recommendations"),
])

'''


def patch_navigation(app: str) -> str:
    app = replace_once(app, f'APP_VERSION = "{BASE_VERSION}"', f'APP_VERSION = "{NEW_VERSION}"', "app version declaration")

    # 1) Navigation state + keep-alive, right after the settings are first loaded.
    app = replace_once(
        app,
        '    st.session_state["_dashboard_settings_initialized"] = True\n',
        '    st.session_state["_dashboard_settings_initialized"] = True\n' + NAV_STATE_BLOCK,
        "settings initialization end",
    )

    # 2) Cut the file into the pieces whose ORDER changes. No piece is rewritten
    #    except where stated below.
    head, tabs_and_settings, rest = cut(
        app,
        "# Home is deliberately the first tab, so it opens when the dashboard starts.",
        "# ----------------------------- Fetch data -----------------------------",
        "tabs + Detailed Monitoring settings",
    )
    rest_marker = "# ----------------------------- Fetch data -----------------------------"
    _, fetch_and_before_home, after_home = cut(
        rest, rest_marker, "with weekly_tab:\n", "fetch + home block"
    )
    # fetch block ends where 'with home_tab:' begins.
    full = fetch_and_before_home
    if full.count("with home_tab:\n") != 1:
        raise SystemExit("Expected exactly one 'with home_tab:' block.")
    idx = full.index("with home_tab:\n")
    fetch_block, home_block = full[:idx], full[idx:]

    # 3) Home block: becomes a page instead of a tab; replace the old 'Explore
    #    the dashboard' text with two real entry points.
    home_block = replace_once(home_block, "with home_tab:\n", 'if nav_page == "home":\n', "home tab header")
    explore_start = '    st.divider()\n    st.subheader(tr("Разделы панели", "Explore the dashboard"))\n'
    if home_block.count(explore_start) != 1:
        raise SystemExit("Expected one 'Explore the dashboard' section in the home block.")
    home_block = home_block[: home_block.index(explore_start)] + HOME_ENTRY_BLOCK

    # 4) Our Monitor: 3 tabs instead of 4, otherwise the old settings block.
    old_tabs_start = "home_tab, sales_tab, weekly_tab, pricing_tab = st.tabs(["
    if tabs_and_settings.count(old_tabs_start) != 1:
        raise SystemExit("Expected one original tab declaration.")
    t0 = tabs_and_settings.index(old_tabs_start)
    t1 = tabs_and_settings.index("])\n", t0) + len("])\n")
    settings_part = tabs_and_settings[t1:].lstrip("\n")
    our_monitor_part = OUR_MONITOR_TABS + settings_part

    # 5) Reassemble. Order: navigation -> fetch -> Home -> stop -> Our Monitor.
    stop_after_home = 'if nav_page == "home":\n    st.stop()\n\n'
    app = head + NAV_RENDER_BLOCK + fetch_block + home_block + stop_after_home + our_monitor_part + after_home
    compile(app, "app.py", "exec")
    return app


def main() -> None:
    manifest = json.loads(get_bytes(f"https://raw.githubusercontent.com/{REPO}/main/latest.json").decode("utf-8"))
    if manifest.get("version") != BASE_VERSION:
        raise SystemExit(f"Expected published version {BASE_VERSION}; found {manifest.get('version')!r}.")
    source_data = get_bytes(f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip")
    source_hash = hashlib.sha256(source_data).hexdigest()
    if source_hash != EXPECTED_BASE_SHA256:
        raise SystemExit(f"Published ZIP SHA-256 mismatch: expected {EXPECTED_BASE_SHA256}, got {source_hash}.")

    with zipfile.ZipFile(io.BytesIO(source_data), "r") as src:
        if set(src.namelist()) != FILES:
            raise SystemExit(f"Unexpected source ZIP contents: {sorted(src.namelist())}")
        if src.testzip():
            raise SystemExit("Source ZIP CRC failure.")
        members = {i.filename: (i, src.read(i.filename)) for i in src.infolist()}

    patched = patch_navigation(members["app.py"][1].decode("utf-8"))
    members["app.py"] = (members["app.py"][0], patched.encode("utf-8"))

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
        compile(check.read("app.py").decode("utf-8"), "app.py", "exec")

    sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    Path("latest.json").write_text(json.dumps({
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": sha256,
        "release_notes": "Adds a main Home page with two separate sections: Our Monitor (the existing monitoring) and Competitor Monitor (placeholder, under development). Login, sidebar, settings and calculations are unchanged.",
        "release_notes_ru": "Добавлена главная страница с двумя отдельными разделами: «Наш мониторинг» (существующий мониторинг) и «Мониторинг конкурентов» (заготовка, в разработке). Вход, боковая панель, настройки и расчёты не изменены.",
        "release_notes_en": "Adds a main Home page with two separate sections: Our Monitor (existing monitoring) and Competitor Monitor (placeholder, in development). Login, sidebar, settings and calculations are unchanged.",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built {NEW_VERSION}; SHA-256={sha256}; ZIP size={output_zip.stat().st_size} bytes")


if __name__ == "__main__":
    main()
