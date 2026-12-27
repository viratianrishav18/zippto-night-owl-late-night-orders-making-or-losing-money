"""Page 1: Executive Overview."""

from __future__ import annotations

import plotly.graph_objects as go
import pandas as pd
from plotly.subplots import make_subplots
import streamlit as st

from dashboard.components.data_loader import (
    CITY_COLORS,
    PALETTE,
    FilterState,
    build_where_clause,
    fmt_inr,
    kpi_card,
    page_header,
    query_df,
    style_plotly,
)


def render(f: FilterState) -> None:
    page_header(
        "Executive Overview",
        "Zippto Night Owl performance, profitability, and experiment summary across filtered slices",
        f,
    )
    where = build_where_clause(f)

    kpi_df = query_df(f"""
        SELECT
            COUNT(*) AS orders,
            COALESCE(SUM(gmv), 0) AS gmv,
            COALESCE(SUM(net_gmv), 0) AS net_gmv,
            COALESCE(AVG(gmv), 0) AS aov,
            COALESCE(SUM(contribution_margin), 0) AS cm_total,
            COALESCE(AVG(contribution_margin), 0) AS cm_per_order,
            100.0 * COALESCE(AVG(CASE WHEN is_night THEN 1.0 ELSE 0.0 END), 0) AS night_share_pct,
            100.0 * COALESCE(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 0) AS on_time_pct,
            100.0 * COALESCE(SUM(refund_amount), 0) / NULLIF(SUM(gmv), 0) AS refund_rate_pct
        FROM fact_orders
        WHERE {where};
    """).iloc[0]

    if int(kpi_df["orders"]) == 0:
        st.warning("No delivered orders match the selected filters. Adjust city, week, hour band, or period filters.")
        return

    rep_df = query_df(f"""
        WITH u AS (
            SELECT customer_id, COUNT(*) AS n
            FROM fact_orders
            WHERE {where} AND is_night = TRUE
            GROUP BY customer_id
        )
        SELECT COUNT(*) AS night_custs,
               100.0 * COALESCE(AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END), 0) AS night_repeat_pct
        FROM u;
    """).iloc[0]

    # Keep the executive KPI grid at four cards per row for readable values.
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Delivered Orders", f"{int(kpi_df['orders']):,}", "Cleaned non-test")
    with c2:
        kpi_card("Net GMV", fmt_inr(kpi_df["net_gmv"], compact=True), f"Gross {fmt_inr(kpi_df['gmv'], compact=True)} · AOV {fmt_inr(kpi_df['aov'])}")
    with c3:
        tone = "pos" if kpi_df["cm_total"] >= 0 else "neg"
        kpi_card("Contribution Margin", fmt_inr(kpi_df["cm_total"], compact=True), f"{fmt_inr(kpi_df['cm_per_order'])}/order", value_tone=tone, delta_tone=tone)
    with c4:
        kpi_card("Night Order Share", f"{kpi_df['night_share_pct']:.2f}%", "00:00–03:59 IST", value_tone="night")

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
    d1, d2, d3, d4 = st.columns(4)
    with d1:
        rep_val = f"{rep_df['night_repeat_pct']:.2f}%" if int(rep_df["night_custs"]) > 0 else "—"
        rep_sub = f"{int(rep_df['night_custs']):,} night customers" if int(rep_df["night_custs"]) > 0 else "No night orders in slice"
        kpi_card("Night Repeat Rate", rep_val, rep_sub)
    with d2:
        kpi_card("On-Time Delivery %", f"{kpi_df['on_time_pct']:.2f}%", "Night SLA 15m vs Day 10m")
    with d3:
        cm_po_tone = "pos" if kpi_df["cm_per_order"] >= 0 else "neg"
        kpi_card("CM / Order", fmt_inr(kpi_df["cm_per_order"]), "After rider, pkg & store cost", value_tone=cm_po_tone)
    with d4:
        kpi_card("Refund Rate (GMV)", f"{kpi_df['refund_rate_pct']:.2f}%", "Linked -R refund rows")

    snapshot = pd.DataFrame(
        [
            ("Delivered orders", int(kpi_df["orders"])),
            ("Gross GMV (INR)", round(float(kpi_df["gmv"]), 2)),
            ("Net GMV (INR)", round(float(kpi_df["net_gmv"]), 2)),
            ("Contribution margin (INR)", round(float(kpi_df["cm_total"]), 2)),
            ("Contribution margin / order (INR)", round(float(kpi_df["cm_per_order"]), 2)),
            ("Night order share (%)", round(float(kpi_df["night_share_pct"]), 2)),
            ("Night repeat rate (%)", round(float(rep_df["night_repeat_pct"]), 2)),
            ("On-time delivery (%)", round(float(kpi_df["on_time_pct"]), 2)),
            ("Refund rate (%)", round(float(kpi_df["refund_rate_pct"]), 2)),
        ],
        columns=["Metric", "Value"],
    )
    snapshot.insert(0, "Date range", f"{f.date_start} to {f.date_end}")
    snapshot.insert(1, "Cities", ", ".join(f.cities) if f.cities else "None")
    snapshot.insert(2, "Week range", f"W{f.week_min}–W{f.week_max}")
    snapshot.insert(3, "Period", f.period)
    snapshot.insert(4, "Experiment group", f.exp_group)
    st.download_button(
        "Export executive snapshot",
        data=snapshot.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"zippto-executive-snapshot-{f.date_start}-to-{f.date_end}.csv",
        mime="text/csv",
        icon=":material/download:",
        type="secondary",
        width="content",
        key="export_executive_snapshot",
    )

    # Executive recommendation callout
    night_summary = query_df(f"""
        SELECT
            COUNT(*) AS night_orders,
            SUM(contribution_margin) AS night_cm,
            AVG(contribution_margin) AS night_cm_per_order
        FROM fact_orders
        WHERE {where} AND is_night = TRUE;
    """).iloc[0]
    night_orders = int(night_summary["night_orders"]) if pd.notna(night_summary["night_orders"]) else 0
    night_cm = float(night_summary["night_cm"]) if pd.notna(night_summary["night_cm"]) else 0.0
    night_cm_po = float(night_summary["night_cm_per_order"]) if pd.notna(night_summary["night_cm_per_order"]) else 0.0
    if night_orders:
        tone = "pos" if night_cm >= 0 else "warn"
        outcome = "positive" if night_cm >= 0 else "negative"
        st.markdown(
            f'<div class="insight-banner {tone}">'
            '<strong>CFO Readout — Filtered Night Portfolio:</strong> '
            f'The current filter produced <strong>{night_orders:,} night orders</strong> with '
            f'<strong>{fmt_inr(night_cm, compact=True)}</strong> total contribution margin '
            f'({fmt_inr(night_cm_po)}/order), a {outcome} result. '
            'Use Unit Economics for store-consolidation scenarios and Experiment Analysis for the causal fee-effect readout.'
            '</div>',
            unsafe_allow_html=True,
        )

    # Night vs Day comparison table + weekly trend
    left, right = st.columns([1.35, 1])

    with left:
        st.markdown('<p class="section-heading">Weekly Delivered Orders & Contribution Margin</p>', unsafe_allow_html=True)
        st.markdown('<p class="section-caption">Stacked Night vs Day volume with total weekly contribution margin line</p>', unsafe_allow_html=True)
        wk_df = query_df(f"""
            SELECT
                week_num,
                SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
                SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
                SUM(contribution_margin) AS cm_total
            FROM fact_orders
            WHERE {where}
            GROUP BY week_num
            ORDER BY week_num;
        """)
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(
            go.Bar(x=[f"W{w}" for w in wk_df["week_num"]], y=wk_df["day_orders"], name="Day Orders", marker_color=PALETTE["day"]),
            secondary_y=False,
        )
        fig.add_trace(
            go.Bar(x=[f"W{w}" for w in wk_df["week_num"]], y=wk_df["night_orders"], name="Night Orders", marker_color=PALETTE["night"]),
            secondary_y=False,
        )
        fig.add_trace(
            go.Scatter(
                x=[f"W{w}" for w in wk_df["week_num"]],
                y=wk_df["cm_total"] / 1e5,
                name="Total CM (₹ Lakhs)",
                mode="lines+markers",
                line=dict(color=PALETTE["slate"], width=2.5),
            ),
            secondary_y=True,
        )
        fig.update_layout(barmode="stack")
        fig.update_yaxes(title_text="Orders", secondary_y=False)
        fig.update_yaxes(title_text="CM (₹ Lakhs)", secondary_y=True, showgrid=False)
        st.plotly_chart(style_plotly(fig, height=340), width="stretch")

    with right:
        st.markdown('<p class="section-heading">City Net GMV &amp; Contribution Margin</p>', unsafe_allow_html=True)
        st.markdown('<p class="section-caption">Contribution margin per order split by period across cities</p>', unsafe_allow_html=True)
        city_df = query_df(f"""
            SELECT
                city,
                period_label,
                COUNT(*) AS orders,
                SUM(net_gmv) AS net_gmv,
                AVG(contribution_margin) AS cm_per_order
            FROM fact_orders
            WHERE {where}
            GROUP BY city, period_label
            ORDER BY city, period_label;
        """)
        fig2 = go.Figure()
        for per, col in [("Day", PALETTE["day"]), ("Night", PALETTE["night"])]:
            sub = city_df[city_df["period_label"] == per]
            if len(sub) > 0:
                fig2.add_trace(
                    go.Bar(
                        x=sub["city"],
                        y=sub["cm_per_order"],
                        name=f"{per} CM/Order",
                        marker_color=col,
                        text=[f"₹{v:+.1f}" for v in sub["cm_per_order"]],
                        textposition="outside",
                    )
                )
        fig2.add_hline(y=0, line_color="#94A3B8", line_width=1.2)
        fig2.update_layout(barmode="group", yaxis_title="CM per Order (₹)")
        st.plotly_chart(style_plotly(fig2, height=340), width="stretch")

    # Compact Period Comparison table
    st.markdown('<p class="section-heading">Night vs Day Snapshot (Filtered Slice)</p>', unsafe_allow_html=True)
    snap_df = query_df(f"""
        SELECT
            period_label AS "Period",
            COUNT(*) AS "Orders",
            ROUND(SUM(gmv), 0) AS "Gross GMV (₹)",
            ROUND(SUM(net_gmv), 0) AS "Net GMV (₹)",
            ROUND(AVG(gmv), 2) AS "AOV (₹)",
            ROUND(AVG(net_revenue), 2) AS "Net Rev / Order (₹)",
            ROUND(AVG(contribution_margin), 2) AS "CM / Order (₹)",
            ROUND(SUM(contribution_margin), 0) AS "Total CM (₹)",
            ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS "On-Time %",
            ROUND(AVG(delivered_minutes), 2) AS "Avg Delivery (min)",
            ROUND(100.0 * SUM(refund_amount) / NULLIF(SUM(gmv), 0), 2) AS "Refund Rate %"
        FROM fact_orders
        WHERE {where}
        GROUP BY period_label
        ORDER BY period_label DESC;
    """)
    st.dataframe(snap_df, width="stretch", hide_index=True)
