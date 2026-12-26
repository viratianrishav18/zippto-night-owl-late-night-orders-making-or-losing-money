"""Automated tests for Zippto data cleaning and reconciliation invariants."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
DB_PATH = PROCESSED / "zippto.duckdb"
AUDIT_PATH = PROCESSED / "cleaning_audit.json"


def test_raw_to_clean_row_reconciliation():
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    rec = audit["clean_reconciliation"]
    assert rec["raw_rows"] == 340249
    assert rec["raw_rows"] - rec["minus_duplicate_order_id_rows"] == rec["after_dedup_unique_ids"]
    assert rec["after_dedup_unique_ids"] - rec["minus_test_order_ids"] == rec["after_test_removal_non_test_ids"]
    assert rec["after_test_removal_non_test_ids"] - rec["minus_refund_rows_linked"] == rec["non_test_unique_orders_excl_refunds"]
    assert rec["non_test_unique_orders_excl_refunds"] - rec["minus_cancelled_orders"] == rec["clean_delivered_orders_all_weeks"]
    assert rec["clean_delivered_pre_launch"] + rec["clean_delivered_post_launch"] == rec["clean_delivered_orders_all_weeks"]
    assert rec["clean_delivered_post_launch_day"] + rec["clean_delivered_post_launch_night"] == rec["clean_delivered_post_launch"]


def test_no_duplicates_or_test_orders_in_fact_orders():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    total, distinct_ids, bad_cust, bad_status, bad_disc = con.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT order_id),
            SUM(CASE WHEN customer_id = 'C_TEST_QA' THEN 1 ELSE 0 END),
            SUM(CASE WHEN status != 'DELIVERED' THEN 1 ELSE 0 END),
            SUM(CASE WHEN discount > gmv THEN 1 ELSE 0 END)
        FROM fact_orders;
    """).fetchone()
    con.close()
    assert total == distinct_ids == 316981
    assert bad_cust == 0
    assert bad_status == 0
    assert bad_disc == 0


def test_timestamps_and_utc_audit():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    utc_raw, min_ist, max_ist, pre_night = con.execute("""
        SELECT
            (SELECT SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) FROM raw_orders_staged),
            (SELECT MIN(created_at_ist) FROM fact_orders),
            (SELECT MAX(created_at_ist) FROM fact_orders),
            (SELECT COUNT(*) FROM fact_orders WHERE NOT is_post_launch AND is_night);
    """).fetchone()
    con.close()
    assert utc_raw == 102224
    assert str(min_ist).startswith("2026-08-03")
    assert str(max_ist).startswith("2026-11-22")
    assert pre_night == 0


def test_city_normalization_exact_match():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    cities, store_mismatch, cust_mismatch = con.execute("""
        SELECT
            COUNT(DISTINCT o.city),
            SUM(CASE WHEN o.city != s.city THEN 1 ELSE 0 END),
            SUM(CASE WHEN o.city != c.city THEN 1 ELSE 0 END)
        FROM fact_orders o
        JOIN dim_stores s ON o.store_id = s.store_id
        JOIN dim_customers c ON o.customer_id = c.customer_id;
    """).fetchone()
    con.close()
    assert cities == 4
    assert store_mismatch == 0
    assert cust_mismatch == 0
