"""Page 3: Unit Economics & Interactive CFO Scenario Simulator."""

from __future__ import annotations

import plotly.graph_objects as go
import pandas as pd
import streamlit as st

from dashboard.components.data_loader import (
    PALETTE,
    FilterState,
    build_where_clause,
    fmt_inr,
    kpi_card,
    load_json_report,
    load_parquet,
    page_header,
    query_df,
    style_plotly,
)


def render(f: FilterState) -> None:
    page_header(
        "Unit Economics",
        "Revenue-to-contribution-margin waterfall, store-night profitability, and turnaround simulator",
        f,
    )
    where = build_where_clause(f)

    econ = query_df(f"""
        SELECT
            period_label,
            COUNT(*) AS orders,
            AVG(gmv) AS aov,
            AVG(0.22 * gmv) AS gross_goods_margin,
            AVG(-0.22 * discount) AS disc_margin_drag,
            AVG(delivery_fee) AS delivery_fee,
            AVG(net_revenue) AS net_rev,
            AVG(rider_cost_inr) AS rider_cost,
            AVG(packaging_cost_inr) AS pkg_cost,
            AVG(night_store_cost_allocated_inr) AS store_cost,
            AVG(net_revenue - rider_cost_inr - packaging_cost_inr) AS var_cm,
            AVG(contribution_margin) AS full_cm,
            AVG(contribution_margin_refund_adj) AS full_cm_refadj,
            AVG(contribution_margin_full_refund) AS full_cm_worst
        FROM fact_orders
        WHERE {where}
        GROUP BY period_label;
    """)

    if econ.empty:
        st.warning("No orders match the current filters.")
        return

    # Waterfall picker
    available_periods = econ["period_label"].tolist()
    wf_period = "Night" if "Night" in available_periods else available_periods[0]
    if len(available_periods) > 1:
        wf_period = st.radio("Waterfall View", ["Night", "Day"], horizontal=True)
    row = econ[econ["period_label"] == wf_period].iloc[0]

    # Top KPI cards for selected waterfall period
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card(f"{wf_period} Net Rev / Order", fmt_inr(row["net_rev"]), f"AOV {fmt_inr(row['aov'])}")
    with k2:
        kpi_card("Variable CM / Order", fmt_inr(row["var_cm"]), "Before store fixed cost", value_tone="pos" if row["var_cm"] >= 0 else "neg")
    with k3:
        kpi_card("Full CM / Order", fmt_inr(row["full_cm"]), "Exact cost_sheet.json", value_tone="pos" if row["full_cm"] >= 0 else "neg")
    with k4:
        kpi_card("Refund-Adj. CM / Order", fmt_inr(row["full_cm_refadj"]), f"Worst-case full refund: {fmt_inr(row['full_cm_worst'])}", value_tone="pos" if row["full_cm_refadj"] >= 0 else "neg")

    c1, c2 = st.columns([1.15, 1])
    with c1:
        st.markdown(f'<p class="section-heading">{wf_period} Per-Order Margin Waterfall (₹)</p>', unsafe_allow_html=True)
        wf_fig = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["relative", "relative", "relative", "total", "relative", "relative", "relative", "total"],
                x=[
                    "22% × GMV",
                    "Discount Drag",
                    "Delivery Fee",
                    "Net Revenue",
                    "Rider Cost",
                    "Packaging",
                    "Night Store Cost",
                    "Contribution Margin",
                ],
                y=[
                    row["gross_goods_margin"],
                    row["disc_margin_drag"],
                    row["delivery_fee"],
                    0,
                    -row["rider_cost"],
                    -row["pkg_cost"],
                    -row["store_cost"],
                    0,
                ],
                text=[
                    f"₹{row['gross_goods_margin']:.1f}",
                    f"₹{row['disc_margin_drag']:.1f}",
                    f"₹{row['delivery_fee']:.1f}",
                    f"₹{row['net_rev']:.1f}",
                    f"-₹{row['rider_cost']:.1f}",
                    f"-₹{row['pkg_cost']:.1f}",
                    f"-₹{row['store_cost']:.1f}",
                    f"₹{row['full_cm']:+.1f}",
                ],
                textposition="outside",
                increasing=dict(marker=dict(color=PALETTE["pos"])),
                decreasing=dict(marker=dict(color=PALETTE["neg"])),
                totals=dict(marker=dict(color=PALETTE["night"])),
            )
        )
        wf_fig.update_layout(yaxis_title="₹ per Order")
        st.plotly_chart(style_plotly(wf_fig, height=360, legend_top=False), width="stretch")

    with c2:
        st.markdown('<p class="section-heading">Store-Night Volume vs Break-Even (Post-Launch)</p>', unsafe_allow_html=True)
        ue = load_json_report("unit_economics_summary.json")
        city_ue = ue["by_city_night"]
        cities = [r["city"] for r in city_ue]
        actual_sn = [r["orders_per_store_night"] for r in city_ue]
        be_mixed = [r["breakeven_orders_per_store_night"] for r in city_ue]

        fig_be = go.Figure()
        fig_be.add_trace(go.Bar(x=cities, y=actual_sn, name="Actual Orders / Store-Night", marker_color=PALETTE["night"], text=[f"{v:.1f}" for v in actual_sn], textposition="outside"))
        fig_be.add_trace(go.Scatter(x=cities, y=be_mixed, name="Break-Even (50% Free Deliv.)", mode="markers+lines", line=dict(color=PALETTE["neg"], dash="dash")))
        fig_be.add_trace(go.Scatter(x=cities, y=[37.1] * len(cities), name="Break-Even (₹25 Fee)", mode="lines", line=dict(color=PALETTE["pos"], dash="dot", width=2)))
        fig_be.update_layout(yaxis_title="Orders per Store-Night")
        st.plotly_chart(style_plotly(fig_be, height=360), width="stretch")

    # Store-night profitability distribution
    st.markdown('<p class="section-heading">Store-Night Full Contribution Margin Heatmap (896 Store-Nights)</p>', unsafe_allow_html=True)
    st.markdown('<p class="section-caption">Every night-enabled store × 56 post-launch nights included (0 zero-order nights observed; ₹2,300/night fixed cost)</p>', unsafe_allow_html=True)
    sn_df = load_parquet("store_night_economics.parquet")
    if f.cities:
        sn_df = sn_df[sn_df["city"].isin(f.cities)]
    sn_df["order_date"] = pd.to_datetime(sn_df["order_date"])
    sn_df = sn_df[
        (sn_df["order_date"].dt.strftime("%Y-%m-%d") >= f.date_start)
        & (sn_df["order_date"].dt.strftime("%Y-%m-%d") <= f.date_end)
        & (sn_df["week_num"] >= f.week_min)
        & (sn_df["week_num"] <= f.week_max)
    ]
    piv = sn_df.pivot_table(index="store_id", columns="post_launch_week", values="full_cm", aggfunc="sum")
    if not piv.empty:
        fig_hm = go.Figure(
            go.Heatmap(
                z=piv.values,
                x=[f"PL W{c} (Cal W{c+8})" for c in piv.columns],
                y=piv.index.tolist(),
                colorscale="RdYlGn",
                zmid=0,
                text=[[f"₹{v:,.0f}" for v in row] for row in piv.values],
                hovertemplate="Store %{y}<br>%{x}<br>Weekly CM: %{text}<extra></extra>",
                colorbar=dict(title="Weekly CM (₹)"),
            )
        )
        st.plotly_chart(style_plotly(fig_hm, height=400, legend_top=False), width="stretch")

    # Explicit hour-band and city/unit-economics drill-downs
    ue = load_json_report("unit_economics_summary.json")
    hour1, city1 = st.columns(2)
    with hour1:
        st.markdown('<p class="section-heading">Post-Launch Unit Economics by Hour</p>', unsafe_allow_html=True)
        hour_df = pd.DataFrame(ue["by_hour_post"])
        hour_df = hour_df[["order_hour_ist", "period_label", "orders", "aov", "net_rev_per_order",
                           "rider_cost_per_order", "store_cost_per_order", "var_cm_per_order",
                           "full_cm_per_order", "on_time_pct", "refund_rate_pct"]]
        st.dataframe(hour_df, width="stretch", hide_index=True)
    with city1:
        st.markdown('<p class="section-heading">Night Unit Economics by City</p>', unsafe_allow_html=True)
        city_df = pd.DataFrame(ue["by_city_night"])
        city_df = city_df[["city", "orders", "orders_per_store_night", "breakeven_orders_per_store_night",
                           "var_cm_per_order", "store_cost_per_order", "full_cm_per_order",
                           "total_full_cm", "refund_rate_pct"]]
        st.dataframe(city_df, width="stretch", hide_index=True)

    # Interactive Turnaround Simulator
    st.markdown("---")
    st.markdown('<p class="section-heading">Interactive CFO Turnaround Simulator (8-Week Night Portfolio)</p>', unsafe_allow_html=True)
    st.markdown('<p class="section-caption">Grounded in observed control-arm (₹25 fee) variable CM/order and post-launch order density per city</p>', unsafe_allow_html=True)

    sc = load_json_report("cfo_scenarios.json")["by_city"]
    sim_cols = st.columns([1.1, 1, 1, 1, 1])
    with sim_cols[0]:
        charge_fee = st.checkbox("End Free Delivery (Charge ₹25 Fee)", value=True)
        retention_pct = st.slider("Retention if Stores Cut (%)", 70, 100, 95, step=5)
    store_choices = {}
    for idx, city_name in enumerate(["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]):
        with sim_cols[idx + 1]:
            default_n = 4 if city_name in ("Bengaluru", "Mumbai") else 2
            store_choices[city_name] = st.selectbox(f"{city_name} Night Stores", [0, 1, 2, 3, 4], index=default_n, key=f"sim_{city_name}")

    sim_rows = []
    tot_cm = 0.0
    for r in sc:
        city = r["city"]
        n_stores = store_choices[city]
        if n_stores == 0:
            sim_rows.append({"City": city, "Stores": 0, "Orders (8wk)": 0, "Orders/Store-Night": 0.0, "Fixed Cost (₹)": 0, "Simulated 8wk CM (₹)": 0.0})
            continue
        base_orders = r["projected_ctrl_orders_all_users"] if charge_fee else r["actual_orders"]
        ret_mult = (retention_pct / 100.0) if n_stores < 4 else 1.0
        orders = base_orders * ret_mult
        var_cm_po = r["ctrl_var_cm_per_order"] if charge_fee else (r["actual_var_cm"] / r["actual_orders"])
        fixed_cost = n_stores * 56 * 2300.0
        cm_8wk = orders * var_cm_po - fixed_cost
        tot_cm += cm_8wk
        sim_rows.append({
            "City": city,
            "Stores": n_stores,
            "Orders (8wk)": int(round(orders)),
            "Orders/Store-Night": round(orders / (n_stores * 56), 1),
            "Fixed Cost (₹)": int(fixed_cost),
            "Simulated 8wk CM (₹)": round(cm_8wk, 0),
        })

    delta_vs_sq = tot_cm - (-631513.42)
    s1, s2 = st.columns([1, 2.2])
    with s1:
        kpi_card(
            "Simulated 8-Week Night CM",
            fmt_inr(tot_cm, compact=True),
            f"{fmt_inr(delta_vs_sq, compact=True)} vs status quo (−₹6.32L)",
            value_tone="pos" if tot_cm >= 0 else "neg",
            delta_tone="pos" if delta_vs_sq >= 0 else "neg",
        )
    with s2:
        st.dataframe(sim_rows, width="stretch", hide_index=True)
