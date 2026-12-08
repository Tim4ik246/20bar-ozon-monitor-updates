# 20BAR competitor tracker — development stage 1

This branch contains the first isolated implementation step: a conservative
public Ozon product-page parser and local SQLite snapshot storage.

It is not yet connected to the Streamlit navigation or the production update
package. The existing 20BAR monitoring pages and MySQL tables are unchanged.

## Safety boundaries

- HTTPS URLs only, exact official Ozon hostnames only.
- Redirects to non-Ozon hosts are rejected.
- No Ozon login, cookies, proxy, stealth plugin, CAPTCHA solving, or
  access-control bypass.
- No Telegram bot, background scheduler, database backup, or admin commands.
- Snapshots are written to a separate SQLite file under the current Windows
  user's LocalAppData folder.
- Browser context and browser process are closed after each parse.

## Local tests

Run:

    python -m unittest discover -s tests -v

The parser imports Playwright lazily. Unit tests for URL validation, price
normalization, extraction fallbacks, and SQLite storage do not need Chromium.
The actual browser integration test will be a later step after dependency and
Windows installation behaviour are checked.
