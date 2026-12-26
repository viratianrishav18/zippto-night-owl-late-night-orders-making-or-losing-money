"""Page 2: Night vs Day Analysis."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import (
    CITY_COLORS,
    PALETTE,
    FilterState,
    build_where_clause,
    page_header,
    query_df,
    style_plotly,
)


def render(f: FilterState) -> None:
    page_header(
        "Night vs Day Analysis",
        "Hourly demand profile, AOV, delivery speed vs SLA paradox, margins, and refund rates",
        f,
    )
    where = build_where_clause(f)

    hourly = query_df(f"""
        SELECT
            order_hour_ist AS hour,
            period_label,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            AVG(gmv) AS aov,
            AVG(contribution_margin) AS cm_per_order,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            AVG(delivered_minutes) AS avg_deliv_min,
            AVG(promised_minutes) AS avg_promised_min,
            100.0 * SUM(refund_amount) / NULLIF(SUM(gmv), 0) AS refund_rate_pct
        FROM fact_orders
        WHERE {where}
        GROUP BY order_hour_ist, period_label
        ORDER BY hour;
    """)

    if hourly.empty:
        st.warning("No orders match the current filters.")
        return

    period_summary = query_df(f"""
        SELECT
            period_label,
            COUNT(*) AS orders,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            AVG(delivered_minutes) AS delivered_min,
            AVG(promised_minutes) AS promised_min
        FROM fact_orders
        WHERE {where}
        GROUP BY period_label;
    """)
    period_summary = period_summary.set_index("period_label")
    if {"Night", "Day"}.issubset(set(period_summary.index)):
        night = period_summary.loc["Night"]
        day = period_summary.loc["Day"]
        slower = float(night["delivered_min"]) - float(day["delivered_min"])
        st.markdown(
            '<div class="insight-banner">'
            '<strong>SLA Paradox Exposed:</strong> '
            f'Night orders are <strong>{float(night["on_time_pct"]):.1f}% on-time</strong> vs '
            f'<strong>{float(day["on_time_pct"]):.1f}% for Day</strong>, '
            f'even though actual delivery is <strong>{abs(slower):.1f} minutes {"slower" if slower >= 0 else "faster"}</strong> '
            f'({float(night["delivered_min"]):.1f} vs {float(day["delivered_min"]):.1f} min). '
            f'The promised SLA is <strong>{float(night["promised_min"]):.1f} min at night</strong> vs '
            f'<strong>{float(day["promised_min"]):.1f} min in daytime</strong>.'
            '</div>',
            unsafe_allow_html=True,
        )

    colors = [PALETTE["night"] if p == "Night" else PALETTE["day"] for p in hourly["period_label"]]

    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<p class="section-heading">Orders by Hour (IST)</p>', unsafe_allow_html=True)
        fig = go.Figure(go.Bar(x=hourly["hour"], y=hourly["orders"], marker_color=colors, hovertemplate="Hour %{x}:00<br>Orders: %{y:,}<extra></extra>"))
        fig.update_layout(xaxis=dict(dtick=1, title="Hour of Day (IST)"), yaxis_title="Delivered Orders")
        st.plotly_chart(style_plotly(fig, height=320, legend_top=False), width="stretch")

    with c2:
        st.markdown('<p class="section-heading">Contribution Margin per Order by Hour (₹)</p>', unsafe_allow_html=True)
        cm_colors = [PALETTE["neg"] if v < 0 else PALETTE["pos"] for v in hourly["cm_per_order"]]
        fig2 = go.Figure(go.Bar(x=hourly["hour"], y=hourly["cm_per_order"], marker_color=cm_colors, hovertemplate="Hour %{x}:00<br>CM/Order: ₹%{y:+.2f}<extra></extra>"))
        fig2.add_hline(y=0, line_color="#64748B", line_width=1.2)
        fig2.update_layout(xaxis=dict(dtick=1, title="Hour of Day (IST)"), yaxis_title="CM / Order (₹)")
        st.plotly_chart(style_plotly(fig2, height=320, legend_top=False), width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        st.markdown('<p class="section-heading">On-Time % vs Actual &amp; Promised Minutes</p>', unsafe_allow_html=True)
        fig3 = go.Figure()
        fig3.add_trace(go.Bar(x=hourly["hour"], y=hourly["avg_deliv_min"], name="Avg Delivered (min)", marker_color=PALETTE["night_light"]))
        fig3.add_trace(go.Scatter(x=hourly["hour"], y=hourly["avg_promised_min"], name="Promised SLA (min)", mode="lines+markers", line=dict(color=PALETTE["warn"], width=2.5, dash="dash")))
        fig3.update_layout(xaxis=dict(dtick=1, title="Hour of Day (IST)"), yaxis_title="Minutes")
        st.plotly_chart(style_plotly(fig3, height=320), width="stretch")

    with c4:
        st.markdown('<p class="section-heading">AOV (₹) &amp; Refund Rate (%) by Hour</p>', unsafe_allow_html=True)
        fig4 = go.Figure()
        fig4.add_trace(go.Scatter(x=hourly["hour"], y=hourly["aov"], name="AOV (₹)", mode="lines+markers", line=dict(color=PALETTE["night"], width=2.2)))
        fig4.add_trace(go.Scatter(x=hourly["hour"], y=hourly["refund_rate_pct"], name="Refund Rate (%)", mode="lines+markers", yaxis="y2", line=dict(color=PALETTE["neg"], width=2.2)))
        fig4.update_layout(
            xaxis=dict(dtick=1, title="Hour of Day (IST)"),
            yaxis=dict(title="AOV (₹)"),
            yaxis2=dict(title="Refund Rate (%)", overlaying="y", side="right", showgrid=False),
        )
        st.plotly_chart(style_plotly(fig4, height=320), width="stretch")

    # City-level comparison table & refund chart
    city_period = query_df(f"""
        SELECT
            city,
            period_label,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(AVG(delivered_minutes), 2) AS avg_deliv_min,
            ROUND(100.0 * SUM(refund_amount) / NULLIF(SUM(gmv), 0), 2) AS refund_rate_pct,
            ROUND(AVG(contribution_margin), 2) AS cm_per_order
        FROM fact_orders
        WHERE {where}
        GROUP BY city, period_label
        ORDER BY city, period_label DESC;
    """)
    st.markdown('<p class="section-heading">City × Period Operational Breakdown</p>', unsafe_allow_html=True)
    st.dataframe(city_period, width="stretch", hide_index=True)
