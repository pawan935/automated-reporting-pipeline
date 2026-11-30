"""Load validated rows into the SQLite warehouse - idempotently."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id    TEXT PRIMARY KEY,
    order_date  TEXT NOT NULL,
    region      TEXT NOT NULL,
    product     TEXT NOT NULL,
    category    TEXT NOT NULL,
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    unit_price  REAL NOT NULL CHECK (unit_price > 0),
    discount    REAL NOT NULL,
    revenue     REAL NOT NULL,
    source_file TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS load_log (
    file_hash     TEXT PRIMARY KEY,
    file_name     TEXT NOT NULL,
    loaded_at     TEXT NOT NULL,
    rows_loaded   INTEGER NOT NULL,
    rows_rejected INTEGER NOT NULL,
    reject_reasons TEXT
);
CREATE INDEX IF NOT EXISTS ix_orders_date ON orders(order_date);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    return con


def already_loaded(con: sqlite3.Connection, file_hash: str) -> str | None:
    row = con.execute("SELECT file_name FROM load_log WHERE file_hash = ?", (file_hash,)).fetchone()
    return row[0] if row else None


def load_file(con: sqlite3.Connection, valid: pd.DataFrame, file_name: str, file_hash: str,
              rejected_count: int, reject_reasons: dict) -> int:
    """Insert rows and log the file in ONE transaction: either both happen or neither does."""
    rows = valid.assign(source_file=file_name)
    cols = ["order_id", "order_date", "region", "product", "category", "quantity", "unit_price",
            "discount", "revenue", "source_file"]
    with con:  # transaction
        before = con.total_changes
        con.executemany(f"INSERT OR IGNORE INTO orders ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                        rows[cols].itertuples(index=False, name=None))
        inserted = con.total_changes - before
        con.execute("INSERT INTO load_log VALUES (?, ?, ?, ?, ?, ?)",
                    (file_hash, file_name, datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     inserted, rejected_count, str(reject_reasons)))
    return inserted
