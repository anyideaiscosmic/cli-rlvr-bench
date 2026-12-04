Fix the ETL script at `/app/etl.py` and run it against `/app/data/raw_orders.db` to produce `/app/output/analytics.db`.

The source SQLite database `/app/data/raw_orders.db` contains four tables: `customers`, `orders`, `order_items`, and `payments`. Currently, `/app/etl.py` produces corrupted revenue aggregates and duplicates rows when re-run.

Requirements:
1. `/app/etl.py` must accept `--input <path>` (default `/app/data/raw_orders.db`) and `--output <path>` (default `/app/output/analytics.db`), and must work on any SQLite database matching the source schema.
2. Output a SQLite table named `monthly_region_revenue` in the target `--output` database with exact columns:
   - `month` (`TEXT`, formatted `YYYY-MM` from `orders.order_ts`)
   - `region` (`TEXT`, from `customers.region`)
   - `completed_orders` (`INTEGER`, count of distinct orders with `status = 'completed'`)
   - `gross_cents` (`INTEGER`, sum of `qty * unit_price_cents` across all `order_items` for those completed orders)
   - `discount_cents` (`INTEGER`, sum of `orders.discount_cents` counted once per completed order, treating `NULL` as `0`)
   - `net_revenue_cents` (`INTEGER`, equal to `gross_cents - discount_cents`)
   - `collected_payment_cents` (`INTEGER`, sum of `payments.amount_cents` where `payment_status = 'succeeded'` for those completed orders, counted once per payment and defaulting to `0` when an order has no succeeded payments)
3. Exclude all orders whose `status` is not `'completed'`, and omit `(month, region)` groups with zero completed orders.
4. Ensure `/app/etl.py` is idempotent: re-running it against the same `--output` database must replace `monthly_region_revenue` cleanly without duplicating rows.
5. Before finishing, run `/app/etl.py` with its default paths so `/app/output/analytics.db` contains the corrected table.