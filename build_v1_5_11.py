#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.5.18 JSON API diagnostic update from the pinned v1.5.10 package.

This release adds safe diagnostics for the Ozon JSON API redirect destination and HTML product-page fallback:
- redirects remain restricted to ozon.ru / www.ozon.ru;
- HTTP redirects for those hosts are upgraded to HTTPS;
- non-Ozon hosts, credentials, unexpected ports, and non-HTTP(S) schemes are rejected;
- urllib's normal redirect limit remains in force;
- no CAPTCHA, login, rate-limit, or anti-bot protection is bypassed.
"""
from __future__ import annotations

import hashlib
import io
import json
import urllib.request
import urllib.parse
import urllib.error
import zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
SOURCE_VERSION = "1.5.10"
NEW_VERSION = "1.5.18"
SOURCE_SHA256 = "df2df0fd8cc0c4c1e85e4e7d811a7ece07d6fb8daaf4ed54aea2eeba22137df9"
FILES = {
    "app.py", "update_utils.py", "requirements.txt",
    "Run_20BAR.bat", "Update_20BAR.ps1",
}

REDIRECT_HELPER = r'''
def _ozon_diag_url(url):
    """Return a log-safe URL without query strings, fragments, or credentials."""
    try:
        parsed = urllib.parse.urlsplit(str(url))
        host = parsed.hostname or "<no-host>"
        port = f":{parsed.port}" if parsed.port is not None else ""
        return f"{parsed.scheme.lower()}://{host.lower()}{port}{parsed.path or '/'}"
    except (TypeError, ValueError):
        return "<unparseable-url>"


def _ozon_safe_response_headers(headers):
    """Return only explicitly allowlisted, non-secret response headers for diagnostics."""
    if not headers:
        return "<none>"
    allowed = (
        "Server", "Content-Type", "Cache-Control", "Date", "Via",
        "X-Cache", "CF-Ray", "X-Request-Id", "Retry-After",
    )
    parts = []
    for name in allowed:
        value = headers.get(name)
        if value is not None:
            clean = " ".join(str(value).split())[:240]
            parts.append(f"{name}={clean}")
    return "; ".join(parts) if parts else "<no-allowlisted-headers>"



def _ozon_api_payload_summary(payload):
    """Log only public JSON response shape, never payload contents."""
    if not isinstance(payload, dict):
        print(f"[Ozon API] payload type={type(payload).__name__}")
        return
    states = payload.get("widgetStates")
    count = len(states) if isinstance(states, dict) else 0
    keys = ",".join(sorted(str(key)[:48] for key in payload.keys())[:12])
    print(f"[Ozon API] payload keys={keys or '<none>'} widget_states={count} seo_present={isinstance(payload.get('seo'), dict)}")


def _open_ozon_api_response(request, timeout=8):
    """Open public JSON endpoint normally and log safe response metadata."""
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        content_type = exc.headers.get("Content-Type", "<missing>") if exc.headers else "<missing>"
        location = exc.headers.get("Location", "") if exc.headers else ""
        safe_location = (
            _ozon_diag_url(urllib.parse.urljoin(exc.url or request.full_url, location))
            if location else "<none>"
        )
        print(
            f"[Ozon API] error status={exc.code} url={_ozon_diag_url(exc.url)} "
            f"location={safe_location} content_type={content_type.split(';', 1)[0]}"
        )
        if exc.headers:
            print(f"[Ozon API] error headers status={exc.code} safe={_ozon_safe_response_headers(exc.headers)}")
        raise
    content_type = response.headers.get("Content-Type", "<missing>")
    print(f"[Ozon API] response status={getattr(response, 'status', response.getcode())} url={_ozon_diag_url(response.geturl())} content_type={content_type.split(';', 1)[0]}")
    return response


class _OzonHttpsRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow only same-site Ozon redirects and log each hop without secrets."""

    _ALLOWED_HOSTS = {"ozon.ru", "www.ozon.ru"}

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            target_url = urllib.parse.urljoin(req.full_url, newurl)
        except (TypeError, ValueError):
            target_url = "<invalid-location>"
        # Do not log query strings: Ozon URLs may contain tracking/session data.
        print(
            f"[Ozon HTTP] redirect status={code} "
            f"from={_ozon_diag_url(req.full_url)} "
            f"location={_ozon_diag_url(target_url)}"
        )
        print(
            f"[Ozon HTTP] redirect headers status={code} "
            f"safe={_ozon_safe_response_headers(headers)}"
        )
        try:
            old = urllib.parse.urlsplit(req.full_url)
            target = urllib.parse.urlsplit(target_url)
            old_host = (old.hostname or "").lower()
            target_host = (target.hostname or "").lower()
            if (
                old.scheme.lower() != "https"
                or old_host not in self._ALLOWED_HOSTS
                or target.scheme.lower() not in ("https", "http")
                or target_host not in self._ALLOWED_HOSTS
                or target.username is not None
                or target.password is not None
                or target.port not in (None, 80, 443)
            ):
                raise ValueError("redirect is outside the permitted Ozon HTTPS scope")
            # Upgrade same-site HTTP Location values; never make plaintext requests.
            safe_url = urllib.parse.urlunsplit((
                "https", target.netloc, target.path or "/", target.query, target.fragment
            ))
            # Stop a same-endpoint HTTPS redirect even when Ozon changes
            # tracking/query parameters on each hop. Query/fragment are
            # deliberately excluded from loop identity and never logged.
            # Compare the original Location scheme so an HTTP->HTTPS upgrade
            # is still handled by the existing safe redirect policy.
            def _redirect_identity(value):
                parsed_url = urllib.parse.urlsplit(value)
                port = parsed_url.port
                if port is None:
                    port = 443 if parsed_url.scheme.lower() == "https" else 80
                return (
                    parsed_url.scheme.lower(),
                    (parsed_url.hostname or "").lower(),
                    port,
                    parsed_url.path or "/",
                )
            if (
                target.scheme.lower() == old.scheme.lower() == "https"
                and _redirect_identity(req.full_url) == _redirect_identity(target_url)
            ):
                print(
                    f"[Ozon HTTP] SELF_REDIRECT status={code} "
                    f"url={_ozon_diag_url(req.full_url)} action=stopped"
                )
                raise urllib.error.HTTPError(
                    req.full_url,
                    code,
                    "Ozon returned a self-redirect to the same URL; stopped to prevent a redirect loop",
                    headers,
                    fp,
                )
        except (TypeError, ValueError) as exc:
            print(f"[Ozon HTTP] redirect rejected status={code}: {exc}")
            raise urllib.error.HTTPError(
                req.full_url, code, f"Rejected unsafe Ozon redirect: {exc}", headers, fp
            ) from exc
        return super().redirect_request(req, fp, code, msg, headers, safe_url)


