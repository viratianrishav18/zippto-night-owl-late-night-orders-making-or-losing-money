"""Data quality & referential integrity tests against DuckDB."""

from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"


def test_referential_integrity():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    miss_cust, miss_store, miss_rider, miss_exp = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM fact_orders WHERE customer_id NOT IN (SELECT customer_id FROM dim_customers)),
            (SELECT COUNT(*) FROM fact_orders WHERE store_id NOT IN (SELECT store_id FROM dim_stores)),
            (SELECT COUNT(*) FROM fact_orders WHERE rider_id NOT IN (SELECT rider_id FROM dim_riders)),
            (SELECT COUNT(*) FROM fact_orders WHERE customer_id NOT IN (SELECT customer_id FROM fact_experiment_assignments));
    """).fetchone()
    con.close()
    assert miss_cust == 0
    assert miss_store == 0
    assert miss_rider == 0
    assert miss_exp == 0


def test_refund_reconciliation():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    unmatched, sum_ref_tbl, sum_fact_tbl = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM fact_refunds WHERE base_order_id NOT IN (SELECT order_id FROM fact_orders)),
            (SELECT ROUND(SUM(refund_amount), 2) FROM fact_refunds),
            (SELECT ROUND(SUM(refund_amount), 2) FROM fact_orders);
    """).fetchone()
    con.close()
    assert unmatched == 0
    assert abs(sum_ref_tbl - sum_fact_tbl) < 0.01


def test_night_orders_only_in_night_enabled_stores():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    bad_night_store = con.execute("""
        SELECT COUNT(*)
        FROM fact_orders
        WHERE is_night = TRUE AND night_enabled = FALSE;
    """).fetchone()[0]
    con.close()
    assert bad_night_store == 0


def test_night_classification_boundary():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    bad_night_flag = con.execute("""
        SELECT COUNT(*)
        FROM fact_orders
        WHERE (is_night = TRUE AND order_hour_ist NOT IN (0, 1, 2, 3))
           OR (is_night = FALSE AND order_hour_ist IN (0, 1, 2, 3));
    """).fetchone()[0]
    con.close()
    assert bad_night_flag == 0
