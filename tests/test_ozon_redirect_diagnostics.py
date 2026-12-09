"""Unit tests for the generated Ozon redirect handler and safe diagnostics."""
from __future__ import annotations

import ast
import contextlib
import io
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def load_redirect_helpers():
    builder = ast.parse(Path("build_v1_5_11.py").read_text(encoding="utf-8"))
    assignment = next(
        node for node in builder.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "REDIRECT_HELPER"
                for target in node.targets)
    )
    source = ast.literal_eval(assignment.value)
    namespace = {"urllib": urllib}
    exec(compile(source, "generated_ozon_redirect_helpers.py", "exec"), namespace)
    return namespace



def test_response_header_summary_is_allowlisted_and_redacted():
    helpers = load_redirect_helpers()
    summarize = helpers["_ozon_safe_response_headers"]
    headers = {
        "Server": "cloudflare",
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-cache",
        "X-Request-Id": "request-123",
        "Set-Cookie": "session=COOKIE_SECRET",
        "Authorization": "Bearer AUTH_SECRET",
        "X-Private-Token": "PRIVATE_SECRET",
    }
    result = summarize(headers)
    assert "Server=cloudflare" in result
    assert "Content-Type=text/html; charset=utf-8" in result
    assert "X-Request-Id=request-123" in result
    for secret in ("COOKIE_SECRET", "AUTH_SECRET", "PRIVATE_SECRET", "Set-Cookie", "Authorization"):
        assert secret not in result

def test_http_307_location_is_upgraded_and_logged_without_query():
    helpers = load_redirect_helpers()
    handler = helpers["_OzonHttpsRedirectHandler"]()
    request = urllib.request.Request("https://www.ozon.ru/product/3721968841/")
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        redirected = handler.redirect_request(
            request, None, 307, "Temporary Redirect", {},
            "http://www.ozon.ru/product/3721968841/?session_secret=do-not-log",
        )
    assert redirected.full_url == (
        "https://www.ozon.ru/product/3721968841/?session_secret=do-not-log"
    )
    log = output.getvalue()
    assert "redirect status=307" in log
    assert "https://www.ozon.ru/product/3721968841/" in log
    assert "session_secret" not in log
    assert "do-not-log" not in log


def test_identical_self_redirect_stops_immediately_and_logs_safely():
    helpers = load_redirect_helpers()
    handler = helpers["_OzonHttpsRedirectHandler"]()
    request = urllib.request.Request(
        "https://www.ozon.ru/product/3721968841/?private_token=secret"
    )
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        try:
            handler.redirect_request(
                request, None, 307, "Temporary Redirect", {},
                "https://www.ozon.ru/product/3721968841/?private_token=secret",
            )
        except urllib.error.HTTPError as error:
            assert error.code == 307
            assert "self-redirect to the same URL" in error.reason
            assert "prevent a redirect loop" in error.reason
        else:
            raise AssertionError("Identical self-redirect was not stopped")
    log = output.getvalue()
    assert "SELF_REDIRECT status=307" in log
    assert "action=stopped" in log
    assert "private_token" not in log
    assert "secret" not in log

def test_same_https_path_redirect_stops_when_query_changes():
    helpers = load_redirect_helpers()
    handler = helpers["_OzonHttpsRedirectHandler"]()
    request = urllib.request.Request(
        "https://www.ozon.ru/product/3721968841/?tracking=first"
    )
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        try:
            handler.redirect_request(
                request, None, 307, "Temporary Redirect", {},
                "https://www.ozon.ru/product/3721968841/?tracking=second",
            )
        except urllib.error.HTTPError as error:
            assert error.code == 307
            assert "self-redirect to the same URL" in error.reason
        else:
            raise AssertionError("Same-path HTTPS redirect with changed query was not stopped")
    log = output.getvalue()
    assert "SELF_REDIRECT status=307" in log
    assert "action=stopped" in log
    assert "tracking" not in log
    assert "first" not in log
    assert "second" not in log