def _open_ozon_product_page(request, timeout=12):
    """Open a public Ozon product page and log the final response safely."""
    parsed = urllib.parse.urlsplit(request.full_url)
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").lower() not in _OzonHttpsRedirectHandler._ALLOWED_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Product-page request must target an HTTPS Ozon URL")
    opener = urllib.request.build_opener(_OzonHttpsRedirectHandler())
    try:
        response = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        print(
            f"[Ozon HTTP] final error status={exc.code} "
            f"url={_ozon_diag_url(exc.url)} "
            f"location={_ozon_diag_url(exc.headers.get('Location', '')) if exc.headers else '<none>'}"
        )
        print(
            f"[Ozon HTTP] final error headers status={exc.code} "
            f"safe={_ozon_safe_response_headers(exc.headers)}"
        )
        raise
    content_type = response.headers.get("Content-Type", "<missing>")
    print(
        f"[Ozon HTTP] final response status={getattr(response, 'status', response.getcode())} "
        f"url={_ozon_diag_url(response.geturl())} content_type={content_type.split(';', 1)[0]}"
    )
    return response
'''


MANUAL_TRACKER_HELPER = r'''
def _ct_ensure_source_columns(connection):
    """Migrate older local price history without deleting existing observations."""
    columns = {row[1] for row in connection.execute("PRAGMA table_info(price_snapshots)")}
    if "source" not in columns:
        connection.execute("ALTER TABLE price_snapshots ADD COLUMN source TEXT NOT NULL DEFAULT 'automatic'")
    if "source_note" not in columns:
        connection.execute("ALTER TABLE price_snapshots ADD COLUMN source_note TEXT NOT NULL DEFAULT ''")


def _ct_save_manual_observation(sku_or_url, title, current_price, card_price, original_price, source_note=""):
    """Save a user-entered price as manual; it is never represented as a live fetch."""
    sku = _ct_normalize_sku(sku_or_url)
    if not sku:
        return False
    current = _clean_price_number(current_price) if current_price not in (None, "") else None
    card = _clean_price_number(card_price) if card_price not in (None, "") else None
    original = _clean_price_number(original_price) if original_price not in (None, "") else None
    if not any(value is not None and value > 0 for value in (current, card)):
        return False
    now = datetime.now().isoformat(timespec="seconds")
    url = build_ozon_product_url(sku)
    clean_title = str(title or "").strip()[:500] or f"Ozon SKU {sku}"
    clean_note = str(source_note or "").strip()[:500]
    connection = _ct_connect()
    try:
        _ct_ensure_source_columns(connection)
        connection.execute("""
            INSERT INTO tracked_products (sku, url, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(sku) DO UPDATE SET
                url=excluded.url, title=excluded.title, updated_at=excluded.updated_at
        """, (sku, url, clean_title, now, now))
        connection.execute("""
            INSERT INTO price_snapshots
                (sku, collected_at, current_price, card_price, original_price,
                 availability, source, source_note)
            VALUES (?, ?, ?, ?, ?, ?, 'manual', ?)
        """, (sku, now, current, card, original, "manually observed", clean_note))
        connection.commit()
        return True
    finally:
        connection.close()
