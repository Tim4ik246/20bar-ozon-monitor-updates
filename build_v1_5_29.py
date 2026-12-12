#!/usr/bin/env python3
"""Build v1.5.29: fix sidebar active-label contrast and show MPStats card price prominently."""
from __future__ import annotations
import hashlib, io, json, urllib.request, zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
SOURCE_URL = f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip"
FILES = {"app.py", "update_utils.py", "requirements.txt", "Run_20BAR.bat", "Update_20BAR.ps1"}

def get_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "20BAR-Release-Builder/1.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=90) as response:
        return response.read()

def main() -> None:
    outer_bytes = get_bytes(SOURCE_URL)
    with zipfile.ZipFile(io.BytesIO(outer_bytes)) as outer:
        inner_bytes = outer.read("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(io.BytesIO(inner_bytes)) as src:
        if set(src.namelist()) != FILES or src.testzip():
            raise SystemExit("Unexpected or corrupt source package")
        members = {name: src.read(name) for name in FILES}

    app = members["app.py"].decode("utf-8")
    if 'APP_VERSION = "1.5.28"' not in app:
        raise SystemExit("Expected v1.5.28 source app")
    app = app.replace('APP_VERSION = "1.5.28"', 'APP_VERSION = "1.5.29"', 1)

    old_price = '''    cur_p = _clean_price_number(card.get("current_price"))
    card_p = _clean_price_number(card.get("ozon_card_price"))
    old_p = _clean_price_number(card.get("old_price"))'''
    new_price = '''    cur_p = _clean_price_number(card.get("current_price"))
    card_p = _clean_price_number(card.get("ozon_card_price"))
    # MPStats is the trusted fallback when live Ozon buyer-price retrieval is unavailable.
    # Keep the source explicit: this is the WBLink-matched o_sellers_product.ozon_card_price.
    display_price = cur_p if cur_p and cur_p > 0 else card_p
    old_p = _clean_price_number(card.get("old_price"))'''
    if app.count(old_price) != 1:
        raise SystemExit("Could not locate the Ozon card price rendering block")
    app = app.replace(old_price, new_price, 1)

    old_status = '''    if cur_p:
        cur_txt = f"{cur_p:,.0f} ₽".replace(",", " ")
    elif card.get("live_status") == "blocked":'''
    new_status = '''    if cur_p and cur_p > 0:
        cur_txt = f"{cur_p:,.0f} ₽".replace(",", " ")
    elif card_p and card_p > 0:
        cur_txt = f"{card_p:,.0f} ₽ · MPStats".replace(",", " ")
    elif card.get("live_status") == "blocked":'''
    if app.count(old_status) != 1:
        raise SystemExit("Could not locate the primary price status block")
    app = app.replace(old_status, new_status, 1)

    # The sidebar's broad Markdown text rule overrides the button's own color.
    # Set foreground on every nested label/icon element in the selected button.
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
    if app.count(css_anchor) != 1:
        raise SystemExit("Could not locate the selected sidebar button CSS")
    app = app.replace(css_anchor, css_fix, 1)

    # Version marker and explicit regression assertions.
    assert 'APP_VERSION = "1.5.29"' in app
    assert 'cur_txt = f"{card_p:,.0f} ₽ · MPStats"' in app
    assert 'button[kind="primary"] *' in app
    compile(app, "app.py", "exec")
    members["app.py"] = app.encode("utf-8")

    output = Path("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(FILES):
            dst.writestr(name, members[name])
    with zipfile.ZipFile(output) as check:
        assert check.testzip() is None and set(check.namelist()) == FILES
        compile(check.read("app.py").decode("utf-8"), "app.py", "exec")

    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "version": "1.5.29",
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": digest,
        "release_notes": "v1.5.29: Fixes selected sidebar navigation label/icon contrast. When live Ozon buyer price is unavailable, prominently shows the exact WBLink-matched MPStats o_sellers_product.ozon_card_price and labels it MPStats.",
        "release_notes_ru": "v1.5.29: Исправлен контраст текста и значка активного пункта бокового меню. Если живая цена Ozon недоступна, основным значением показывается цена MPStats из o_sellers_product.ozon_card_price, найденная по точному совпадению WBLink.ozon_sku = o_sellers_product.id; источник явно обозначен как MPStats.",
        "release_notes_en": "v1.5.29: Fixes selected sidebar navigation label/icon contrast. When live Ozon buyer price is unavailable, prominently shows the exact WBLink-matched MPStats o_sellers_product.ozon_card_price and labels it MPStats."
    }
    Path("latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built v1.5.29; SHA-256={digest}")

if __name__ == "__main__":
    main()
