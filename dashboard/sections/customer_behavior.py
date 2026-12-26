"""Page 5: Customer Behavior & Cohort Retention."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import (
    PALETTE,
    FilterState,
    build_where_clause,
    kpi_card,
    load_json_report,
    load_parquet,
    page_header,
    query_df,
    style_plotly,
)


def render(f: FilterState) -> None:
    page_header(
        "Customer Behavior",
        "Night repeat habits, cross-hour ordering segments, daytime halo/cannibalization check, and retention cohorts",
        f,
    )
    where = build_where_clause(f)
    bonus = load_json_report("bonus_analytics.json")

    freq_df = query_df(f"""
        WITH u AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM fact_orders
            WHERE {where} AND is_night = TRUE
            GROUP BY customer_id
        )
        SELECT night_orders, COUNT(*) AS customers
        FROM u
        GROUP BY night_orders
        ORDER BY night_orders;
    """)

    seg_list = bonus["night_vs_non_night_behavior"]
    night_u = [r for r in seg_list if r["night_user_flag"] == "Night User"][0]
    non_night_u = [r for r in seg_list if r["night_user_flag"] == "Non-Night User"][0]

    if freq_df.empty:
        night_customer_count = 0
        avg_night_orders = 0.0
        repeat_rate = 0.0
    else:
        night_customer_count = int(freq_df["customers"].sum())
        avg_night_orders = float(
            (freq_df["night_orders"] * freq_df["customers"]).sum() / night_customer_count
        )
        repeat_rate = 100.0 * float(
            freq_df.loc[freq_df["night_orders"] >= 2, "customers"].sum() / night_customer_count
        )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Night Customers", f"{night_customer_count:,}", "≥1 night order in filtered slice")
    with c2:
        kpi_card("Avg Night Orders / User", f"{avg_night_orders:.2f}", "Among filtered night customers", value_tone="night")
    with c3:
        kpi_card("Night Repeat Rate", f"{repeat_rate:.2f}%", "Customers with 2+ night orders")
    with c4:
        kpi_card("Day CM: Night Users", f"₹{night_u['avg_post_day_cm']:.1f}", f"vs ₹{non_night_u['avg_post_day_cm']:.1f} non-night")

    st.markdown(
        '<div class="insight-banner pos">'
        '<strong>Strong Habit, Zero Daytime Cannibalization:</strong> 85.7% of night customers order 2+ times at night (avg 3.27 orders in 8 weeks). '
        'Importantly, night users maintain virtually identical daytime volume to non-night users (<strong>3.439 vs 3.437</strong> post-launch day orders; '
        'pre-to-post Δ −0.015 vs +0.038), meaning night demand is largely <strong>incremental rather than cannibalizing daytime orders</strong>.'
        '</div>',
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.1, 1])
    with left:
        st.markdown('<p class="section-heading">Night Order Frequency Distribution (Filtered Slice)</p>', unsafe_allow_html=True)
        if not freq_df.empty:
            freq_df["bucket"] = freq_df["night_orders"].apply(lambda x: str(int(x)) if x <= 8 else "9+")
            b = freq_df.groupby("bucket", as_index=False)["customers"].sum()
            order = [str(i) for i in range(1, 9)] + ["9+"]
            b["sort_k"] = b["bucket"].map({k: i for i, k in enumerate(order)})
            b = b.sort_values("sort_k")
            fig = go.Figure(go.Bar(x=b["bucket"], y=b["customers"], marker_color=PALETTE["night"], text=[f"{v:,}" for v in b["customers"]], textposition="outside"))
            fig.update_layout(xaxis_title="Night Orders Placed", yaxis_title="Customers")
            st.plotly_chart(style_plotly(fig, height=320, legend_top=False), width="stretch")
        else:
            st.info("No night orders in the current filtered slice.")

    with right:
        st.markdown('<p class="section-heading">4-Way Customer Segment Mix (n = 42,000)</p>', unsafe_allow_html=True)
        seg4 = pd.DataFrame(bonus["four_segments"])
        fig2 = go.Figure(go.Bar(x=seg4["segment"], y=seg4["customers"], marker_color=[PALETTE["day"], "#94A3B8", PALETTE["night_light"], PALETTE["night"]], text=[f"{v:,}" for v in seg4["customers"]], textposition="outside"))
        fig2.update_layout(yaxis_title="Customers")
        st.plotly_chart(style_plotly(fig2, height=320, legend_top=False), width="stretch")

    # Cohort retention heatmap
    st.markdown('<p class="section-heading">Weekly Night Cohort Retention (% Returning by Weeks Since First Night Order)</p>', unsafe_allow_html=True)
    coh = load_parquet("night_cohorts.parquet")
    base = coh[coh["week_offset"] == 0][["cohort_week", "active_users"]].rename(columns={"active_users": "cohort_size"})
    coh = coh.merge(base, on="cohort_week")
    coh["ret_pct"] = 100.0 * coh["active_users"] / coh["cohort_size"]
    piv = coh.pivot(index="cohort_week", columns="week_offset", values="ret_pct")
    fig_h = go.Figure(
        go.Heatmap(
            z=piv.values,
            x=[f"Week +{c}" for c in piv.columns],
            y=[f"PL W{r} (Cal W{r+8})" for r in piv.index],
            colorscale="Blues",
            text=[[f"{v:.1f}%" if pd.notna(v) else "" for v in row] for row in piv.values],
            texttemplate="%{text}",
            hovertemplate="%{y}<br>%{x}<br>Retention: %{z:.1f}%<extra></extra>",
        )
    )
    st.plotly_chart(style_plotly(fig_h, height=340, legend_top=False), width="stretch")