'''

def get_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "20BAR-Release-Builder/1.0"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()

def main() -> None:
    # Pin the original v1.5.10 release artifact by immutable commit.
    # The main-branch ZIP is overwritten on every release.
    source_url = (
        f"https://raw.githubusercontent.com/{REPO}/"
        "680997ed25a8d8ca40d94606ddeceb15ebc57f58/"
        "20BAR_Ozon_Monitor_Update.zip"
    )
    source_data = get_bytes(source_url)
    digest = hashlib.sha256(source_data).hexdigest()
    if digest.lower() != SOURCE_SHA256.lower():
        raise SystemExit(
            f"v1.5.10 source ZIP SHA-256 mismatch: expected {SOURCE_SHA256}, got {digest}"
        )

    with zipfile.ZipFile(io.BytesIO(source_data), "r") as src:
        if set(src.namelist()) != FILES:
            raise SystemExit(f"Unexpected v1.5.10 ZIP contents: {sorted(src.namelist())}")
        bad = src.testzip()
        if bad:
            raise SystemExit(f"Source ZIP CRC failure: {bad}")
        members = {name: src.read(name) for name in FILES}

    app = members["app.py"].decode("utf-8")

    # The update manifest version is not the version displayed by the app.
    # Patch the application constant explicitly and fail closed if the source
    # version is unexpected or appears more than once.
    version_anchor = 'APP_VERSION = "1.5.10"'
    if app.count(version_anchor) != 1:
        raise SystemExit(
            "Expected exactly one APP_VERSION = 1.5.10 in the pinned source; "
            f"found {app.count(version_anchor)}. Refusing to publish."
        )
    app = app.replace(version_anchor, 'APP_VERSION = "1.5.18"', 1)
    if app.count('APP_VERSION = "1.5.18"') != 1:
        raise SystemExit("Internal application version was not set to 1.5.18.")

    old_open = "            with urllib.request.urlopen(req_html, timeout=12) as resp_h:"
    if app.count(old_open) != 1:
        raise SystemExit(
            "Expected exactly one Ozon product-page urlopen call; "
            f"found {app.count(old_open)}. Refusing an ambiguous patch."
        )
    anchor = "\ndef _ozon_http_error_detail("
    if app.count(anchor) != 1:
        raise SystemExit("Could not uniquely locate the Ozon HTTP diagnostics helper.")
    app = app.replace(anchor, "\n" + REDIRECT_HELPER + anchor, 1)
    ct_helper_anchor = "\ndef _ct_database_path() -> str:"
    if app.count(ct_helper_anchor) != 1:
        raise SystemExit("Could not uniquely locate local competitor tracker helpers.")
    app = app.replace(ct_helper_anchor, "\n" + MANUAL_TRACKER_HELPER + ct_helper_anchor, 1)
    app = app.replace("                availability TEXT\n            );", "                availability TEXT,\n                source TEXT NOT NULL DEFAULT 'automatic',\n                source_note TEXT NOT NULL DEFAULT ''\n            );", 1)
    init_start = app.find("def _ct_initialize() -> None:")
    init_end = app.find("\ndef _ct_normalize_sku", init_start)
    if init_start < 0 or init_end < 0:
        raise SystemExit("Could not isolate tracker initialization.")
    init_block = app[init_start:init_end]
    if init_block.count("        connection.commit()") != 1:
        raise SystemExit("Unexpected tracker initialization structure.")
    init_block = init_block.replace("        connection.commit()", "        _ct_ensure_source_columns(connection)\n        connection.commit()", 1)
    app = app[:init_start] + init_block + app[init_end:]
    old_insert = (
        "            INSERT INTO price_snapshots\n"
        "                (sku, collected_at, current_price, card_price, original_price, availability)\n"
        "            VALUES (?, ?, ?, ?, ?, ?)\n"
        "        \"\"\", (sku, now, current, card, original, availability))"
    )
    new_insert = (
        "            INSERT INTO price_snapshots\n"
        "                (sku, collected_at, current_price, card_price, original_price, availability, source, source_note)\n"
        "            VALUES (?, ?, ?, ?, ?, ?, 'automatic', '')\n"
        "        \"\"\", (sku, now, current, card, original, availability))"
    )
    if app.count(old_insert) != 1:
        raise SystemExit("Could not uniquely locate automatic price insert.")
    app = app.replace(old_insert, new_insert, 1)
    app = app.replace("s.availability, s.collected_at\n            FROM tracked_products", "s.availability, s.collected_at, s.source, s.source_note\n            FROM tracked_products", 1)
    app = app.replace("SELECT collected_at, current_price, card_price, original_price\n            FROM price_snapshots", "SELECT collected_at, current_price, card_price, original_price, source, source_note\n            FROM price_snapshots", 1)
    manual_ui_anchor = "\n        ct_products = _ct_list_products()"
    manual_ui = r''' 
        with st.container(border=True):
            st.subheader(tr("Сохранить цену вручную", "Record a price manually"))
            st.caption(tr(
                "Открой карточку Ozon в обычном браузере и внеси видимые значения. Запись будет помечена как ручная.",
                "Open the Ozon card in your normal browser and enter the visible prices. This observation is marked manual.",
            ))
            with st.form("ct_manual_price_form", clear_on_submit=False):
                manual_url = st.text_input(tr("Ссылка Ozon или SKU", "Ozon URL or SKU"), key="ct_manual_product_url")
                manual_title = st.text_input(tr("Название товара (необязательно)", "Product title (optional)"), key="ct_manual_title")
                manual_buyer, manual_card = st.columns(2)
                with manual_buyer:
                    manual_buyer_price = st.number_input(tr("Цена покупателя, ₽ (0 — пропустить)", "Buyer price, ₽ (0 to skip)"), min_value=0.0, value=0.0, step=1.0, key="ct_manual_buyer_price")
                with manual_card:
                    manual_card_price = st.number_input(tr("Цена Ozon Карты, ₽ (0 — пропустить)", "Ozon Card price, ₽ (0 to skip)"), min_value=0.0, value=0.0, step=1.0, key="ct_manual_card_price")
                manual_original_price = st.number_input(tr("Старая цена, ₽ (необязательно)", "Original price, ₽ (optional)"), min_value=0.0, value=0.0, step=1.0, key="ct_manual_original_price")
                manual_source_note = st.text_input(tr("Примечание (необязательно)", "Note (optional)"), key="ct_manual_source_note")
                manual_submit = st.form_submit_button(tr("Сохранить ручное наблюдение", "Save manual observation"), type="primary", width="stretch")
            if manual_submit:
                if not _ct_normalize_sku(manual_url):
                    st.error(tr("Укажи корректный SKU или HTTPS-ссылку на карточку Ozon.", "Enter a valid SKU or HTTPS Ozon product URL."))
                elif _ct_save_manual_observation(manual_url, manual_title, manual_buyer_price, manual_card_price, manual_original_price, manual_source_note):
                    st.success(tr("Ручная цена сохранена в локальную историю.", "Manual price saved to local history."))
                else:
                    st.warning(tr("Укажи хотя бы одну цену больше нуля.", "Enter at least one price greater than zero."))
