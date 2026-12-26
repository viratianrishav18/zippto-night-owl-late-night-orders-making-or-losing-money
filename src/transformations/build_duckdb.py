"""Build the DuckDB analytical star schema from processed Parquet files."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "extracted"
STAGING_DIR = ROOT / "data" / "staging"
PROCESSED_DIR = ROOT / "data" / "processed"
DB_PATH = PROCESSED_DIR / "zippto.duckdb"
SQL_MARTS_DIR = ROOT / "sql" / "marts"


def _p(path: Path) -> str:
    return path.resolve().as_posix()


def build_database() -> None:
    SQL_MARTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(RAW_DIR / "cost_sheet.json", encoding="utf-8") as f:
        cs = json.load(f)

    gm_rate = float(cs["gross_margin_on_goods"])
    pkg_cost = float(cs["packaging_cost_per_order"])
    store_night_cost = float(cs["night_store_cost_per_store_per_night_inr"])

    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))

    # Load base tables from Parquet
    con.execute(f"CREATE TABLE raw_orders_staged AS SELECT * FROM read_parquet('{_p(STAGING_DIR / 'orders_staged.parquet')}');")
    con.execute(f"CREATE TABLE dim_customers AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'customers.parquet')}');")
    con.execute(f"CREATE TABLE dim_stores AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'stores.parquet')}');")
    con.execute(f"CREATE TABLE dim_riders AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'riders.parquet')}');")
    con.execute(f"CREATE TABLE fact_experiment_assignments AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'experiment_assignment.parquet')}');")
    con.execute(f"CREATE TABLE dim_rider_cost_by_hour AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'cost_rider_by_hour.parquet')}');")
    con.execute(f"CREATE TABLE fact_refunds AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'refunds_clean.parquet')}');")
    con.execute(f"CREATE TABLE fact_orders_all_clean AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'orders_all_clean.parquet')}');")
    con.execute(f"CREATE TABLE audit_removed_duplicates AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'removed_duplicates.parquet')}');")
    con.execute(f"CREATE TABLE audit_removed_test_orders AS SELECT * FROM read_parquet('{_p(PROCESSED_DIR / 'removed_test_orders.parquet')}');")

    # Calendar dimension across full 16-week span (2026-08-03 to 2026-11-22)
    con.execute("""
        CREATE TABLE dim_calendar AS
        SELECT
            CAST(d AS DATE) AS order_date,
            STRFTIME(d, '%A') AS day_of_week,
            ISODOW(d) AS iso_dow,
            ISODOW(d) >= 6 AS is_weekend,
            CAST(FLOOR(DATE_DIFF('day', DATE '2026-08-03', CAST(d AS DATE)) / 7) + 1 AS INTEGER) AS week_num,
            CAST(d AS DATE) >= DATE '2026-09-28' AS is_post_launch,
            CASE
                WHEN CAST(d AS DATE) >= DATE '2026-09-28'
                THEN CAST(FLOOR(DATE_DIFF('day', DATE '2026-09-28', CAST(d AS DATE)) / 7) + 1 AS INTEGER)
                ELSE NULL
            END AS post_launch_week
        FROM generate_series(DATE '2026-08-03', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d);
    """)

    # Store-night fixed operating cost grid (explicit CROSS JOIN including zero-order store-nights)
    con.execute(f"""
        CREATE TABLE fact_store_operating_costs AS
        WITH store_night_grid AS (
            SELECT
                c.order_date,
                c.week_num,
                c.post_launch_week,
                s.store_id,
                s.city,
                {store_night_cost}::DOUBLE AS night_store_cost_inr
            FROM dim_calendar c
            CROSS JOIN dim_stores s
            WHERE c.is_post_launch = TRUE
              AND s.night_enabled = TRUE
        ),
        night_order_counts AS (
            SELECT
                CAST(order_date_ist AS DATE) AS order_date,
                store_id,
                COUNT(*)::BIGINT AS night_delivered_orders
            FROM read_parquet('{_p(PROCESSED_DIR / 'orders_delivered.parquet')}')
            WHERE is_post_launch = TRUE
              AND is_night = TRUE
            GROUP BY 1, 2
        )
        SELECT
            g.order_date,
            g.week_num,
            g.post_launch_week,
            g.store_id,
            g.city,
            g.night_store_cost_inr,
            COALESCE(n.night_delivered_orders, 0)::BIGINT AS night_delivered_orders,
            CASE WHEN COALESCE(n.night_delivered_orders, 0) = 0 THEN TRUE ELSE FALSE END AS is_zero_order_store_night,
            CASE
                WHEN COALESCE(n.night_delivered_orders, 0) > 0
                THEN g.night_store_cost_inr / n.night_delivered_orders
                ELSE NULL
            END AS allocated_cost_per_order_inr
        FROM store_night_grid g
        LEFT JOIN night_order_counts n
          ON g.order_date = n.order_date AND g.store_id = n.store_id;
    """)

    # Per-order cost table (for all delivered orders)
    con.execute(f"""
        CREATE TABLE fact_order_costs AS
        SELECT
            o.order_id,
            CAST(o.order_date_ist AS DATE) AS order_date,
            o.store_id,
            o.is_post_launch,
            o.is_night,
            o.rider_cost_per_order::DOUBLE AS rider_cost_inr,
            {pkg_cost}::DOUBLE AS packaging_cost_inr,
            CASE
                WHEN o.is_post_launch = TRUE AND o.is_night = TRUE
                THEN COALESCE(sc.allocated_cost_per_order_inr, 0.0)
                ELSE 0.0
            END AS night_store_cost_allocated_inr
        FROM read_parquet('{_p(PROCESSED_DIR / 'orders_delivered.parquet')}') o
        LEFT JOIN fact_store_operating_costs sc
          ON CAST(o.order_date_ist AS DATE) = sc.order_date
         AND o.store_id = sc.store_id;
    """)

    # Primary analytical fact table: cleaned delivered orders with exact unit economics
    con.execute(f"""
        CREATE TABLE fact_orders AS
        SELECT
            o.order_id,
            o.customer_id,
            o.store_id,
            o.rider_id,
            o.city,
            o.night_enabled,
            o.experiment_group,
            CAST(o.assigned_at AS DATE) AS assigned_at,
            o.created_at_ist,
            CAST(o.order_date_ist AS DATE) AS order_date,
            o.order_hour_ist,
            o.hour_band,
            o.day_of_week,
            o.day_of_week_num,
            o.is_weekend,
            o.week_num,
            o.is_post_launch,
            o.post_launch_week,
            o.is_night,
            o.period_label,
            o.source_system,
            o.is_utc_raw,
            o.status,
            o.gmv::DOUBLE AS gmv,
            o.discount::DOUBLE AS discount,
            o.delivery_fee::DOUBLE AS delivery_fee,
            COALESCE(o.promo_code, 'NONE') AS promo_code,
            o.promised_minutes::INTEGER AS promised_minutes,
            o.delivered_minutes::DOUBLE AS delivered_minutes,
            (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
            o.is_refunded,
            o.refund_count,
            o.refund_amount::DOUBLE AS refund_amount,
            o.net_gmv::DOUBLE AS net_gmv,
            -- Exact cost_sheet.json formula: Net revenue = 22% of (GMV - discount) + delivery fee
            ({gm_rate} * (o.gmv - o.discount) + o.delivery_fee)::DOUBLE AS net_revenue,
            -- Sensitivity 1: gross margin lost on refunded GMV
            ({gm_rate} * (o.gmv - o.refund_amount - o.discount) + o.delivery_fee)::DOUBLE AS net_revenue_refund_adj,
            -- Sensitivity 2: full refund deducted from net revenue (worst-case Zippto absorbs refund)
            ({gm_rate} * (o.gmv - o.discount) + o.delivery_fee - o.refund_amount)::DOUBLE AS net_revenue_full_refund,
            c.rider_cost_inr,
            c.packaging_cost_inr,
            c.night_store_cost_allocated_inr,
            (c.rider_cost_inr + c.packaging_cost_inr + c.night_store_cost_allocated_inr)::DOUBLE AS total_variable_and_store_cost,
            (({gm_rate} * (o.gmv - o.discount) + o.delivery_fee) - c.rider_cost_inr - c.packaging_cost_inr - c.night_store_cost_allocated_inr)::DOUBLE AS contribution_margin,
            (({gm_rate} * (o.gmv - o.refund_amount - o.discount) + o.delivery_fee) - c.rider_cost_inr - c.packaging_cost_inr - c.night_store_cost_allocated_inr)::DOUBLE AS contribution_margin_refund_adj,
            (({gm_rate} * (o.gmv - o.discount) + o.delivery_fee - o.refund_amount) - c.rider_cost_inr - c.packaging_cost_inr - c.night_store_cost_allocated_inr)::DOUBLE AS contribution_margin_full_refund
        FROM read_parquet('{_p(PROCESSED_DIR / 'orders_delivered.parquet')}') o
        INNER JOIN fact_order_costs c
          ON o.order_id = c.order_id;
    """)

    # Reusable analytical views
    con.execute("""
        CREATE VIEW vw_post_launch_orders AS
        SELECT * FROM fact_orders WHERE is_post_launch = TRUE;
    """)

    con.execute("""
        CREATE VIEW vw_unit_economics_summary AS
        SELECT
            period_label,
            city,
            hour_band,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            SUM(refund_amount) AS refunds,
            SUM(net_gmv) AS net_gmv,
            SUM(discount) AS discounts,
            SUM(delivery_fee) AS delivery_fees,
            SUM(net_revenue) AS net_revenue,
            SUM(rider_cost_inr) AS rider_cost,
            SUM(packaging_cost_inr) AS packaging_cost,
            SUM(night_store_cost_allocated_inr) AS night_store_cost,
            SUM(contribution_margin) AS contribution_margin,
            AVG(gmv) AS aov,
            AVG(net_revenue) AS net_revenue_per_order,
            AVG(contribution_margin) AS cm_per_order,
            AVG(contribution_margin_refund_adj) AS cm_per_order_refund_adj,
            AVG(contribution_margin_full_refund) AS cm_per_order_full_refund,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_amount) / NULLIF(SUM(gmv), 0) AS refund_rate_pct
        FROM fact_orders
        WHERE is_post_launch = TRUE
        GROUP BY 1, 2, 3;
    """)

    # Write SQL schema reference copy
    mart_sql_doc = """-- Reusable DuckDB analytical mart views (canonical metric definitions)
