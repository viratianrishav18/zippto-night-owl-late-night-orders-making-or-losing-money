"""Run all 12 official business questions via DuckDB SQL and export reports."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"
AUDIT_PATH = ROOT / "data" / "processed" / "cleaning_audit.json"
SQL_OUT = ROOT / "sql" / "business_questions" / "all_12_questions.sql"
JSON_OUT = ROOT / "reports" / "business_questions.json"
MD_OUT = ROOT / "reports" / "business_questions.md"


QUERIES: list[dict] = [
    {
        "num": 1,
        "question": "How many delivered orders are there after cleaning (all 16 weeks)?",
        "sql": """SELECT COUNT(*) AS delivered_orders
FROM fact_orders;""",
    },
    {
        "num": 2,
        "question": "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
        "sql": """SELECT
    RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv - refund_amount), 2) AS net_gmv_inr
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY city
ORDER BY net_gmv_inr DESC;""",
    },
    {
        "num": 3,
        "question": "What share of orders since launch are night orders (%)?",
        "sql": """SELECT
    COUNT(*) AS total_orders_post_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM fact_orders
WHERE is_post_launch = TRUE;""",
    },
    {
        "num": 4,
        "question": "What is the average order value (GMV) of night orders and of day orders since launch?",
        "sql": """SELECT
    period_label,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv_inr,
    ROUND(MEDIAN(gmv), 2) AS median_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_inr
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY period_label
ORDER BY period_label DESC;""",
    },
    {
        "num": 5,
        "question": "What is the on-time % (delivered within promised minutes) for night and for day orders since launch?",
        "sql": """SELECT
    period_label,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY period_label
ORDER BY period_label DESC;""",
    },
    {
        "num": 6,
        "question": "What is the contribution margin per order for night and for day orders since launch (including store-nights with no orders)?",
        "sql": """WITH period_stats AS (
    SELECT
        period_label,
        COUNT(*) AS orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_inr) AS rider_cost,
        SUM(packaging_cost_inr) AS packaging_cost,
        SUM(night_store_cost_allocated_inr) AS night_store_cost_orders,
        SUM(net_revenue_refund_adj) AS net_revenue_refund_adj,
        SUM(net_revenue_full_refund) AS net_revenue_full_refund
    FROM fact_orders
    WHERE is_post_launch = TRUE
    GROUP BY period_label
),
store_fixed AS (
    SELECT SUM(night_store_cost_inr) AS total_fixed_night_store_cost
    FROM fact_store_operating_costs
)
SELECT
    p.period_label,
    p.orders,
    ROUND(p.net_revenue / p.orders, 2) AS net_rev_per_order,
    ROUND(p.rider_cost / p.orders, 2) AS rider_cost_per_order,
    ROUND(p.packaging_cost / p.orders, 2) AS pkg_cost_per_order,
    ROUND(CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost / p.orders ELSE 0.0 END, 2) AS store_cost_per_order,
    ROUND((p.net_revenue - p.rider_cost - p.packaging_cost - CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost ELSE 0.0 END) / p.orders, 2) AS cm_per_order_inr,
    ROUND((p.net_revenue_refund_adj - p.rider_cost - p.packaging_cost - CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost ELSE 0.0 END) / p.orders, 2) AS cm_per_order_refund_adj_inr,
    ROUND((p.net_revenue_full_refund - p.rider_cost - p.packaging_cost - CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost ELSE 0.0 END) / p.orders, 2) AS cm_per_order_full_refund_inr
FROM period_stats p
CROSS JOIN store_fixed s
ORDER BY p.period_label DESC;""",
    },
    {
        "num": 7,
        "question": "Which city has the most negative contribution margin per night order?",
        "sql": """WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_inr) AS rider_cost,
        SUM(packaging_cost_inr) AS packaging_cost,
        SUM(net_revenue_refund_adj) AS net_revenue_refund_adj
    FROM fact_orders
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY city
),
city_store_costs AS (
    SELECT
        city,
        SUM(night_store_cost_inr) AS total_night_store_cost,
        COUNT(*) AS total_store_nights,
        SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_nights
    FROM fact_store_operating_costs
    GROUP BY city
)
SELECT
    c.city,
    c.night_orders,
    s.total_store_nights,
    s.zero_order_nights,
    ROUND(c.net_revenue / c.night_orders, 2) AS net_rev_per_order,
    ROUND(c.rider_cost / c.night_orders, 2) AS rider_cost_per_order,
    ROUND(s.total_night_store_cost / c.night_orders, 2) AS store_cost_per_order,
    ROUND((c.net_revenue - c.rider_cost - c.packaging_cost - s.total_night_store_cost) / c.night_orders, 2) AS cm_per_night_order_inr,
    ROUND((c.net_revenue_refund_adj - c.rider_cost - c.packaging_cost - s.total_night_store_cost) / c.night_orders, 2) AS cm_per_night_order_refund_adj_inr,
    ROUND(c.net_revenue - c.rider_cost - c.packaging_cost - s.total_night_store_cost, 2) AS total_night_cm_inr
