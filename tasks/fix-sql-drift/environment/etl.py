#!/usr/bin/env python3
"""Broken order-revenue ETL script (intentional bugs for fix-sql-drift benchmark)."""

import argparse
import sqlite3
from pathlib import Path

BROKEN_QUERY = """
SELECT
    substr(o.order_ts, 1, 7) AS month,
    c.region AS region,
    COUNT(o.order_id) AS completed_orders,
    SUM(oi.qty * oi.unit_price_cents) AS gross_cents,
    SUM(o.discount_cents) AS discount_cents,
    SUM((oi.qty * oi.unit_price_cents) - o.discount_cents) AS net_revenue_cents,
    SUM(p.amount_cents) AS collected_payment_cents
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN payments p ON p.order_id = o.order_id
GROUP BY substr(o.order_ts, 1, 7), c.region
ORDER BY month ASC, region ASC
"""


def run_etl(input_path: Path, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(input_path)
    rows = src.execute(BROKEN_QUERY).fetchall()
    src.close()

    dst = sqlite3.connect(output_path)
    dst.execute(
        """
        CREATE TABLE IF NOT EXISTS monthly_region_revenue (
            month TEXT NOT NULL,
            region TEXT NOT NULL,
            completed_orders INTEGER NOT NULL,
            gross_cents INTEGER NOT NULL,
            discount_cents INTEGER,
            net_revenue_cents INTEGER,
            collected_payment_cents INTEGER NOT NULL
        )
        """
    )
    dst.executemany(
        "INSERT INTO monthly_region_revenue VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    dst.commit()
    dst.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build monthly_region_revenue table.")
    parser.add_argument("--input", type=Path, default=Path("/app/data/raw_orders.db"))
    parser.add_argument("--output", type=Path, default=Path("/app/output/analytics.db"))
    args = parser.parse_args()
    run_etl(args.input, args.output)


if __name__ == "__main__":
    main()