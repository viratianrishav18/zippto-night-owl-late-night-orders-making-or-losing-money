"""Deep unit economics & break-even analysis saved for reports, notebooks, and dashboard."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"
OUT_JSON = ROOT / "reports" / "unit_economics_summary.json"
OUT_STORE_NIGHT = ROOT / "data" / "processed" / "store_night_economics.parquet"


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)

    by_period = con.execute("""
        SELECT
            period_label,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            SUM(refund_amount) AS refunds,
            SUM(discount) AS discounts,
            SUM(delivery_fee) AS delivery_fees,
            SUM(net_revenue) AS net_revenue,
            SUM(rider_cost_inr) AS rider_cost,
            SUM(packaging_cost_inr) AS packaging_cost,
            SUM(night_store_cost_allocated_inr) AS night_store_cost,
            SUM(net_revenue - rider_cost_inr - packaging_cost_inr) AS variable_cm,
            SUM(contribution_margin) AS full_cm,
            AVG(gmv) AS aov,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(rider_cost_inr) AS rider_cost_per_order,
            AVG(packaging_cost_inr) AS pkg_cost_per_order,
            AVG(night_store_cost_allocated_inr) AS store_cost_per_order,
            AVG(net_revenue - rider_cost_inr - packaging_cost_inr) AS variable_cm_per_order,
            AVG(contribution_margin) AS full_cm_per_order,
            AVG(contribution_margin_refund_adj) AS full_cm_refund_adj_per_order,
            AVG(contribution_margin_full_refund) AS full_cm_worst_case_per_order
        FROM fact_orders
        WHERE is_post_launch = TRUE
        GROUP BY period_label
        ORDER BY period_label DESC;
    """).df()

    by_city_night = con.execute("""
        WITH sn AS (
            SELECT
                city,
                COUNT(*) AS store_nights,
                COUNT(DISTINCT store_id) AS night_stores,
                SUM(night_store_cost_inr) AS fixed_store_cost,
                SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_nights
            FROM fact_store_operating_costs
            GROUP BY city
        ),
        o AS (
            SELECT
                city,
                COUNT(*) AS orders,
                SUM(gmv) AS gmv,
                SUM(discount) AS discounts,
                SUM(delivery_fee) AS delivery_fees,
                SUM(refund_amount) AS refunds,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost_inr) AS rider_cost,
                SUM(packaging_cost_inr) AS packaging_cost,
                AVG(net_revenue - rider_cost_inr - packaging_cost_inr) AS var_cm_per_order,
                AVG(net_revenue - rider_cost_inr - packaging_cost_inr) AS _vcm
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY city
        )
        SELECT
            o.city,
            o.orders,
            sn.night_stores,
            sn.store_nights,
            sn.zero_order_nights,
            ROUND(o.orders::DOUBLE / sn.store_nights, 2) AS orders_per_store_night,
            ROUND(2300.0 / o._vcm, 2) AS breakeven_orders_per_store_night,
            ROUND(o.gmv, 2) AS gmv,
            ROUND(o.net_revenue, 2) AS net_revenue,
            ROUND(o.net_revenue - o.rider_cost - o.packaging_cost, 2) AS total_variable_cm,
            ROUND(sn.fixed_store_cost, 2) AS fixed_store_cost,
            ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - sn.fixed_store_cost, 2) AS total_full_cm,
            ROUND(o.var_cm_per_order, 2) AS var_cm_per_order,
            ROUND(sn.fixed_store_cost / o.orders, 2) AS store_cost_per_order,
            ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - sn.fixed_store_cost) / o.orders, 2) AS full_cm_per_order,
            ROUND(100.0 * o.refunds / o.gmv, 2) AS refund_rate_pct
        FROM o
        JOIN sn ON o.city = sn.city
        ORDER BY full_cm_per_order DESC;
    """).df()

    # Store-night profitability & consolidation scenarios
    store_night_df = con.execute("""
        WITH o AS (
            SELECT
                order_date,
                store_id,
                COUNT(*) AS orders,
                SUM(gmv) AS gmv,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost_inr) AS rider_cost,
                SUM(packaging_cost_inr) AS packaging_cost,
                SUM(net_revenue - rider_cost_inr - packaging_cost_inr) AS var_cm
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY order_date, store_id
        )
        SELECT
            s.order_date,
            s.week_num,
            s.post_launch_week,
            s.store_id,
            s.city,
            s.night_store_cost_inr,
            s.is_zero_order_store_night,
            COALESCE(o.orders, 0) AS orders,
            COALESCE(o.gmv, 0.0) AS gmv,
            COALESCE(o.net_revenue, 0.0) AS net_revenue,
            COALESCE(o.rider_cost, 0.0) AS rider_cost,
            COALESCE(o.packaging_cost, 0.0) AS packaging_cost,
            COALESCE(o.var_cm, 0.0) AS var_cm,
            COALESCE(o.var_cm, 0.0) - s.night_store_cost_inr AS full_cm
        FROM fact_store_operating_costs s
        LEFT JOIN o ON s.order_date = o.order_date AND s.store_id = o.store_id;
    """).df()
    store_night_df.to_parquet(OUT_STORE_NIGHT, index=False)

    # Night by hour & arm
    by_hour_post = con.execute("""
        SELECT
            order_hour_ist,
            period_label,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
            ROUND(AVG(rider_cost_inr), 2) AS rider_cost_per_order,
            ROUND(AVG(night_store_cost_allocated_inr), 2) AS store_cost_per_order,
            ROUND(AVG(net_revenue - rider_cost_inr - packaging_cost_inr), 2) AS var_cm_per_order,
            ROUND(AVG(contribution_margin), 2) AS full_cm_per_order,
            ROUND(SUM(contribution_margin), 2) AS total_full_cm,
            ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
        FROM fact_orders
        WHERE is_post_launch = TRUE
        GROUP BY order_hour_ist, period_label
        ORDER BY order_hour_ist;
    """).df()

    by_arm_city = con.execute("""
        WITH o AS (
            SELECT
                city,
                experiment_group,
                COUNT(*) AS orders,
                AVG(gmv) AS aov,
                AVG(delivery_fee) AS avg_fee,
                AVG(discount) AS avg_discount,
                AVG(net_revenue - rider_cost_inr - packaging_cost_inr) AS var_cm_per_order,
                SUM(net_revenue - rider_cost_inr - packaging_cost_inr) AS total_var_cm
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY city, experiment_group
        )
        SELECT * FROM o ORDER BY city, experiment_group;
    """).df()

    con.close()

    summary = {
        "by_period": by_period.to_dict(orient="records"),
        "by_city_night": by_city_night.to_dict(orient="records"),
        "by_hour_post": by_hour_post.to_dict(orient="records"),
        "by_arm_city": by_arm_city.to_dict(orient="records"),
        "store_night_profitable_pct": round(100.0 * (store_night_df["full_cm"] > 0).mean(), 2),
        "store_night_stats": store_night_df.groupby("city").agg(
            nights=("store_id", "count"),
            avg_orders=("orders", "mean"),
            pct_profitable_nights=("full_cm", lambda s: round(100.0 * (s > 0).mean(), 2)),
            total_full_cm=("full_cm", "sum"),
        ).reset_index().to_dict(orient="records"),
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")

    print("=== BY PERIOD (POST-LAUNCH) ===")
    print(by_period[["period_label", "orders", "aov", "net_rev_per_order", "rider_cost_per_order", "pkg_cost_per_order", "store_cost_per_order", "variable_cm_per_order", "full_cm_per_order", "full_cm"]].to_string(index=False))
    print("\n=== BY CITY (NIGHT, POST-LAUNCH) ===")
    print(by_city_night[["city", "orders", "orders_per_store_night", "breakeven_orders_per_store_night", "var_cm_per_order", "store_cost_per_order", "full_cm_per_order", "total_full_cm"]].to_string(index=False))
    print("\n=== NIGHT BY HOUR (0-3 IST) ===")
    print(by_hour_post[by_hour_post["period_label"] == "Night"].to_string(index=False))
    print(f"\nProfitable store-nights overall: {summary['store_night_profitable_pct']}%")
    print(pd.DataFrame(summary["store_night_stats"]).to_string(index=False))


if __name__ == "__main__":
    main()
