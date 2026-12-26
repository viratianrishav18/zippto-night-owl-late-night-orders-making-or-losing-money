"""Exact CFO decision scenario modeling grounded in control-arm unit economics."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"
OUT_JSON = ROOT / "reports" / "cfo_scenarios.json"


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # Observed baseline (mixed 50/50 experiment) vs control-arm (Rs 25 fee) per city
    ctrl_city = con.execute("""
        WITH all_city AS (
            SELECT
                city,
                COUNT(*) AS actual_orders,
                SUM(net_revenue - rider_cost_inr - packaging_cost_inr) AS actual_var_cm
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY city
        ),
        ctrl AS (
            SELECT
                city,
                COUNT(*) AS ctrl_orders,
                AVG(net_revenue - rider_cost_inr - packaging_cost_inr) AS ctrl_var_cm_per_order,
                AVG(net_revenue_refund_adj - rider_cost_inr - packaging_cost_inr) AS ctrl_var_cm_refadj_per_order,
                AVG(gmv) AS ctrl_aov,
                AVG(delivery_fee) AS ctrl_fee,
                AVG(discount) AS ctrl_discount
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE AND experiment_group = 'control'
            GROUP BY city
        ),
        store_cnt AS (
            SELECT
                city,
                COUNT(DISTINCT store_id) AS current_stores,
                COUNT(*) AS current_store_nights,
                SUM(night_store_cost_inr) AS current_fixed_cost
            FROM fact_store_operating_costs
            GROUP BY city
        ),
        total_assign AS (
            SELECT
                c.city,
                COUNT(*) AS all_users,
                SUM(CASE WHEN e.experiment_group = 'control' THEN 1 ELSE 0 END) AS ctrl_users
            FROM fact_experiment_assignments e
            JOIN dim_customers c ON e.customer_id = c.customer_id
            GROUP BY c.city
        )
        SELECT
            a.city,
            s.current_stores,
            s.current_store_nights,
            s.current_fixed_cost,
            a.actual_orders,
            ROUND(a.actual_var_cm, 2) AS actual_var_cm,
            ROUND(a.actual_var_cm - s.current_fixed_cost, 2) AS actual_full_cm,
            c.ctrl_orders,
            ta.all_users,
            ta.ctrl_users,
            ROUND(c.ctrl_orders::DOUBLE * ta.all_users / ta.ctrl_users, 0) AS projected_ctrl_orders_all_users,
            ROUND(c.ctrl_var_cm_per_order, 2) AS ctrl_var_cm_per_order,
            ROUND(c.ctrl_var_cm_refadj_per_order, 2) AS ctrl_var_cm_refadj_per_order,
            ROUND(2300.0 / c.ctrl_var_cm_per_order, 2) AS breakeven_orders_at_25_fee
        FROM all_city a
        JOIN ctrl c ON a.city = c.city
        JOIN store_cnt s ON a.city = s.city
        JOIN total_assign ta ON a.city = ta.city
        ORDER BY a.city;
    """).df()

    # Check Week 16 steady-state orders (where free-delivery lift = 0%)
    w16_city = con.execute("""
        SELECT
            city,
            COUNT(*) AS w16_orders,
            COUNT(*) * 8 AS w16_annualized_8wk_orders,
            ROUND(COUNT(*)::DOUBLE / 28.0, 2) AS w16_orders_per_store_night_4stores
        FROM fact_orders
        WHERE post_launch_week = 8 AND is_night = TRUE
        GROUP BY city
        ORDER BY city;
    """).df()

    con.close()

    df = ctrl_city.merge(w16_city, on="city")
    # Scenario 1: End free delivery everywhere (keep 4 stores/city, control-rate volume = projected_ctrl_orders_all_users)
    df["s1_orders_per_sn"] = (df["projected_ctrl_orders_all_users"] / df["current_store_nights"]).round(2)
    df["s1_full_cm_8wk"] = (df["projected_ctrl_orders_all_users"] * df["ctrl_var_cm_per_order"] - df["current_fixed_cost"]).round(2)
    df["s1_cm_per_order"] = (df["s1_full_cm_8wk"] / df["projected_ctrl_orders_all_users"]).round(2)

    # Scenario 2: End free delivery + consolidate Gurugram & Hyderabad from 4 -> 2 stores (keep Bengaluru & Mumbai at 4)
    # Note: conservative 100% demand retention assumption is explicitly flagged as sensitivity (we also compute 85% retention!)
    df["s2_stores"] = df["city"].map({"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2})
    df["s2_fixed_cost"] = df["s2_stores"] * 56 * 2300.0
    df["s2_full_cm_8wk_100ret"] = (df["projected_ctrl_orders_all_users"] * df["ctrl_var_cm_per_order"] - df["s2_fixed_cost"]).round(2)
    df["s2_full_cm_8wk_85ret"] = (
        df["projected_ctrl_orders_all_users"]
        * df["city"].map({"Bengaluru": 1.0, "Mumbai": 1.0, "Gurugram": 0.85, "Hyderabad": 0.85})
        * df["ctrl_var_cm_per_order"]
        - df["s2_fixed_cost"]
    ).round(2)

    # Scenario 3: Operate Bengaluru & Mumbai only (4 stores each), pause Gurugram & Hyderabad
    df["s3_full_cm_8wk"] = df.apply(lambda r: r["s1_full_cm_8wk"] if r["city"] in ("Bengaluru", "Mumbai") else 0.0, axis=1)

    # Also compute sensitivity on W16-level volume for Scenario 1 & 2 (no novelty tailwind)
    df["s1_w16_full_cm_8wk"] = (df["w16_annualized_8wk_orders"] * df["ctrl_var_cm_per_order"] - df["current_fixed_cost"]).round(2)
    df["s2_w16_full_cm_8wk_100ret"] = (df["w16_annualized_8wk_orders"] * df["ctrl_var_cm_per_order"] - df["s2_fixed_cost"]).round(2)

    totals = {
        "status_quo_8wk_cm_inr": round(float(df["actual_full_cm"].sum()), 2),
        "s1_end_free_delivery_4stores_8wk_cm_inr": round(float(df["s1_full_cm_8wk"].sum()), 2),
        "s2_end_free_delivery_consolidate_100pct_ret_8wk_cm_inr": round(float(df["s2_full_cm_8wk_100ret"].sum()), 2),
        "s2_end_free_delivery_consolidate_85pct_ret_8wk_cm_inr": round(float(df["s2_full_cm_8wk_85ret"].sum()), 2),
        "s3_bengaluru_mumbai_only_8wk_cm_inr": round(float(df["s3_full_cm_8wk"].sum()), 2),
        "s1_w16_steady_state_8wk_cm_inr": round(float(df["s1_w16_full_cm_8wk"].sum()), 2),
        "s2_w16_steady_state_8wk_cm_inr": round(float(df["s2_w16_full_cm_8wk_100ret"].sum()), 2),
    }

    OUT_JSON.write_text(json.dumps({"by_city": df.to_dict(orient="records"), "totals": totals}, indent=2), encoding="utf-8")
    print("=== CFO SCENARIO TABLE (8-WEEK EQUIVALENT, INR) ===")
    print(df[["city", "actual_full_cm", "ctrl_var_cm_per_order", "breakeven_orders_at_25_fee", "s1_orders_per_sn", "s1_full_cm_8wk", "s2_stores", "s2_full_cm_8wk_100ret", "s2_full_cm_8wk_85ret", "s1_w16_full_cm_8wk", "s2_w16_full_cm_8wk_100ret"]].to_string(index=False))
    print("\n=== PORTFOLIO TOTALS (8-WEEK INR) ===")
    for k, v in totals.items():
        print(f"  {k}: ₹{v:+,.2f}")


if __name__ == "__main__":
    main()
