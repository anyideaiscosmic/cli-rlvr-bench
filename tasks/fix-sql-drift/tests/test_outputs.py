"""Deterministic verifier + anti-hardcoding perturbation tests for fix-sql-drift."""

import sqlite3
import subprocess
from pathlib import Path

DEFAULT_INPUT = Path("/app/data/raw_orders.db")
DEFAULT_OUTPUT = Path("/app/output/analytics.db")
ETL_SCRIPT = Path("/app/etl.py")

EXPECTED_COLUMNS = [
    "month",
    "region",
    "completed_orders",
    "gross_cents",
    "discount_cents",
    "net_revenue_cents",
    "collected_payment_cents",
]

EXPECTED_DEFAULT_ROWS = [
    ("2026-01", "APAC", 2, 9500, 500, 9000, 9000),
    ("2026-01", "EMEA", 1, 6000, 0, 6000, 0),
    ("2026-02", "EMEA", 1, 5000, 1000, 4000, 4000),
]


def _fetch_rows(db_path: Path) -> list[tuple]:
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        """
        SELECT month, region, completed_orders, gross_cents,
               discount_cents, net_revenue_cents, collected_payment_cents
        FROM monthly_region_revenue
        ORDER BY month ASC, region ASC
        """
    ).fetchall()
    conn.close()
    return rows


def test_schema_and_columns() -> None:
    assert DEFAULT_OUTPUT.is_file(), f"Missing output DB at {DEFAULT_OUTPUT}"
    conn = sqlite3.connect(DEFAULT_OUTPUT)
    cols = [row[1] for row in conn.execute("PRAGMA table_info(monthly_region_revenue)").fetchall()]
    conn.close()
    assert cols == EXPECTED_COLUMNS, f"Column mismatch: expected {EXPECTED_COLUMNS}, got {cols}"


def test_default_db_exact_revenue() -> None:
    rows = _fetch_rows(DEFAULT_OUTPUT)
    assert rows == EXPECTED_DEFAULT_ROWS, (
        f"Revenue mismatch on default DB.\nExpected: {EXPECTED_DEFAULT_ROWS}\nActual:   {rows}"
    )


def test_idempotent_rerun(tmp_path: Path) -> None:
    out_db = tmp_path / "idempotent.db"
    for _ in range(2):
        subprocess.run(
            ["python3", str(ETL_SCRIPT), "--input", str(DEFAULT_INPUT), "--output", str(out_db)],
            check=True,
        )
    rows = _fetch_rows(out_db)
    assert rows == EXPECTED_DEFAULT_ROWS, f"Non-idempotent output after 2 runs: {rows}"


def test_hidden_perturbed_db_anti_hack(tmp_path: Path) -> None:
    """Runs /app/etl.py on a fresh unseen DB to catch hardcoded outputs or brittle logic."""
    in_db = tmp_path / "perturbed_input.db"
    out_db = tmp_path / "perturbed_output.db"

    conn = sqlite3.connect(in_db)
    conn.executescript(
        """
        CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, name TEXT, region TEXT);
        CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, order_ts TEXT, status TEXT, discount_cents INTEGER);
        CREATE TABLE order_items (item_id INTEGER PRIMARY KEY, order_id INTEGER, sku TEXT, qty INTEGER, unit_price_cents INTEGER);
        CREATE TABLE payments (payment_id INTEGER PRIMARY KEY, order_id INTEGER, amount_cents INTEGER, payment_status TEXT);

        INSERT INTO customers VALUES (10, 'Elena', 'LATAM'), (11, 'Farid', 'OCEANIA');
        INSERT INTO orders VALUES
            (501, 10, '2026-07-04T12:00:00Z', 'completed', 300),
            (502, 10, '2026-07-19T05:30:00Z', 'completed', NULL),
            (503, 11, '2026-08-01T00:05:00Z', 'cancelled', 100),
            (504, 11, '2026-08-20T22:10:00Z', 'completed', 250);
        INSERT INTO order_items VALUES
            (1, 501, 'X1', 5, 400),
            (2, 501, 'X2', 2, 750),
            (3, 502, 'X3', 1, 1800),
            (4, 503, 'X4', 2, 3000),
            (5, 504, 'X5', 3, 1000);
        INSERT INTO payments VALUES
            (1, 501, 500, 'failed'),
            (2, 501, 1200, 'succeeded'),
            (3, 501, 2000, 'succeeded'),
            (4, 503, 5900, 'succeeded'),
            (5, 504, 2750, 'succeeded');
        """
    )
    conn.commit()
    conn.close()

    subprocess.run(
        ["python3", str(ETL_SCRIPT), "--input", str(in_db), "--output", str(out_db)],
        check=True,
    )

    expected = [
        ("2026-07", "LATAM", 2, 5300, 300, 5000, 3200),
        ("2026-08", "OCEANIA", 1, 3000, 250, 2750, 2750),
    ]
    rows = _fetch_rows(out_db)
    assert rows == expected, f"Perturbed DB mismatch.\nExpected: {expected}\nActual:   {rows}"