'''
    if app.count(manual_ui_anchor) != 1:
        raise SystemExit("Could not uniquely locate tracker UI insertion point.")
    app = app.replace(manual_ui_anchor, "\n" + manual_ui + manual_ui_anchor, 1)
    app = app.replace('"availability", "collected_at",\n            ]].copy()', '"availability", "collected_at", "source",\n            ]].copy()', 1)
    app = app.replace('"collected_at": tr("Последняя проверка", "Last checked"),', '"collected_at": tr("Последняя проверка", "Last checked"),\n                "source": tr("Источник", "Source"),', 1)
    app = app.replace('                ct_fig = go.Figure()', '                st.dataframe(ct_hist_df[["collected_at", "current_price", "card_price", "source", "source_note"]], width="stretch", hide_index=True)\n                ct_fig = go.Figure()', 1)

    app = app.replace(
        old_open,
        "            with _open_ozon_product_page(req_html, timeout=12) as resp_h:",
        1,
    )

    # Instrument only the JSON product-card request, not catalog search.
    product_start = app.find("def fetch_ozon_public_card(sku_or_url: str) -> dict:")
    product_end = app.find("\ndef _extract_search_tiles_recursive", product_start)
    if product_start < 0 or product_end < 0:
        raise SystemExit("Could not isolate fetch_ozon_public_card for safe API diagnostics.")
    product_func = app[product_start:product_end]
    old_api_open = (
        "        with urllib.request.urlopen(req, timeout=8) as resp:\n"
        "            payload = json.loads(resp.read().decode(\"utf-8\", errors=\"replace\"))"
    )
    if product_func.count(old_api_open) != 1:
        raise SystemExit("Expected exactly one JSON API request in fetch_ozon_public_card.")
    new_api_open = (
        "        with _open_ozon_api_response(req, timeout=8) as resp:\n"
        "            payload = json.loads(resp.read().decode(\"utf-8\", errors=\"replace\"))\n"
        "        _ozon_api_payload_summary(payload)"
    )
    product_func = product_func.replace(old_api_open, new_api_open, 1)
    api_except = (
        "    except urllib.error.HTTPError as exc:\n"
        "        result[\"live_status\"] = \"blocked\" if exc.code in (403, 429) else \"error\""
    )
    if product_func.count(api_except) != 1:
        raise SystemExit("Could not uniquely locate JSON API HTTPError handler.")
    parsed_summary = (
        "        print(\n"
        "            f\"[Ozon API] parsed title={bool(result.get('title'))} \"\n"
        "            f\"price={bool(result.get('current_price'))} \"\n"
        "            f\"card_price={bool(result.get('ozon_card_price'))} \"\n"
        "            f\"old_price={bool(result.get('old_price'))}\"\n"
        "        )\n"
    )
    product_func = product_func.replace(api_except, parsed_summary + api_except, 1)
    generic_except = (
        "    except Exception as exc:\n"
        "        result[\"live_status\"] = \"error\""
    )
    if product_func.count(generic_except) != 1:
        raise SystemExit("Could not uniquely locate JSON API generic exception handler.")
    product_func = product_func.replace(
        generic_except,
        "    except Exception as exc:\n"
        "        print(f\"[Ozon API] parse/request exception type={type(exc).__name__}\")\n"
        "        result[\"live_status\"] = \"error\"",
        1,
    )
    app = app[:product_start] + product_func + app[product_end:]


    compile(app, "app.py", "exec")
    members["app.py"] = app.encode("utf-8")

    output = Path("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(FILES):
            dst.writestr(name, members[name])
    with zipfile.ZipFile(output, "r") as check:
        if set(check.namelist()) != FILES or check.testzip() is not None:
            raise SystemExit("Built ZIP failed inventory or CRC validation.")
        for name in FILES - {"app.py"}:
            if check.read(name) != members[name]:
                raise SystemExit(f"Unexpected change to {name}.")
        built_app = check.read("app.py").decode("utf-8")
        compile(built_app, "app.py", "exec")
        if "_open_ozon_product_page(req_html, timeout=12)" not in built_app:
            raise SystemExit("HTTPS redirect handler was not wired into the product-page fallback.")
        if built_app.count('APP_VERSION = "1.5.18"') != 1:
            raise SystemExit("Built application does not report internal version 1.5.18.")
        if 'APP_VERSION = "1.5.10"' in built_app:
            raise SystemExit("Built application still contains the old internal version.")

    sha256 = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": sha256,
        "release_notes": (
            "v1.5.18: Logs the redacted Location destination of JSON API HTTP errors, plus safe metadata for the public JSON product-data request and each "
            "HTML redirect hop/final response; URLs are query-redacted. Adds manual "
            "price entry with explicit manual/automatic provenance and timestamps in "
            "the isolated local SQLite tracker. Existing local history is migrated "
            "without deletion. Continues rejecting unsafe redirects and does not "
            "bypass Ozon access restrictions."
        ),
        "release_notes_ru": (
            "v1.5.18: Добавлена безопасная диагностика каждого перехода Ozon и итогового "
            "ответа; параметры запросов в журнал не записываются. Добавлен ручной ввод "
            "цен с явной отметкой источника и временем наблюдения в отдельной SQLite-базе. "
            "Существующая история сохраняется при миграции. Небезопасные редиректы "
            "отклоняются; обход ограничений Ozon не выполняется."
        ),
        "release_notes_en": (
            "v1.5.18: Logs the redacted Location destination of JSON API HTTP errors, plus safe metadata for the public JSON product-data request and each "
            "HTML redirect hop/final response; URLs are query-redacted. Adds manual "
            "price entry with explicit source provenance and timestamps in isolated "
            "local SQLite history, preserving existing records during migration. "
            "Rejects unsafe redirects and does not bypass Ozon access restrictions."
        ),
    }
    Path("latest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Built {NEW_VERSION}; SHA-256={sha256}; ZIP size={output.stat().st_size} bytes")

if __name__ == "__main__":
    main()
