"""Local SQLite storage for competitor snapshots; no remote database access."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any


def database_path() -> Path:
    """Keep test history outside the installation folder and update package."""
    base = os.environ.get("LOCALAPPDATA")
    root = Path(base) if base else Path.home() / "AppData" / "Local"
    folder = root / "20BAR" / "OzonSalesMonitor"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "competitor_tracker_test.sqlite3"


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize() -> None:
    with _connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS competitor_products (
                sku TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS competitor_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT NOT NULL REFERENCES competitor_products(sku),
                collected_at TEXT NOT NULL,
                current_price TEXT,
                card_price TEXT,
                original_price TEXT,
                is_in_stock INTEGER,
                stock_count INTEGER
            );
            CREATE INDEX IF NOT EXISTS ix_competitor_snapshots_sku_time
                ON competitor_snapshots(sku, collected_at);
            """
        )


def save_snapshot(product: Any) -> None:
    """Save one parsed snapshot using parameterized SQL statements."""
    data = product.as_storage_dict()
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO competitor_products
                (sku, url, title, first_seen_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(sku) DO UPDATE SET
                url=excluded.url,
                title=excluded.title,
                last_seen_at=excluded.last_seen_at
            """,
            (
                data["sku"],
                data["url"],
                data["title"],
                data["collected_at"],
                data["collected_at"],
            ),
        )
        connection.execute(
            """
            INSERT INTO competitor_snapshots
                (sku, collected_at, current_price, card_price, original_price,
                 is_in_stock, stock_count)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["sku"],
                data["collected_at"],
                data["current_price"],
                data["card_price"],
                data["original_price"],
                None if data["is_in_stock"] is None else int(data["is_in_stock"]),
                data["stock_count"],
            ),
        )


def list_products() -> list[dict[str, Any]]:
    initialize()
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT p.sku, p.title, p.url, p.last_seen_at,
                   s.current_price, s.card_price, s.original_price,
                   s.is_in_stock, s.stock_count, s.collected_at
            FROM competitor_products AS p
            LEFT JOIN competitor_snapshots AS s
              ON s.id = (
                  SELECT s2.id
                  FROM competitor_snapshots AS s2
                  WHERE s2.sku = p.sku
                  ORDER BY s2.id DESC
                  LIMIT 1
              )
            ORDER BY p.last_seen_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def list_history(sku: str) -> list[dict[str, Any]]:
    initialize()
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT collected_at, current_price, card_price, original_price,
                   is_in_stock, stock_count
            FROM competitor_snapshots
            WHERE sku = ?
            ORDER BY collected_at
            """,
            (str(sku),),
        ).fetchall()
    return [dict(row) for row in rows]