def test_external_redirect_is_rejected():
    helpers = load_redirect_helpers()
    handler = helpers["_OzonHttpsRedirectHandler"]()
    request = urllib.request.Request("https://www.ozon.ru/product/3721968841/")
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            handler.redirect_request(
                request, None, 307, "Temporary Redirect", {},
                "https://example.com/collect",
            )
        except urllib.error.HTTPError as error:
            assert error.code == 307
            assert "Rejected unsafe Ozon redirect" in error.reason
        else:
            raise AssertionError("External redirect was not rejected")


def test_credentials_and_unexpected_ports_are_rejected():
    helpers = load_redirect_helpers()
    handler = helpers["_OzonHttpsRedirectHandler"]()
    request = urllib.request.Request("https://www.ozon.ru/product/1/")
    for location in (
        "https://user:pass@www.ozon.ru/product/1/",
        "https://www.ozon.ru:8443/product/1/",
    ):
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                handler.redirect_request(
                    request, None, 302, "Found", {}, location
                )
            except urllib.error.HTTPError:
                pass
            else:
                raise AssertionError(f"Unsafe redirect was not rejected: {location}")


def test_non_https_initial_request_is_rejected():
    helpers = load_redirect_helpers()
    request = urllib.request.Request("http://www.ozon.ru/product/1/")
    try:
        helpers["_open_ozon_product_page"](request)
    except ValueError as error:
        assert "HTTPS Ozon URL" in str(error)
    else:
        raise AssertionError("Non-HTTPS initial URL was accepted")


def test_final_response_status_url_and_content_type_are_logged(monkeypatch=None):
    helpers = load_redirect_helpers()

    class FakeResponse:
        status = 200
        headers = {"Content-Type": "text/html; charset=utf-8"}

        def geturl(self):
            return "https://www.ozon.ru/product/3721968841/?private=value"

        def getcode(self):
            return self.status

    class FakeOpener:
        def open(self, request, timeout):
            assert timeout == 12
            return FakeResponse()

    original = urllib.request.build_opener
    urllib.request.build_opener = lambda *handlers: FakeOpener()
    try:
        request = urllib.request.Request("https://www.ozon.ru/product/3721968841/")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            response = helpers["_open_ozon_product_page"](request, timeout=12)
        assert response.status == 200
        log = output.getvalue()
        assert "final response status=200" in log
        assert "content_type=text/html" in log
        assert "private=value" not in log
    finally:
        urllib.request.build_opener = original



def test_api_payload_summary_does_not_log_payload_values():
    helpers = load_redirect_helpers()
    output = io.StringIO()
    payload = {"widgetStates": {"productWidget": "private body"}, "seo": {"title": "private title"}, "token": "secret"}
    with contextlib.redirect_stdout(output):
        helpers["_ozon_api_payload_summary"](payload)
    log = output.getvalue()
    assert "widget_states=1" in log and "seo_present=True" in log
    assert "private body" not in log and "private title" not in log and "secret" not in log


def test_api_response_logs_safe_metadata_only():
    helpers = load_redirect_helpers()
    class FakeResponse:
        status = 200
        headers = {"Content-Type": "application/json; charset=utf-8"}
        def geturl(self):
            return "https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?secret=value"
        def getcode(self):
            return 200
    original = urllib.request.urlopen
    urllib.request.urlopen = lambda request, timeout: FakeResponse()
    try:
        request = urllib.request.Request("https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?secret=value")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            response = helpers["_open_ozon_api_response"](request, timeout=8)
        assert response.status == 200
        log = output.getvalue()
        assert "[Ozon API] response status=200" in log
        assert "content_type=application/json" in log
        assert "secret" not in log and "value" not in log
    finally:
        urllib.request.urlopen = original