FROM city_orders c
JOIN city_store_costs s ON c.city = s.city
ORDER BY cm_per_night_order_inr ASC;""",
    },
    {
        "num": 8,
        "question": "What is the night repeat rate (of customers with >=1 night order since launch, % placing >=2)?",
        "sql": """WITH user_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM fact_orders
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 2) AS avg_night_orders_per_night_customer
FROM user_night_orders;""",
    },
    {
        "num": 9,
        "question": "What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?",
        "sql": """SELECT
    period_label,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END), 2) AS refunded_order_pct,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_gmv_pct
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY period_label
ORDER BY period_label DESC;""",
    },
    {
        "num": 10,
        "question": "How many duplicate order rows did you remove?",
        "sql": """SELECT
    COUNT(*) AS duplicate_order_id_rows_removed,
    SUM(CASE WHEN NOT is_test_order THEN 1 ELSE 0 END) AS non_test_duplicates,
    SUM(CASE WHEN is_test_order THEN 1 ELSE 0 END) AS test_duplicates,
    SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_duplicates,
    SUM(CASE WHEN status = 'REFUNDED' THEN 1 ELSE 0 END) AS refund_duplicates,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_duplicates
FROM audit_removed_duplicates;""",
    },
    {
        "num": 11,
        "question": "How many raw rows have timestamps stamped in UTC?",
        "sql": """SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) AS utc_stamped_raw_rows,
    SUM(CASE WHEN NOT is_utc_raw THEN 1 ELSE 0 END) AS ist_stamped_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders_staged;""",
    },
    {
        "num": 12,
        "question": "Experiment: how many night orders per assigned user did free_delivery and control place since launch, and what is the % lift?",
        "sql": """WITH user_outcomes AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM fact_experiment_assignments e
    LEFT JOIN fact_orders o
      ON e.customer_id = o.customer_id
     AND o.is_post_launch = TRUE
     AND o.is_night = TRUE
    GROUP BY e.customer_id, e.experiment_group
),
arm_summary AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS ordering_users,
        SUM(night_orders)::DOUBLE / COUNT(*) AS night_orders_per_user
    FROM user_outcomes
    GROUP BY experiment_group
)
SELECT
    a.experiment_group,
    a.assigned_users,
    a.total_night_orders,
    a.ordering_users,
    ROUND(a.night_orders_per_user, 4) AS night_orders_per_assigned_user,
    ROUND(100.0 * a.ordering_users / a.assigned_users, 2) AS night_conversion_pct,
    CASE
        WHEN a.experiment_group = 'free_delivery'
        THEN ROUND(100.0 * (a.night_orders_per_user / (SELECT night_orders_per_user FROM arm_summary WHERE experiment_group = 'control') - 1.0), 2)
        ELSE 0.0
    END AS lift_vs_control_pct
