#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.5.20 JSON API diagnostic update from the pinned v1.5.10 package.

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
NEW_VERSION = "1.5.20"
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


PLAYWRIGHT_HELPER = r'''
import atexit
import json
import queue
import re
import threading
from decimal import Decimal, InvalidOperation


def _ozon_playwright_clean_price(value):
    """Parse one RUB amount without guessing or concatenating unrelated numbers."""
    if value is None or isinstance(value, bool):
        return None
    raw = str(value).strip().replace("\u00a0", " ").replace("\u202f", " ")
    raw = raw.replace("₽", "").replace("руб.", "").replace("RUB", "").strip()
    raw = re.sub(r"(?<=\d)[\s](?=\d)", "", raw).replace(",", ".")
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", raw):
        return None
    try:
        amount = Decimal(raw)
    except (InvalidOperation, ValueError):
        return None
    if amount < Decimal("10") or amount > Decimal("100000000"):
        return None
    if amount != amount.to_integral_value():
        return None
    return int(amount)


def _ozon_playwright_prices_in_ruble_text(text):
    values = []
    for line in str(text or "").splitlines():
        if "₽" not in line:
            continue
        for match in re.finditer(r"(?<!\d)(\d[\d\s\u00a0\u202f]*(?:[,.]\d{1,2})?)\s*₽", line):
            price = _ozon_playwright_clean_price(match.group(1))
            if price is not None and price not in values:
                values.append(price)
    return values


def _ozon_playwright_jsonld_price(html):
    scripts = re.findall(
        r"<script[^>]*type=['\"]application/ld\+json['\"][^>]*>(.*?)</script>",
        html or "", re.I | re.S
    )
    candidates = []
    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            node_type = node.get("@type")
            product_node = node_type == "Product" or (
                isinstance(node_type, list) and "Product" in node_type
            )
            if product_node:
                offers = node.get("offers")
                offer_list = offers if isinstance(offers, list) else [offers]
                for offer in offer_list:
                    if not isinstance(offer, dict):
                        continue
                    currency = str(offer.get("priceCurrency") or "").upper()
                    if currency not in ("", "RUB"):
                        continue
                    price = _ozon_playwright_clean_price(offer.get("price"))
                    if price is not None and price not in candidates:
                        candidates.append(price)
            if "@graph" in node:
                walk(node["@graph"])
    for raw in scripts:
        try:
            walk(json.loads(raw.strip()))
        except (TypeError, ValueError):
            continue
    return candidates[0] if len(candidates) == 1 else None


def _ozon_playwright_extract(html, price_state=None, price_box_text="", old_price_text="", body_text=""):
    found = {
        "title": "", "current_price": None, "ozon_card_price": None,
        "old_price": None, "out_of_stock": False, "stock_count": None,
    }
    if price_state:
        try:
            state = json.loads(price_state) if isinstance(price_state, str) else price_state
            if isinstance(state, dict):
                found["current_price"] = _ozon_playwright_clean_price(state.get("price"))
                found["ozon_card_price"] = _ozon_playwright_clean_price(state.get("cardPrice"))
                found["old_price"] = _ozon_playwright_clean_price(
                    state.get("originalPrice") or state.get("oldPrice")
                )
        except (TypeError, ValueError):
            pass
    if found["current_price"] is None:
        found["current_price"] = _ozon_playwright_jsonld_price(html)
    if found["current_price"] is None:
        box_prices = _ozon_playwright_prices_in_ruble_text(price_box_text)
        if len(box_prices) == 1:
            found["current_price"] = box_prices[0]
    if found["old_price"] is None:
        old_prices = _ozon_playwright_prices_in_ruble_text(old_price_text)
        if len(old_prices) == 1:
            found["old_price"] = old_prices[0]
    body = str(body_text or "")
    found["out_of_stock"] = any(
        phrase in body.lower()
        for phrase in ("этот товар закончился", "товар закончился", "узнать о поступлении")
    )
    stock_match = re.search(r"Осталось\s+(?:всего\s+)?(\d+)\s*(?:шт|штук)", body, re.I)
    if stock_match:
        try:
            found["stock_count"] = int(stock_match.group(1))
        except (TypeError, ValueError):
            pass
    return found


class _OzonPlaywrightWorker:
    """One long-lived ordinary Edge process; all Playwright calls stay on its owner thread."""
    def __init__(self):
        self.jobs = queue.Queue()
        self.ready = threading.Event()
        self.startup_error = None
        self.thread = threading.Thread(target=self._serve, name="20bar-ozon-playwright", daemon=True)
        self.thread.start()
        self.ready.wait(30)

    def _serve(self):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                self.ready.set()
                while True:
                    job = self.jobs.get()
                    if job is None:
                        break
                    try:
                        job["result"] = self._fetch(browser, job["sku"])
                    except Exception as exc:
                        print(f"[Ozon Playwright] request unavailable: {type(exc).__name__}")
                        job["result"] = {"current_price": None}
                    finally:
                        job["event"].set()
                browser.close()
        except Exception as exc:
            self.startup_error = type(exc).__name__
            self.ready.set()
            print(f"[Ozon Playwright] browser startup unavailable: {self.startup_error}")
            while True:
                job = self.jobs.get()
                if job is None:
                    break
                job["result"] = {"current_price": None}
                job["event"].set()

    def submit(self, sku, timeout=35):
        if not self.ready.wait(30):
            print("[Ozon Playwright] browser startup timed out")
            return {"current_price": None}
        if self.startup_error:
            return {"current_price": None}
        job = {"sku": sku, "event": threading.Event(), "result": None}
        self.jobs.put(job)
        if not job["event"].wait(timeout):
            print("[Ozon Playwright] product request timed out")
            return {"current_price": None}
        return job["result"] or {"current_price": None}

    @staticmethod
    def _fetch(browser, sku):
        target_url = f"https://www.ozon.ru/product/{sku}/"
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="ru-RU",
        )
        try:
            page = context.new_page()
            def route_resources(route):
                if route.request.resource_type in ("image", "media"):
                    route.abort()
                else:
                    route.continue_()
            page.route("**/*", route_resources)
            response = page.goto(target_url, wait_until="domcontentloaded", timeout=18000)
            status = response.status if response is not None else None
            if status is not None and status >= 400:
                print(f"[Ozon Playwright] response status={status}; no price accepted")
                return {"current_price": None}
            try:
                page.locator('[id*="state-webPrice"], [data-widget="webPrice"]').first.wait_for(
                    state="attached", timeout=6000
                )
            except Exception:
                pass
            try:
                title = (page.title() or "").replace(
                    " - купить в интернет-магазине OZON", ""
                ).split(" - купить")[0].strip()
            except Exception:
                title = ""
            try:
                body_text = page.locator("body").inner_text(timeout=3000)
            except Exception:
                body_text = ""
            state_raw = None
            try:
                state_locator = page.locator('[id*="state-webPrice"]').first
                if state_locator.count():
                    state_raw = state_locator.get_attribute("data-state")
            except Exception:
                pass
            price_box_text = ""
            for selector in (
                '[data-widget="webPrice"]',
                '[data-widget="webBuyBox"]',
                '[id*="webPrice"]',
                'div[class*="price"]',
            ):
                try:
                    locator = page.locator(selector).first
                    if locator.count():
                        candidate = locator.inner_text(timeout=2000)
                        if "₽" in candidate:
                            price_box_text = candidate
                            break
                except Exception:
                    continue
            old_price_text = ""
            try:
                old_locator = page.locator(
                    's, del, [class*="strike"], [class*="original"], [style*="line-through"]'
                )
                old_candidates = []
                for index in range(min(old_locator.count(), 8)):
                    candidate = old_locator.nth(index).inner_text(timeout=1000)
                    if "₽" in candidate:
                        old_candidates.append(candidate)
                if old_candidates:
                    old_price_text = "\n".join(old_candidates)
            except Exception:
                pass
            data = _ozon_playwright_extract(
                page.content(), state_raw, price_box_text, old_price_text, body_text
            )
            data["title"] = title
            data["response_status"] = status
            if data["out_of_stock"]:
                print("[Ozon Playwright] product page explicitly indicates out of stock")
            if data["current_price"] is not None:
                print("[Ozon Playwright] extracted price from validated product data")
            else:
                print(f"[Ozon Playwright] no unambiguous product price; response_status={status}")
            return data
        finally:
            context.close()


_ozon_playwright_worker = None
_ozon_playwright_worker_lock = threading.Lock()


def _fetch_ozon_product_with_playwright(sku):
    global _ozon_playwright_worker
    with _ozon_playwright_worker_lock:
        if _ozon_playwright_worker is None:
            _ozon_playwright_worker = _OzonPlaywrightWorker()
        worker = _ozon_playwright_worker
    return worker.submit(sku)


def _shutdown_ozon_playwright_worker():
    worker = _ozon_playwright_worker
    if worker is not None and worker.thread.is_alive():
        worker.jobs.put(None)
        worker.thread.join(timeout=4)


atexit.register(_shutdown_ozon_playwright_worker)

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

    requirements = members["requirements.txt"].decode("utf-8")
    if not any(line.strip().lower().startswith("playwright") for line in requirements.splitlines()):
        requirements = requirements.rstrip() + "\nplaywright>=1.50,<2\n"
    members["requirements.txt"] = requirements.encode("utf-8")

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
    app = app.replace(version_anchor, 'APP_VERSION = "1.5.20"', 1)
    if app.count('APP_VERSION = "1.5.20"') != 1:
        raise SystemExit("Internal application version was not set to 1.5.20.")

    old_open = "            with urllib.request.urlopen(req_html, timeout=12) as resp_h:"
    if app.count(old_open) != 1:
        raise SystemExit(
            "Expected exactly one Ozon product-page urlopen call; "
            f"found {app.count(old_open)}. Refusing an ambiguous patch."
        )
    anchor = "\ndef _ozon_http_error_detail("
    if app.count(anchor) != 1:
        raise SystemExit("Could not uniquely locate the Ozon HTTP diagnostics helper.")
    app = app.replace(anchor, "\n" + REDIRECT_HELPER + "\n" + PLAYWRIGHT_HELPER + anchor, 1)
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
        "        browser_data = _fetch_ozon_product_with_playwright(sku)\n"
        "        if browser_data.get('current_price') is not None:\n"
        "            for field in ('title', 'current_price', 'ozon_card_price', 'old_price'):\n"
        "                if browser_data.get(field) is not None and browser_data.get(field) != '':\n"
        "                    result[field] = browser_data[field]\n"
        "            result['source_label'] = 'Live ozon.ru · Playwright'\n"
        "            if browser_data.get('out_of_stock'):\n"
        "                result['availability'] = 'out_of_stock'\n"
        "            if result['old_price'] and result['old_price'] > result['current_price']:\n"
        "                result['discount_pct'] = round((result['old_price'] - result['current_price']) / result['old_price'] * 100)\n"
        "            print('[Ozon] Playwright parser returned a usable public product price')\n"
        "            return result\n"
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
        for name in FILES - {"app.py", "requirements.txt"}:
            if check.read(name) != members[name]:
                raise SystemExit(f"Unexpected change to {name}.")
        built_app = check.read("app.py").decode("utf-8")
        compile(built_app, "app.py", "exec")
        if "_open_ozon_product_page(req_html, timeout=12)" not in built_app:
            raise SystemExit("HTTPS redirect handler was not wired into the product-page fallback.")
        if built_app.count('APP_VERSION = "1.5.20"') != 1:
            raise SystemExit("Built application does not report internal version 1.5.20.")
        if 'APP_VERSION = "1.5.10"' in built_app:
            raise SystemExit("Built application still contains the old internal version.")

    sha256 = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": sha256,
        "release_notes": (
            "v1.5.20: Logs the redacted Location destination of JSON API HTTP errors, plus safe metadata for the public JSON product-data request and each "
            "HTML redirect hop/final response; URLs are query-redacted. Continues upgrading "
            "same-site HTTP Location targets to HTTPS; rejects "
            "off-site redirects and unsafe URL forms. Does not bypass Ozon anti-bot "
            "restrictions. Preserves all v1.5.10 features, including the manual Competitor "
            "Tracker and isolated local SQLite price history."
        ),
        "release_notes_ru": (
            "v1.5.20: Добавлена безопасная диагностика каждого перехода Ozon и итогового "
            "ответа; параметры запросов в журнал не записываются. Переходы на HTTP для "
            "доменов Ozon по-прежнему переводятся на HTTPS. Внешние и небезопасные "
            "редиректы отклоняются; обход антибот-защиты не выполняется. Функции v1.5.10 "
            "сохранены."
        ),
        "release_notes_en": (
            "v1.5.20: Logs the redacted Location destination of JSON API HTTP errors, plus safe metadata for the public JSON product-data request and each "
            "HTML redirect hop/final response; URLs are query-redacted. Upgrades same-site "
            "HTTP Location targets to HTTPS, rejects off-site/"
            "unsafe redirects, and does not bypass anti-bot restrictions. Preserves all "
            "v1.5.10 features."
        ),
    }
    Path("latest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Built {NEW_VERSION}; SHA-256={sha256}; ZIP size={output.stat().st_size} bytes")

if __name__ == "__main__":
    main()
