# Security review: Ozon competitor tracker source

Review date: 2026-12-08

## Scope and limitations

Reviewed the public source tree of AVSlabs1/ozon-competitor-tracker at commit
f59b477089c1d36ac846e83840b2f568e5263481, including its parser, service,
database, Telegram handlers/notifier, configuration, requirements and Docker
files. This was a static source review. The project was not installed or run,
and no claim of malware-free status or binary/runtime safety is possible.

## Findings

- No obvious hidden payload downloader, persistence installer, credential
  stealer, obfuscated execution, or destructive filesystem routine was found
  in the reviewed source.
- The short-link handler in alerts/handlers.py checks whether the submitted
  text contains the substring "ozon.ru/t/" and then passes the first URL found
  in that text to curl. It does not first enforce an exact Ozon hostname.
  This creates a potential server-side request forgery / unintended outbound
  request risk if untrusted users can reach that handler.
- The repository contains an administrator-only database wipe operation.
  It is guarded by the configured administrator chat ID and a confirmation
  callback, but it is still a destructive capability.
- The database backup feature sends the SQLite database file to the Telegram
  chat that invokes the backup callback. This is an intentional data-export
  feature, but it moves database contents outside the local machine.
- The Telegram bot sends product/price notifications and supports private
  messages and broadcasts. This requires a bot token and sends data to
  Telegram by design.
- PROXY_SERVER can route browser traffic through a third party. A proxy
  operator may observe connection metadata and potentially traffic details.
- requirements.txt uses open-ended minimum versions rather than a fully pinned
  and hash-locked dependency set. This is a supply-chain reproducibility risk.
- The README advertises Playwright stealth/WAF bypass, but the reviewed
  parsers/ozon.py does not import a stealth plugin. Its parser does use
  Playwright and optional proxy configuration.

## 20BAR integration decision

Do not copy the external Telegram bot, admin commands, database administration,
backup/broadcast features, proxy support, or short-link curl handler into 20BAR.
Use only the general idea of reading publicly exposed Ozon product-page data.

The 20BAR implementation in this branch is intentionally limited to:
- HTTPS URLs on the exact official Ozon hostnames;
- one public product page at a time;
- no login, cookies, proxies, stealth, CAPTCHA solving, or access-control bypasses;
- rejection of redirects to non-Ozon hosts;
- a fresh, non-persistent browser context with downloads disabled;
- local SQLite snapshots separate from the operational MySQL database;
- parameterized SQL statements.

## What remains unverified

This review does not scan downloaded binaries, installed dependencies, Chromium,
the host operating system, or runtime network traffic. This is not a guarantee
that the external project is malware-free. Before production use, dependencies
and browser installation must be reviewed and pinned, and the parser must be
tested on the user's Windows environment.
