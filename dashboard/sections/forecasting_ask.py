"""Page 7: 4-Week Night Demand Forecasting & Safe Predefined 'Ask the Data' Explorer."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import (
    PALETTE,
    FilterState,
    kpi_card,
    load_json_report,
    load_parquet,
    page_header,
    query_df,
    style_plotly,
)

SAFE_QUESTIONS = [
    {
        "label": "Top store-nights by night order volume",
        "definition": "Post-launch delivered night orders per store-night with fixed cost allocated (₹2,300/night).",
        "sql": """SELECT order_date, store_id, city, night_delivered_orders,
       ROUND(allocated_cost_per_order_inr, 2) AS store_cost_per_order_inr
FROM fact_store_operating_costs
ORDER BY night_delivered_orders DESC
LIMIT 12;""",
    },
    {
        "label": "Lowest-volume store-nights (highest fixed cost burden)",
        "definition": "Bottom 12 store-nights showing how thin order density inflates fixed ₹2,300 store cost per order.",
        "sql": """SELECT order_date, store_id, city, night_delivered_orders,
       ROUND(allocated_cost_per_order_inr, 2) AS store_cost_per_order_inr
FROM fact_store_operating_costs
ORDER BY night_delivered_orders ASC
LIMIT 12;""",
    },
    {
        "label": "Promo code usage & discount drag (post-launch)",
        "definition": "Delivered orders grouped by Night/Day and promo_code showing average GMV, discount, and CM/order.",
        "sql": """SELECT period_label, promo_code, COUNT(*) AS orders,
       ROUND(AVG(gmv), 2) AS aov_inr,
       ROUND(AVG(discount), 2) AS avg_discount_inr,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order_inr
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY period_label, promo_code
ORDER BY period_label DESC, orders DESC;""",
    },
    {
        "label": "Weekend vs Weekday night demand & profitability",
        "definition": "Post-launch delivered night orders split by weekend (Sat–Sun) vs weekday (Mon–Fri).",
        "sql": """SELECT CASE WHEN is_weekend THEN 'Weekend' ELSE 'Weekday' END AS day_type,
       COUNT(*) AS orders,
       ROUND(AVG(gmv), 2) AS aov_inr,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order_inr,
       ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM fact_orders
WHERE is_post_launch = TRUE AND is_night = TRUE
GROUP BY 1;""",
    },
    {
        "label": "Cancellation rate: Night vs Day (post-launch)",
        "definition": "Share of unique non-test orders with status CANCELLED (uses fact_orders_all_clean).",
        "sql": """SELECT period_label,
       COUNT(*) AS total_orders,
       SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
       ROUND(100.0 * AVG(CASE WHEN status = 'CANCELLED' THEN 1.0 ELSE 0.0 END), 2) AS cancel_rate_pct
FROM fact_orders_all_clean
WHERE is_post_launch = TRUE
GROUP BY period_label
ORDER BY period_label DESC;""",
    },
]


def render(f: FilterState) -> None:
    page_header(
        "Forecasting & Ask the Data",
        "4-week night demand forecast (time-series CV validated) and safe read-only SQL explorer",
        f,
    )
    st.caption(
        "The 4-week forecast and model validation use the full W9–W16 post-launch population. "
        "The predefined Ask the Data explorer is live and read-only."
    )
    bonus = load_json_report("bonus_analytics.json")
    fv = bonus["forecast_validation"]
    fc_df = load_parquet("night_demand_forecast.parquet")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Best Model (W15–W16 CV)", "Holt-Winters", "Damped add., s=7 days")
    with c2:
        kpi_card("Validation RMSE / MAPE", f"{fv['models'][0]['rmse']:.1f} orders", f"MAPE {fv['models'][0]['mape_pct']:.2f}%", value_tone="pos")
    with c3:
        kpi_card("4-Week Forecast Total", f"{int(fv['forecast_total_28d_orders']):,}", "2026-11-23 → 2026-12-20", value_tone="night")
    with c4:
        kpi_card("Avg Forecast / Night", f"{fv['forecast_avg_daily_orders']:.1f}", f"vs last 14d actual {fv['actual_last_14d_avg']:.1f}")

    st.markdown('<p class="section-heading">Daily Night Demand: Actuals, Validation Fit &amp; 4-Week Forecast</p>', unsafe_allow_html=True)
    hist = fc_df[fc_df["record_type"] == "Actual"]
    fut = fc_df[fc_df["record_type"] == "Forecast"]
    val = hist[hist["val_pred"].notna()]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hist["order_date"], y=hist["night_orders"], name="Actual Night Orders", mode="lines", line=dict(color=PALETTE["night"], width=2.2)))
    fig.add_trace(go.Scatter(x=val["order_date"], y=val["val_pred"], name="Validation Fit (W15–W16)", mode="lines", line=dict(color=PALETTE["warn"], width=2, dash="dot")))
    fig.add_trace(go.Scatter(x=fut["order_date"], y=fut["ci_high"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=fut["order_date"], y=fut["ci_low"], mode="lines", line=dict(width=0),
        fill="tonexty", fillcolor="rgba(13, 148, 136, 0.16)", name="95% Prediction Interval",
    ))
    fig.add_trace(go.Scatter(x=fut["order_date"], y=fut["forecast"], name="4-Week Forecast", mode="lines", line=dict(color=PALETTE["day"], width=2.4)))
    fig.update_layout(yaxis_title="Night Delivered Orders / Day")
    st.plotly_chart(style_plotly(fig, height=360), width="stretch")

    st.markdown('<p class="section-heading">Time-Based Model Comparison (Train W9–W14 → Validate W15–W16)</p>', unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(fv["models"]), width="stretch", hide_index=True)

    # Safe predefined-query "Ask the Data" explorer
    st.markdown("---")
    st.markdown('<p class="section-heading">Ask the Data (Safe Predefined Analytical Queries)</p>', unsafe_allow_html=True)
    st.markdown('<p class="section-caption">Select a verified read-only question — displays the exact metric definition, DuckDB SQL query, and live result.</p>', unsafe_allow_html=True)

    choice_label = st.selectbox("Choose a business question", [q["label"] for q in SAFE_QUESTIONS])
    selected = next(q for q in SAFE_QUESTIONS if q["label"] == choice_label)
    st.markdown(f"**Metric definition:** {selected['definition']}")
    with st.expander("View exact DuckDB SQL query", expanded=True):
        st.code(selected["sql"], language="sql")
    res_df = query_df(selected["sql"])
    st.dataframe(res_df, width="stretch", hide_index=True)

    # Official 12 questions quick viewer
    with st.expander("Official 12 Business Questions Summary Table", expanded=False):
        bqs = load_json_report("business_questions.json")
        summary_rows = []
        for q in bqs:
            summary_rows.append({"#": f"Q{q['num']}", "Question": q["question"], "Rows Returned": len(q["rows"]), "Preview": str(q["rows"][0])[:120]})
        st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)
