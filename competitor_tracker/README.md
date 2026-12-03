# Competitor Tracker — local test module

This experimental module is designed to be imported into the 20BAR Streamlit app.

## Local storage

Snapshots are written to `competitor_tracker_test.sqlite3` under the current Windows user's `%LOCALAPPDATA%\\20BAR\\OzonSalesMonitor` folder. This is separate from the company's MySQL database and survives normal app updates. The database is local to this Windows user account and is not uploaded to GitHub.

## Parser behavior

The parser opens the supplied public Ozon product URL in a normal Playwright Chromium session and reads data exposed by the product page. It does not use stealth plugins, proxy rotation, challenge solving, or access-control bypasses. If Ozon displays a verification or access restriction page, the test stops.

## Dependencies

Install `playwright` and `pandas` in the app environment, then install the Chromium browser once with `python -m playwright install chromium`.

## App integration

Import `render_competitor_tracker` into `app.py` and call it from a new sidebar navigation page. Keep it separate from existing MySQL-backed sales and stock reports. The integration should be made against the current 20BAR v1.5.5 package, not the older v1.4.0 ZIP that was uploaded earlier.
