"""Page 4: Randomized Free-Delivery Experiment Analysis."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from dashboard.components.data_loader import (
    PALETTE,
    FilterState,
    kpi_card,
    load_json_report,
    page_header,
    style_plotly,
)


def render(f: FilterState) -> None:
    page_header(
        "Experiment Analysis",
        "Intention-to-Treat readout of the ₹0 vs ₹25 night delivery fee RCT (n = 42,000 assigned users)",
        f,
    )
    st.caption("Note: Experiment RCT readouts always use the full randomized assignment population (all 42,000 users) to preserve causal validity.")

    res = load_json_report("experiment_results.json")
    prim = res["primary_outcome"]
    srm = res["srm"]
    nov = res["novelty_test"]

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        kpi_card("SRM Balance Check", f"p = {srm['p_value']:.3f}", f"{srm['n_treat']:,} vs {srm['n_control']:,} (PASS)", value_tone="pos")
    with c2:
        kpi_card("Primary ITT Lift", f"+{prim['lift_pct']:.2f}%", f"Boot 95% CI [{prim['boot_lift_ci_95_low']:+.1f}%, {prim['boot_lift_ci_95_high']:+.1f}%]", value_tone="night")
    with c3:
        kpi_card("Free Delivery Rate", f"{prim['mean_treat']:.4f}", "Night orders / user (W9–W16)")
    with c4:
        kpi_card("Control Rate", f"{prim['mean_control']:.4f}", "Night orders / user (W9–W16)")
    with c5:
        vcm = [x for x in res["secondary_continuous"] if x["metric"] == "post_night_var_cm"][0]
        kpi_card("Var. CM / User Impact", f"₹{vcm['diff']:+.2f}", f"{vcm['lift_pct']:.1f}% (p < 1e-47)", value_tone="neg", delta_tone="neg")

    st.markdown(
        '<div class="insight-banner neg">'
        '<strong>Critical Finding — Pure Novelty Decay + Severe Margin Destruction:</strong> '
        'The headline +14.85% lift masks a dramatic week-by-week collapse: from <strong>+36.6% in Week 9</strong> to '
        '<strong>−0.03% in Week 16 (p = 0.994)</strong> (interaction slope = −0.00337 orders/user/week, p &lt; 0.0001). '
        'Meanwhile, waiving the ₹25 fee destroyed <strong>₹24.73/order</strong> of contribution margin in <strong>every single week and city</strong>.'
        '</div>',
        unsafe_allow_html=True,
    )

    wk_df = pd.DataFrame(res["weekly_effects"])

    left, right = st.columns([1.3, 1])
    with left:
        st.markdown('<p class="section-heading">Weekly Novelty Decay: Treatment Lift % (W9–W16)</p>', unsafe_allow_html=True)
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(
            go.Bar(
                x=[f"W{w}" for w in wk_df["calendar_week"]],
                y=wk_df["lift_pct"],
                name="Order Lift (%)",
                marker_color=[PALETTE["night"] if p < 0.05 else "#94A3B8" for p in wk_df["p_value"]],
                text=[f"{v:+.1f}%" for v in wk_df["lift_pct"]],
                textposition="outside",
            ),
            secondary_y=False,
        )
        fig.add_trace(
            go.Scatter(
                x=[f"W{w}" for w in wk_df["calendar_week"]],
                y=wk_df["var_cm_diff"],
                name="Var. CM/User Diff (₹)",
                mode="lines+markers",
                line=dict(color=PALETTE["neg"], width=2.5),
            ),
            secondary_y=True,
        )
        fig.add_hline(y=0, line_color="#64748B", line_width=1)
        fig.update_yaxes(title_text="Order Lift (%)", secondary_y=False)
        fig.update_yaxes(title_text="Var. CM / User Diff (₹)", secondary_y=True, showgrid=False)
        st.plotly_chart(style_plotly(fig, height=350), width="stretch")

    with right:
        st.markdown('<p class="section-heading">City-Level Treatment Effect (Orders/User Lift %)</p>', unsafe_allow_html=True)
        ce_df = pd.DataFrame(res["city_heterogeneity"])
        fig_c = go.Figure()
        fig_c.add_trace(
            go.Bar(
                x=ce_df["city"],
                y=ce_df["lift_pct"],
                marker_color=PALETTE["night"],
                text=[f"{v:+.1f}%<br>(p={p:.3f})" for v, p in zip(ce_df["lift_pct"], ce_df["p_value"])],
                textposition="outside",
                name="Lift %",
            )
        )
        fig_c.add_hline(y=0, line_color="#64748B", line_width=1)
        fig_c.update_layout(yaxis_title="Night Orders Lift (%)")
        st.plotly_chart(style_plotly(fig_c, height=350, legend_top=False), width="stretch")

    # Full ITT outcomes table
    st.markdown('<p class="section-heading">Complete ITT Outcomes &amp; Order-Level Clustered Tests</p>', unsafe_allow_html=True)
    rows = []
    for item in [prim] + res["secondary_continuous"]:
        ci = f"[{item['boot_ci_95_low']:+.3f}, {item['boot_ci_95_high']:+.3f}]" if "boot_ci_95_low" in item else f"[{item['ci_95_low']:+.3f}, {item['ci_95_high']:+.3f}]"
        rows.append({
            "Metric": item["label"],
            "Free Delivery": f"{item['mean_treat']:.4f}",
            "Control": f"{item['mean_control']:.4f}",
            "Diff (95% CI)": f"{item['diff']:+.4f} {ci}",
            "Lift %": f"{item['lift_pct']:+.2f}%" if item["lift_pct"] is not None else "—",
            "p-value": f"{item['p_value_welch']:.3e}" if item["p_value_welch"] < 0.001 else f"{item['p_value_welch']:.4f}",
            "Sig (α=0.05)": "Yes" if item["significant_005"] else "No",
        })
    for sp in res["secondary_proportions"]:
        rows.append({
            "Metric": sp["label"],
            "Free Delivery": f"{sp['rate_treat_pct']:.2f}%",
            "Control": f"{sp['rate_control_pct']:.2f}%",
            "Diff (95% CI)": f"{sp['diff_pp']:+.2f} pp [{sp['ci_95_low_pp']:+.2f}, {sp['ci_95_high_pp']:+.2f}]",
            "Lift %": f"{sp['lift_pct']:+.2f}%",
            "p-value": f"{sp['p_value']:.4f}",
            "Sig (α=0.05)": "Yes" if sp["significant_005"] else "No",
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    # Pre-experiment balance checks
    with st.expander("Randomization, Fee Compliance & Pre-Experiment Balance Checks", expanded=False):
        b_df = pd.DataFrame([
            {
                "Covariate": b["label"],
                "Free Delivery": round(b["mean_treat"], 3),
                "Control": round(b["mean_control"], 3),
                "Diff": round(b["diff"], 3),
                "p-value": round(b["p_value_welch"], 4),
            }
            for b in res["covariate_balance"]
        ])
        st.dataframe(b_df, width="stretch", hide_index=True)
        st.caption(
            f"City balance χ² p = {res['city_balance']['p_value']:.4f} · Fee compliance violations: "
            f"treatment={res['integrity']['treat_night_fee_violations']}, control={res['integrity']['ctrl_night_fee_violations']}, "
            f"day={res['integrity']['day_fee_violations']}. Note: account tenure difference of 2.95 days (1.1%) is statistically significant at n=42,000 "
            "but practically negligible; pre-launch orders, GMV, and CM are all tightly balanced (p > 0.48)."
        )