-- Built automatically by src/transformations/build_duckdb.py

-- Primary fact table: fact_orders (cleaned, deduplicated, non-test DELIVERED orders)
-- Fixed night store cost table: fact_store_operating_costs (896 store-nights = 16 stores x 56 post-launch nights)
-- Revenue formula (per cost_sheet.json):
--   net_revenue = 0.22 * (gmv - discount) + delivery_fee
-- Contribution margin formula:
--   contribution_margin = net_revenue - rider_cost_inr - packaging_cost_inr - night_store_cost_allocated_inr
-- Sensitivity columns:
--   contribution_margin_refund_adj: 0.22 * (gmv - refund_amount - discount) + delivery_fee - costs
--   contribution_margin_full_refund: 0.22 * (gmv - discount) + delivery_fee - refund_amount - costs
"""
    (SQL_MARTS_DIR / "mart_definitions.sql").write_text(mart_sql_doc, encoding="utf-8")

    # Sanity verification printout
    summary = [
        (t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
        for (t,) in con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main' AND table_type='BASE TABLE' ORDER BY table_name").fetchall()
    ]
    print(f"Built {DB_PATH} successfully:")
    for t, cnt in summary:
        print(f"  {t}: {cnt:,} rows")

    # Cross-check night store cost sum matches total fixed cost
    tot_fixed = con.execute("SELECT SUM(night_store_cost_inr) FROM fact_store_operating_costs").fetchone()[0]
    tot_alloc = con.execute("SELECT SUM(night_store_cost_allocated_inr) FROM fact_orders").fetchone()[0]
    print(f"Store-night cost reconciliation: fixed={tot_fixed:,.2f}, allocated={tot_alloc:,.2f}, diff={tot_fixed - tot_alloc:,.4f}")
    con.close()


if __name__ == "__main__":
    build_database()