def test_api_http_error_logs_redacted_location_destination():
    helpers = load_redirect_helpers()
    original = urllib.request.urlopen
    def raise_redirect(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            307,
            "Temporary Redirect",
            {"Location": "https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?private_session=secret"},
            None,
        )
    urllib.request.urlopen = raise_redirect
    try:
        request = urllib.request.Request(
            "https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?request_token=hidden"
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            try:
                helpers["_open_ozon_api_response"](request, timeout=8)
            except urllib.error.HTTPError as error:
                assert error.code == 307
            else:
                raise AssertionError("Expected HTTP 307 from fake API endpoint")
        log = output.getvalue()
        assert "[Ozon API] error status=307" in log
        assert "location=https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2" in log
        assert "private_session" not in log and "secret" not in log
        assert "request_token" not in log and "hidden" not in log
    finally:
        urllib.request.urlopen = original



def test_manual_tracker_source_migration_is_safe_and_idempotent():
    builder = ast.parse(Path("build_v1_5_11.py").read_text(encoding="utf-8"))
    assignment = next(
        node for node in builder.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "MANUAL_TRACKER_HELPER"
                for target in node.targets)
    )
    source = ast.literal_eval(assignment.value)
    sqlite3 = __import__("sqlite3")
    namespace = {"sqlite3": sqlite3}
    exec(compile(source, "generated_manual_tracker_helpers.py", "exec"), namespace)
    connection = sqlite3.connect(":memory:")
    connection.execute("""
        CREATE TABLE price_snapshots (
            id INTEGER PRIMARY KEY, sku TEXT, collected_at TEXT,
            current_price REAL, card_price REAL, original_price REAL, availability TEXT
        )
    """)
    namespace["_ct_ensure_source_columns"](connection)
    namespace["_ct_ensure_source_columns"](connection)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(price_snapshots)")}
    assert {"source", "source_note"} <= columns
    assert connection.execute("SELECT COUNT(*) FROM price_snapshots").fetchone()[0] == 0
    connection.close()


def test_manual_tracker_rejects_missing_price_before_database_access():
    builder = ast.parse(Path("build_v1_5_11.py").read_text(encoding="utf-8"))
    assignment = next(
        node for node in builder.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "MANUAL_TRACKER_HELPER"
                for target in node.targets)
    )
    source = ast.literal_eval(assignment.value)
    namespace = {"sqlite3": __import__("sqlite3")}
    exec(compile(source, "generated_manual_tracker_helpers.py", "exec"), namespace)
    namespace.update({
        "_ct_normalize_sku": lambda value: "3721968841" if str(value).strip() == "3721968841" else None,
        "_clean_price_number": lambda value: float(value) if value not in (None, "") and float(value) > 0 else None,
        "datetime": __import__("datetime").datetime,
        "build_ozon_product_url": lambda sku: "https://www.ozon.ru/product/" + sku + "/",
        "_ct_connect": lambda: (_ for _ in ()).throw(AssertionError("Database must not open for empty prices")),
    })
    assert namespace["_ct_save_manual_observation"]("3721968841", "", 0, 0, 0) is False
    assert namespace["_ct_save_manual_observation"]("invalid", "", 100, 0, 0) is False

if __name__ == "__main__":
    for check in (
        test_response_header_summary_is_allowlisted_and_redacted,
        test_api_payload_summary_does_not_log_payload_values,
        test_api_response_logs_safe_metadata_only,
        test_api_http_error_logs_redacted_location_destination,
        test_http_307_location_is_upgraded_and_logged_without_query,
        test_identical_self_redirect_stops_immediately_and_logs_safely,
        test_same_https_path_redirect_stops_when_query_changes,
        test_external_redirect_is_rejected,
        test_credentials_and_unexpected_ports_are_rejected,
        test_non_https_initial_request_is_rejected,
        test_final_response_status_url_and_content_type_are_logged,
        test_manual_tracker_source_migration_is_safe_and_idempotent,
        test_manual_tracker_rejects_missing_price_before_database_access,
    ):
        check()
    print("Ozon redirect diagnostics tests passed.")
