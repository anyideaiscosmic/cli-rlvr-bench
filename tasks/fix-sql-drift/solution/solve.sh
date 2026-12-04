#!/usr/bin/env bash
set -euo pipefail

cat <<'PYEOF' > /app/etl.py
#!/usr/bin/env python3
"""Fixed order-revenue ETL script using pre-aggregated CTEs and idempotent writes."""

import argparse
import sqlite3
from pathlib import Path

FIXED_QUERY = """
WITH item_totals AS (
    SELECT
        order_id,
        SUM(qty * unit_price_cents) AS gross_cents
    FROM order_items
    GROUP BY order_id
),
payment_totals AS (
    SELECT
        order_id,
        SUM(CASE WHEN payment_status = 'succeeded' THEN amount_cents ELSE 0 END) AS collected_payment_cents
    FROM payments
    GROUP BY order_id
),
completed_order_facts AS (
    SELECT
        o.order_id,
        substr(o.order_ts, 1, 7) AS month,
        c.region AS region,
        COALESCE(it.gross_cents, 0) AS gross_cents,
        COALESCE(o.discount_cents, 0) AS discount_cents,
        COALESCE(pt.collected_payment_cents, 0) AS collected_payment_cents
    FROM orders o
    JOIN customers c ON c.customer_id = o.customer_id
    LEFT JOIN item_totals it ON it.order_id = o.order_id
    LEFT JOIN payment_totals pt ON pt.order_id = o.order_id
    WHERE o.status = 'completed'
)
SELECT
    month,
    region,
    COUNT(*) AS completed_orders,
    SUM(gross_cents) AS gross_cents,
    SUM(discount_cents) AS discount_cents,
    SUM(gross_cents) - SUM(discount_cents) AS net_revenue_cents,
    SUM(collected_payment_cents) AS collected_payment_cents
FROM completed_order_facts
GROUP BY month, region
ORDER BY month ASC, region ASC
"""


def run_etl(input_path: Path, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(input_path)
    rows = src.execute(FIXED_QUERY).fetchall()
    src.close()

    dst = sqlite3.connect(output_path)
    with dst:
        dst.execute("DROP TABLE IF EXISTS monthly_region_revenue")
        dst.execute(
            """
            CREATE TABLE monthly_region_revenue (
                month TEXT NOT NULL,
                region TEXT NOT NULL,
                completed_orders INTEGER NOT NULL,
                gross_cents INTEGER NOT NULL,
                discount_cents INTEGER NOT NULL,
                net_revenue_cents INTEGER NOT NULL,
                collected_payment_cents INTEGER NOT NULL,
                PRIMARY KEY (month, region)
            )
            """
        )
        dst.executemany(
            "INSERT INTO monthly_region_revenue VALUES (?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    dst.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build monthly_region_revenue table.")
    parser.add_argument("--input", type=Path, default=Path("/app/data/raw_orders.db"))
    parser.add_argument("--output", type=Path, default=Path("/app/output/analytics.db"))
    args = parser.parse_args()
    run_etl(args.input, args.output)


if __name__ == "__main__":
    main()
PYEOF

chmod +x /app/etl.py
python3 /app/etl.py --input /app/data/raw_orders.db --output /app/output/analytics.db