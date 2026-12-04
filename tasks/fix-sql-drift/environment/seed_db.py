#!/usr/bin/env python3
"""Seeds /app/data/raw_orders.db during container build (removed immediately after)."""

import sqlite3
import sys
from pathlib import Path


def seed(db_path: Path) -> None:
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            region TEXT NOT NULL
        );

        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            order_ts TEXT NOT NULL,
            status TEXT NOT NULL,
            discount_cents INTEGER
        );

        CREATE TABLE order_items (
            item_id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            sku TEXT NOT NULL,
            qty INTEGER NOT NULL,
            unit_price_cents INTEGER NOT NULL
        );

        CREATE TABLE payments (
            payment_id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            amount_cents INTEGER NOT NULL,
            payment_status TEXT NOT NULL
        );
        """
    )

    cur.executemany(
        "INSERT INTO customers VALUES (?, ?, ?)",
        [
            (1, "Alice", "APAC"),
            (2, "Budi", "APAC"),
            (3, "Clara", "EMEA"),
            (4, "David", "NA"),
        ],
    )

    cur.executemany(
        "INSERT INTO orders VALUES (?, ?, ?, ?, ?)",
        [
            (101, 1, "2026-01-10T09:00:00Z", "completed", 500),
            (102, 2, "2026-01-22T18:30:00Z", "completed", None),
            (103, 1, "2026-01-28T11:00:00Z", "cancelled", 200),
            (104, 3, "2026-01-31T23:45:00Z", "completed", None),
            (105, 3, "2026-02-05T10:15:00Z", "completed", 1000),
            (106, 4, "2026-02-14T16:00:00Z", "refunded", 0),
        ],
    )

    cur.executemany(
        "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
        [
            (1, 101, "SKU-A", 2, 1000),
            (2, 101, "SKU-B", 1, 1500),
            (3, 102, "SKU-C", 3, 2000),
            (4, 103, "SKU-A", 1, 5000),
            (5, 104, "SKU-D", 2, 2500),
            (6, 104, "SKU-E", 1, 1000),
            (7, 105, "SKU-F", 4, 1250),
            (8, 106, "SKU-G", 1, 9000),
        ],
    )

    cur.executemany(
        "INSERT INTO payments VALUES (?, ?, ?, ?)",
        [
            (1, 101, 1000, "failed"),
            (2, 101, 1500, "succeeded"),
            (3, 101, 1500, "succeeded"),
            (4, 102, 6000, "succeeded"),
            (5, 103, 4800, "refunded"),
            (6, 105, 4000, "succeeded"),
            (7, 106, 9000, "succeeded"),
        ],
    )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    seed(Path(sys.argv[1]))