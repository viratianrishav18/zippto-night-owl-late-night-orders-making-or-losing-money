"""Unit-economics and 12-business-question reconciliation tests."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"
BQ_JSON = ROOT / "reports" / "business_questions.json"


def test_store_night_cost_grid_and_reconciliation():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    store_nights, total_fixed, total_allocated = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM fact_store_operating_costs),
            (SELECT SUM(night_store_cost_inr) FROM fact_store_operating_costs),
            (SELECT SUM(night_store_cost_allocated_inr) FROM fact_orders);
    """).fetchone()
    con.close()
    assert store_nights == 16 * 56 == 896
    assert abs(total_fixed - 896 * 2300.0) < 0.01
    assert abs(total_fixed - total_allocated) < 0.01


def test_net_revenue_and_margin_identity():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    max_rev_err, max_cm_err = con.execute("""
        SELECT
            MAX(ABS(net_revenue - (0.22 * (gmv - discount) + delivery_fee))),
            MAX(ABS(contribution_margin - (net_revenue - rider_cost_inr - packaging_cost_inr - night_store_cost_allocated_inr)))
        FROM fact_orders;
    """).fetchone()
    con.close()
    assert max_rev_err < 1e-6
    assert max_cm_err < 1e-6


def test_all_12_business_questions_present_and_consistent():
    data = json.loads(BQ_JSON.read_text(encoding="utf-8"))
    assert len(data) == 12
    assert [q["num"] for q in data] == list(range(1, 13))
    # Verify Q1 matches DuckDB
    con = duckdb.connect(str(DB_PATH), read_only=True)
    db_cnt = con.execute("SELECT COUNT(*) FROM fact_orders").fetchone()[0]
    con.close()
    assert data[0]["rows"][0]["delivered_orders"] == db_cnt