FROM arm_summary a
ORDER BY a.experiment_group DESC;""",
    },
]


def main() -> None:
    SQL_OUT.parent.mkdir(parents=True, exist_ok=True)
    MD_OUT.parent.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB_PATH), read_only=True)
    results = []
    sql_parts = ["-- Zippto Night Owl Analytics: All 12 Official Business Questions\n-- Engine: DuckDB\n"]

    for q in QUERIES:
        df = con.execute(q["sql"]).df()
        records = df.to_dict(orient="records")
        results.append(
            {
                "num": q["num"],
                "question": q["question"],
                "sql": q["sql"],
                "columns": list(df.columns),
                "rows": records,
            }
        )
        sql_parts.append(f"\n-- Q{q['num']}: {q['question']}\n{q['sql']}\n")
        print(f"\n=== Q{q['num']}: {q['question']} ===")
        print(df.to_string(index=False))

    con.close()

    SQL_OUT.write_text("\n".join(sql_parts), encoding="utf-8")
    JSON_OUT.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")

    # Also build clean summary markdown (interpretations grounded strictly in query outputs)
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    q1 = results[0]["rows"][0]["delivered_orders"]
    q2_rows = results[1]["rows"]
    q3 = results[2]["rows"][0]
    q4_map = {r["period_label"]: r for r in results[3]["rows"]}
    q5_map = {r["period_label"]: r for r in results[4]["rows"]}
    q6_map = {r["period_label"]: r for r in results[5]["rows"]}
    q7_rows = results[6]["rows"]
    q8 = results[7]["rows"][0]
    q9_map = {r["period_label"]: r for r in results[8]["rows"]}
    q10 = results[9]["rows"][0]
    q11 = results[10]["rows"][0]
    q12_map = {r["experiment_group"]: r for r in results[11]["rows"]}

    interp = {
        1: f"**{q1:,}** clean delivered orders across all 16 weeks (2026-08-03 to 2026-11-22 IST), down from {audit['clean_reconciliation']['raw_rows']:,} raw rows after removing {audit['duplicate_audit']['duplicate_order_id_rows_removed_total']:,} duplicates, {audit['test_order_audit']['unique_test_orders_removed_after_dedup']:,} test orders, {audit['refund_audit']['unique_refund_rows_clean']:,} linked refund rows, and {audit['clean_reconciliation']['minus_cancelled_orders']:,} cancelled orders.",
        2: "Ranked by post-launch net GMV (GMV minus linked refunds): " + ", ".join([f"#{r['city_rank']} {r['city']} (₹{r['net_gmv_inr']:,.2f})" for r in q2_rows]) + ".",
        3: f"**{q3['night_order_share_pct']:.2f}%** ({q3['night_orders']:,} of {q3['total_orders_post_launch']:,} post-launch delivered orders) were placed between 00:00 and 03:59 IST.",
        4: f"Night AOV is **₹{q4_map['Night']['avg_gmv_inr']:.2f}** vs Day AOV **₹{q4_map['Day']['avg_gmv_inr']:.2f}** (Night is ₹{q4_map['Night']['avg_gmv_inr'] - q4_map['Day']['avg_gmv_inr']:+.2f} per order).",
        5: f"Night on-time % is **{q5_map['Night']['on_time_pct']:.2f}%** (avg {q5_map['Night']['avg_delivered_min']:.2f} min vs {q5_map['Night']['avg_promised_min']:.2f} min promised) vs Day **{q5_map['Day']['on_time_pct']:.2f}%** (avg {q5_map['Day']['avg_delivered_min']:.2f} min vs {q5_map['Day']['avg_promised_min']:.2f} min promised).",
        6: f"Under the exact `cost_sheet.json` formula (`0.22*(GMV - discount) + delivery_fee - rider - packaging - night_store`), Night CM/order is **₹{q6_map['Night']['cm_per_order_inr']:+.2f}** vs Day **₹{q6_map['Day']['cm_per_order_inr']:+.2f}**. Sensitivity (refund-adjusted 22% margin loss): Night ₹{q6_map['Night']['cm_per_order_refund_adj_inr']:+.2f} vs Day ₹{q6_map['Day']['cm_per_order_refund_adj_inr']:+.2f}. All {audit['store_night_audit']['total_possible_store_nights']} store-nights (₹{audit['store_night_audit']['total_night_store_cost_inr']:,.0f}) are included; 0 zero-order nights occurred.",
        7: f"**{q7_rows[0]['city']}** has the most negative contribution margin per night order at **₹{q7_rows[0]['cm_per_night_order_inr']:+.2f}** (₹{q7_rows[0]['total_night_cm_inr']:,.2f} total night CM across {q7_rows[0]['night_orders']:,} orders).",
        8: f"**{q8['night_repeat_rate_pct']:.2f}%** ({q8['repeat_night_customers']:,} of {q8['night_customers']:,} night customers placed 2+ night orders since launch; mean {q8['avg_night_orders_per_night_customer']:.2f} night orders/customer).",
        9: f"Night refund rate (refunded GMV / GMV) is **{q9_map['Night']['refund_rate_gmv_pct']:.2f}%** ({q9_map['Night']['refunded_order_pct']:.2f}% of orders) vs Day **{q9_map['Day']['refund_rate_gmv_pct']:.2f}%** ({q9_map['Day']['refunded_order_pct']:.2f}% of orders).",
        10: f"**{q10['duplicate_order_id_rows_removed']:,}** duplicate `order_id` rows removed ({q10['delivered_duplicates']:,} DELIVERED, {q10['refund_duplicates']:,} REFUNDED, {q10['cancelled_duplicates']:,} CANCELLED; {q10['non_test_duplicates']:,} non-test + {q10['test_duplicates']:,} test). All duplicate pairs shared identical IST timestamps (0.0s diff).",
        11: f"**{q11['utc_stamped_raw_rows']:,}** raw rows ({q11['utc_share_pct']:.2f}%) were stamped in UTC (`source_system = 'legacy_pos'`, trailing `Z`). All converted to IST (`+05:30`).",
        12: f"`free_delivery`: **{q12_map['free_delivery']['night_orders_per_assigned_user']:.4f}** night orders/assigned user ({q12_map['free_delivery']['total_night_orders']:,} / {q12_map['free_delivery']['assigned_users']:,}) vs `control`: **{q12_map['control']['night_orders_per_assigned_user']:.4f}** ({q12_map['control']['total_night_orders']:,} / {q12_map['control']['assigned_users']:,}). Lift = **+{q12_map['free_delivery']['lift_vs_control_pct']:.2f}%**.",
    }

    md_lines = [
        "# Zippto Night Owl — Answers to All 12 Business Questions",
        "",
        "All queries executed directly against `data/processed/zippto.duckdb` using canonical cleaned definitions:",
        "- **Night:** 00:00–03:59 IST (`order_hour_ist IN (0,1,2,3)`). Everything else is **Day**.",
        "- **Since launch:** `created_at_ist >= 2026-09-28 00:00:00 IST` (Weeks 9–16, 56 days).",
        "- **Primary population:** Cleaned, deduplicated, non-test `DELIVERED` orders.",
        "- **Refunds:** Separate `-R` negative rows linked to original delivered orders by `base_order_id`.",
        "- **Costs:** `cost_sheet.json` (`22%` gross margin on `GMV - discount`, `₹7` packaging, `₹2,300` per night-enabled store per night) and `cost_rider_by_hour.csv`.",
        "",
        "## Summary Answer Table",
        "",
        "| # | Business Question | Final Numerical Answer |",
        "|---|---|---|",
        f"| 1 | Delivered orders after cleaning (all 16 weeks) | **{q1:,}** |",
        "| 2 | Net GMV by city since launch (ranked) | " + " · ".join([f"{r['city_rank']}. {r['city']}: ₹{r['net_gmv_inr']:,.2f}" for r in q2_rows]) + " |",
        f"| 3 | Share of orders since launch that are night (%) | **{q3['night_order_share_pct']:.2f}%** ({q3['night_orders']:,} / {q3['total_orders_post_launch']:,}) |",
        f"| 4 | Average order value (GMV): Night vs Day | Night: **₹{q4_map['Night']['avg_gmv_inr']:.2f}** · Day: **₹{q4_map['Day']['avg_gmv_inr']:.2f}** |",
        f"| 5 | On-time delivery %: Night vs Day | Night: **{q5_map['Night']['on_time_pct']:.2f}%** · Day: **{q5_map['Day']['on_time_pct']:.2f}%** |",
        f"| 6 | Contribution margin / order: Night vs Day | Night: **₹{q6_map['Night']['cm_per_order_inr']:+.2f}** · Day: **₹{q6_map['Day']['cm_per_order_inr']:+.2f}** |",
        f"| 7 | City with most negative CM / night order | **{q7_rows[0]['city']}** (**₹{q7_rows[0]['cm_per_night_order_inr']:+.2f}**) |",
        f"| 8 | Night repeat rate (2+ night orders) | **{q8['night_repeat_rate_pct']:.2f}%** |",
        f"| 9 | Refund rate (refunded GMV / GMV): Night vs Day | Night: **{q9_map['Night']['refund_rate_gmv_pct']:.2f}%** · Day: **{q9_map['Day']['refund_rate_gmv_pct']:.2f}%** |",
        f"| 10 | Duplicate order rows removed | **{q10['duplicate_order_id_rows_removed']:,}** |",
        f"| 11 | Raw rows with UTC timestamps | **{q11['utc_stamped_raw_rows']:,}** ({q11['utc_share_pct']:.2f}%) |",
        f"| 12 | Experiment night orders/user & lift | Free delivery: **{q12_map['free_delivery']['night_orders_per_assigned_user']:.4f}** · Control: **{q12_map['control']['night_orders_per_assigned_user']:.4f}** · Lift: **+{q12_map['free_delivery']['lift_vs_control_pct']:.2f}%** |",
        "",
        "---",
        "",
        "## Detailed Answers, SQL Queries & Interpretations",
        "",
    ]

    for r in results:
        num = r["num"]
        md_lines.append(f"### Q{num}. {r['question']}")
        md_lines.append("")
        md_lines.append(f"**Interpretation:** {interp[num]}")
        md_lines.append("")
        md_lines.append("```sql")
        md_lines.append(r["sql"])
        md_lines.append("```")
        md_lines.append("")
        # Markdown result table
        cols = r["columns"]
        md_lines.append("| " + " | ".join(cols) + " |")
        md_lines.append("| " + " | ".join(["---"] * len(cols)) + " |")
        for row in r["rows"]:
            vals = []
            for c in cols:
                v = row[c]
                if isinstance(v, float):
                    vals.append(f"{v:,.4f}" if abs(v) < 10 and "user" in c else f"{v:,.2f}")
                elif isinstance(v, int):
                    vals.append(f"{v:,}")
                else:
                    vals.append(str(v))
            md_lines.append("| " + " | ".join(vals) + " |")
        md_lines.append("")

    MD_OUT.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"\nSaved {SQL_OUT}, {JSON_OUT}, and {MD_OUT}")


if __name__ == "__main__":
    main()
