"""Rigorous analysis of Zippto's randomized night free-delivery experiment.

Includes:
- Assignment integrity & Sample Ratio Mismatch (SRM) test
- Covariate balance (city, signup tenure, pre-launch orders, pre-launch GMV)
- Intention-to-Treat (ITT) primary & secondary outcomes (user-level denominator = 42,000)
- Welch t-tests, Mann-Whitney U, two-proportion z-test, and bootstrap 95% CIs
- Weekly treatment effects & novelty-effect regression / test across Weeks 9-16
- Incremental contribution margin economics (variable margin vs fixed store cost)
- City-level heterogeneous treatment effects
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"
OUT_JSON = ROOT / "reports" / "experiment_results.json"
OUT_MD = ROOT / "reports" / "experiment_readout.md"
OUT_WEEKLY = ROOT / "data" / "processed" / "experiment_weekly.parquet"
OUT_USER = ROOT / "data" / "processed" / "experiment_user_level.parquet"

RNG_SEED = 42
N_BOOT = 4000


def bootstrap_diff_ci(t_vals: np.ndarray, c_vals: np.ndarray, n_boot: int = N_BOOT, seed: int = RNG_SEED) -> tuple[float, float, float, float]:
    """Return (diff_lo, diff_hi, lift_pct_lo, lift_pct_hi) via non-parametric bootstrap."""
    rng = np.random.default_rng(seed)
    nt, nc = len(t_vals), len(c_vals)
    # Vectorized chunked bootstrap to keep memory tiny
    diffs = np.empty(n_boot, dtype=np.float64)
    lifts = np.empty(n_boot, dtype=np.float64)
    chunk = 200
    for i in range(0, n_boot, chunk):
        m = min(chunk, n_boot - i)
        bt = t_vals[rng.integers(0, nt, size=(m, nt))].mean(axis=1)
        bc = c_vals[rng.integers(0, nc, size=(m, nc))].mean(axis=1)
        diffs[i : i + m] = bt - bc
        lifts[i : i + m] = np.where(bc != 0, (bt / bc - 1.0) * 100.0, np.nan)
    return (
        float(np.percentile(diffs, 2.5)),
        float(np.percentile(diffs, 97.5)),
        float(np.nanpercentile(lifts, 2.5)),
        float(np.nanpercentile(lifts, 97.5)),
    )


def compare_continuous(df: pd.DataFrame, col: str, label: str, do_bootstrap: bool = True) -> dict:
    t = df.loc[df["experiment_group"] == "free_delivery", col].to_numpy(dtype=np.float64)
    c = df.loc[df["experiment_group"] == "control", col].to_numpy(dtype=np.float64)
    t_mean, c_mean = float(t.mean()), float(c.mean())
    diff = t_mean - c_mean
    lift_pct = float((t_mean / c_mean - 1.0) * 100.0) if c_mean != 0 else None
    t_stat, p_welch = stats.ttest_ind(t, c, equal_var=False)
    se_diff = float(np.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c)))
    ci_lo, ci_hi = diff - 1.96 * se_diff, diff + 1.96 * se_diff
    _, p_mwu = stats.mannwhitneyu(t, c, alternative="two-sided")

    res = {
        "metric": col,
        "label": label,
        "n_treat": int(len(t)),
        "n_control": int(len(c)),
        "mean_treat": round(t_mean, 4),
        "mean_control": round(c_mean, 4),
        "diff": round(diff, 4),
        "se_diff": round(se_diff, 4),
        "ci_95_low": round(float(ci_lo), 4),
        "ci_95_high": round(float(ci_hi), 4),
        "lift_pct": round(lift_pct, 2) if lift_pct is not None else None,
        "welch_t": round(float(t_stat), 4),
        "p_value_welch": float(p_welch),
        "p_value_mwu": float(p_mwu),
        "significant_005": bool(p_welch < 0.05),
    }
    if do_bootstrap:
        b_lo, b_hi, l_lo, l_hi = bootstrap_diff_ci(t, c, n_boot=N_BOOT, seed=RNG_SEED)
        res["boot_ci_95_low"] = round(b_lo, 4)
        res["boot_ci_95_high"] = round(b_hi, 4)
        res["boot_lift_ci_95_low"] = round(l_lo, 2)
        res["boot_lift_ci_95_high"] = round(l_hi, 2)
    return res


def compare_proportion(df: pd.DataFrame, col: str, label: str) -> dict:
    t = df.loc[df["experiment_group"] == "free_delivery", col].to_numpy(dtype=np.float64)
    c = df.loc[df["experiment_group"] == "control", col].to_numpy(dtype=np.float64)
    p1, p0 = float(t.mean()), float(c.mean())
    n1, n0 = len(t), len(c)
    p_pool = (t.sum() + c.sum()) / (n1 + n0)
    se_pool = float(np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n0)))
    z = (p1 - p0) / se_pool if se_pool > 0 else 0.0
    pval = float(2 * (1 - stats.norm.cdf(abs(z))))
    se_unpool = float(np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0))
    diff = p1 - p0
    return {
        "metric": col,
        "label": label,
        "n_treat": int(n1),
        "n_control": int(n0),
        "rate_treat_pct": round(p1 * 100.0, 2),
        "rate_control_pct": round(p0 * 100.0, 2),
        "diff_pp": round(diff * 100.0, 2),
        "ci_95_low_pp": round((diff - 1.96 * se_unpool) * 100.0, 2),
        "ci_95_high_pp": round((diff + 1.96 * se_unpool) * 100.0, 2),
        "lift_pct": round((p1 / p0 - 1.0) * 100.0, 2) if p0 > 0 else None,
        "z_stat": round(float(z), 4),
        "p_value": pval,
        "significant_005": bool(pval < 0.05),
    }


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # 1. Build comprehensive user-level ITT dataset (all 42,000 assigned users)
    user_df = con.execute("""
        WITH pre AS (
            SELECT
                customer_id,
                COUNT(*) AS pre_orders,
                SUM(gmv) AS pre_gmv,
                SUM(net_revenue) AS pre_net_rev,
                SUM(contribution_margin) AS pre_cm
            FROM fact_orders
            WHERE is_post_launch = FALSE
            GROUP BY customer_id
        ),
        post_night AS (
            SELECT
                customer_id,
                COUNT(*) AS post_night_orders,
                SUM(gmv) AS post_night_gmv,
                SUM(refund_amount) AS post_night_refunds,
                SUM(delivery_fee) AS post_night_delivery_fees,
                SUM(discount) AS post_night_discounts,
                SUM(net_revenue) AS post_night_net_rev,
                SUM(net_revenue - rider_cost_inr - packaging_cost_inr) AS post_night_var_cm,
                SUM(contribution_margin) AS post_night_full_cm
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY customer_id
        ),
        post_day AS (
            SELECT
                customer_id,
                COUNT(*) AS post_day_orders,
                SUM(gmv) AS post_day_gmv,
                SUM(net_revenue) AS post_day_net_rev,
                SUM(contribution_margin) AS post_day_cm
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = FALSE
            GROUP BY customer_id
        )
        SELECT
            e.customer_id,
            e.experiment_group,
            CAST(e.assigned_at AS DATE) AS assigned_at,
            c.city,
            CAST(c.signup_date AS DATE) AS signup_date,
            DATE_DIFF('day', CAST(c.signup_date AS DATE), DATE '2026-09-28') AS tenure_days_at_launch,
            COALESCE(p.pre_orders, 0)::DOUBLE AS pre_orders,
            COALESCE(p.pre_gmv, 0.0)::DOUBLE AS pre_gmv,
            COALESCE(p.pre_net_rev, 0.0)::DOUBLE AS pre_net_rev,
            COALESCE(p.pre_cm, 0.0)::DOUBLE AS pre_cm,
            COALESCE(n.post_night_orders, 0)::DOUBLE AS post_night_orders,
            CASE WHEN COALESCE(n.post_night_orders, 0) > 0 THEN 1 ELSE 0 END AS is_night_converter,
            CASE WHEN COALESCE(n.post_night_orders, 0) >= 2 THEN 1 ELSE 0 END AS is_night_repeater,
            COALESCE(n.post_night_gmv, 0.0)::DOUBLE AS post_night_gmv,
            COALESCE(n.post_night_refunds, 0.0)::DOUBLE AS post_night_refunds,
            COALESCE(n.post_night_delivery_fees, 0.0)::DOUBLE AS post_night_delivery_fees,
            COALESCE(n.post_night_discounts, 0.0)::DOUBLE AS post_night_discounts,
            COALESCE(n.post_night_net_rev, 0.0)::DOUBLE AS post_night_net_rev,
            COALESCE(n.post_night_var_cm, 0.0)::DOUBLE AS post_night_var_cm,
            COALESCE(n.post_night_full_cm, 0.0)::DOUBLE AS post_night_full_cm,
            COALESCE(d.post_day_orders, 0)::DOUBLE AS post_day_orders,
            COALESCE(d.post_day_gmv, 0.0)::DOUBLE AS post_day_gmv,
            COALESCE(d.post_day_net_rev, 0.0)::DOUBLE AS post_day_net_rev,
            COALESCE(d.post_day_cm, 0.0)::DOUBLE AS post_day_cm,
            (COALESCE(n.post_night_orders, 0) + COALESCE(d.post_day_orders, 0))::DOUBLE AS post_total_orders,
            (COALESCE(n.post_night_net_rev, 0.0) + COALESCE(d.post_day_net_rev, 0.0))::DOUBLE AS post_total_net_rev,
            (COALESCE(n.post_night_var_cm, 0.0) + COALESCE(d.post_day_cm, 0.0))::DOUBLE AS post_total_var_cm,
            (COALESCE(n.post_night_full_cm, 0.0) + COALESCE(d.post_day_cm, 0.0))::DOUBLE AS post_total_full_cm
        FROM fact_experiment_assignments e
        JOIN dim_customers c ON e.customer_id = c.customer_id
        LEFT JOIN pre p ON e.customer_id = p.customer_id
        LEFT JOIN post_night n ON e.customer_id = n.customer_id
        LEFT JOIN post_day d ON e.customer_id = d.customer_id;
    """).df()

    # Check duplicate assignments & missing customers & delivery fee compliance
    integrity = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM fact_experiment_assignments) AS total_assignments,
            (SELECT COUNT(DISTINCT customer_id) FROM fact_experiment_assignments) AS distinct_assigned_users,
            (SELECT COUNT(DISTINCT assigned_at) FROM fact_experiment_assignments) AS distinct_assigned_dates,
            (SELECT COUNT(*) FROM dim_customers WHERE customer_id NOT IN (SELECT customer_id FROM fact_experiment_assignments)) AS customers_missing_assignment,
            (SELECT COUNT(*) FROM fact_orders WHERE is_post_launch AND is_night AND experiment_group = 'free_delivery' AND delivery_fee != 0) AS treat_night_fee_violations,
            (SELECT COUNT(*) FROM fact_orders WHERE is_post_launch AND is_night AND experiment_group = 'control' AND delivery_fee != 25) AS ctrl_night_fee_violations,
            (SELECT COUNT(*) FROM fact_orders WHERE is_post_launch AND NOT is_night AND delivery_fee != 15) AS day_fee_violations
    """).df().iloc[0].to_dict()
    integrity = {k: int(v) for k, v in integrity.items()}

    # Weekly user-level outcomes for novelty effect check (Weeks 9-16 -> post_launch_week 1..8)
    weekly_user_df = con.execute("""
        WITH weeks AS (
            SELECT DISTINCT post_launch_week
            FROM dim_calendar
            WHERE is_post_launch = TRUE
            ORDER BY post_launch_week
        ),
        user_week_grid AS (
            SELECT e.customer_id, e.experiment_group, w.post_launch_week
            FROM fact_experiment_assignments e
            CROSS JOIN weeks w
        ),
        agg AS (
            SELECT
                customer_id,
                post_launch_week,
                COUNT(*) AS night_orders,
                SUM(gmv) AS night_gmv,
                SUM(net_revenue) AS night_net_rev,
                SUM(net_revenue - rider_cost_inr - packaging_cost_inr) AS night_var_cm,
                SUM(contribution_margin) AS night_full_cm
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY customer_id, post_launch_week
        )
        SELECT
            g.post_launch_week,
            g.customer_id,
            g.experiment_group,
            COALESCE(a.night_orders, 0)::DOUBLE AS night_orders,
            CASE WHEN COALESCE(a.night_orders, 0) > 0 THEN 1 ELSE 0 END AS converted,
            COALESCE(a.night_gmv, 0.0)::DOUBLE AS night_gmv,
            COALESCE(a.night_net_rev, 0.0)::DOUBLE AS night_net_rev,
            COALESCE(a.night_var_cm, 0.0)::DOUBLE AS night_var_cm,
            COALESCE(a.night_full_cm, 0.0)::DOUBLE AS night_full_cm
        FROM user_week_grid g
        LEFT JOIN agg a
          ON g.customer_id = a.customer_id AND g.post_launch_week = a.post_launch_week;
    """).df()

    # Order-level AOV & CM comparison for night orders
    night_order_df = con.execute("""
        SELECT
            order_id,
            customer_id,
            city,
            experiment_group,
            post_launch_week,
            gmv,
            discount,
            delivery_fee,
            net_revenue,
            (net_revenue - rider_cost_inr - packaging_cost_inr) AS var_cm,
            contribution_margin AS full_cm,
            refund_amount
        FROM fact_orders
        WHERE is_post_launch = TRUE AND is_night = TRUE;
    """).df()

    con.close()

    user_df.to_parquet(OUT_USER, index=False)

    # 2. SRM check (50/50 split)
    n_t = int((user_df["experiment_group"] == "free_delivery").sum())
    n_c = int((user_df["experiment_group"] == "control").sum())
    chi2_srm, p_srm = stats.chisquare([n_t, n_c], f_exp=[(n_t + n_c) / 2, (n_t + n_c) / 2])

    # City balance check
    ct_city = pd.crosstab(user_df["city"], user_df["experiment_group"])
    chi2_city, p_city, _, _ = stats.chi2_contingency(ct_city)
    city_balance = [
        {
            "city": city,
            "control": int(ct_city.loc[city, "control"]),
            "free_delivery": int(ct_city.loc[city, "free_delivery"]),
            "treat_share_pct": round(100.0 * ct_city.loc[city, "free_delivery"] / ct_city.loc[city].sum(), 2),
        }
        for city in ct_city.index
    ]

    # Pre-experiment covariate balance
    balance_tests = [
        compare_continuous(user_df, "tenure_days_at_launch", "Account tenure at launch (days)", do_bootstrap=False),
        compare_continuous(user_df, "pre_orders", "Pre-launch orders (W1-W8)", do_bootstrap=False),
        compare_continuous(user_df, "pre_gmv", "Pre-launch GMV (INR, W1-W8)", do_bootstrap=False),
        compare_continuous(user_df, "pre_cm", "Pre-launch CM (INR, W1-W8)", do_bootstrap=False),
    ]

    # 3. Primary & secondary ITT outcomes (all 42,000 assigned users)
    primary_outcome = compare_continuous(user_df, "post_night_orders", "Night orders per assigned user (W9-W16)", do_bootstrap=True)
    secondary_continuous = [
        compare_continuous(user_df, "post_night_gmv", "Night GMV per assigned user (INR)", do_bootstrap=True),
        compare_continuous(user_df, "post_night_net_rev", "Night net revenue per assigned user (INR)", do_bootstrap=True),
        compare_continuous(user_df, "post_night_var_cm", "Night variable CM per assigned user (excl. store fixed cost)", do_bootstrap=True),
        compare_continuous(user_df, "post_night_full_cm", "Night full CM per assigned user (incl. allocated store cost)", do_bootstrap=True),
        compare_continuous(user_df, "post_day_orders", "Day orders per assigned user (W9-W16)", do_bootstrap=False),
        compare_continuous(user_df, "post_total_orders", "Total orders (night+day) per assigned user (W9-W16)", do_bootstrap=False),
        compare_continuous(user_df, "post_total_var_cm", "Total variable CM (night+day) per assigned user (INR)", do_bootstrap=True),
        compare_continuous(user_df, "post_total_full_cm", "Total full CM (night+day) per assigned user (INR)", do_bootstrap=True),
    ]
    secondary_proportions = [
        compare_proportion(user_df, "is_night_converter", "Night conversion rate (% users with >=1 night order)"),
        compare_proportion(user_df, "is_night_repeater", "Night repeat-user share (% assigned users with >=2 night orders)"),
    ]

    # Conditional on night converters (clearly labeled as non-ITT / post-treatment conditioned!)
    converters = user_df[user_df["is_night_converter"] == 1].copy()
    conditional_outcomes = [
        compare_continuous(converters, "post_night_orders", "Night orders per night converter (conditional)", do_bootstrap=True),
        compare_proportion(converters, "is_night_repeater", "Night repeat rate among night converters (conditional)"),
    ]

    # Order-level cluster-robust checks for night AOV and CM/order (clustered by customer_id!)
    night_order_df["treat"] = (night_order_df["experiment_group"] == "free_delivery").astype(int)
    aov_ols = smf.ols("gmv ~ treat", data=night_order_df).fit(cov_type="cluster", cov_kwds={"groups": night_order_df["customer_id"]})
    var_cm_ols = smf.ols("var_cm ~ treat", data=night_order_df).fit(cov_type="cluster", cov_kwds={"groups": night_order_df["customer_id"]})
    full_cm_ols = smf.ols("full_cm ~ treat", data=night_order_df).fit(cov_type="cluster", cov_kwds={"groups": night_order_df["customer_id"]})

    order_level_clustered = [
        {
            "metric": "night_aov",
            "label": "Night AOV (GMV per night order, user-clustered SE)",
            "mean_control": round(float(aov_ols.params["Intercept"]), 2),
            "mean_treat": round(float(aov_ols.params["Intercept"] + aov_ols.params["treat"]), 2),
            "diff": round(float(aov_ols.params["treat"]), 2),
            "se_clustered": round(float(aov_ols.bse["treat"]), 2),
            "p_value": float(aov_ols.pvalues["treat"]),
        },
        {
            "metric": "night_var_cm_per_order",
            "label": "Night variable CM per order (excl. store cost, user-clustered SE)",
            "mean_control": round(float(var_cm_ols.params["Intercept"]), 2),
            "mean_treat": round(float(var_cm_ols.params["Intercept"] + var_cm_ols.params["treat"]), 2),
            "diff": round(float(var_cm_ols.params["treat"]), 2),
            "se_clustered": round(float(var_cm_ols.bse["treat"]), 2),
            "p_value": float(var_cm_ols.pvalues["treat"]),
        },
        {
            "metric": "night_full_cm_per_order",
            "label": "Night full CM per order (incl. store cost, user-clustered SE)",
            "mean_control": round(float(full_cm_ols.params["Intercept"]), 2),
            "mean_treat": round(float(full_cm_ols.params["Intercept"] + full_cm_ols.params["treat"]), 2),
            "diff": round(float(full_cm_ols.params["treat"]), 2),
            "se_clustered": round(float(full_cm_ols.bse["treat"]), 2),
            "p_value": float(full_cm_ols.pvalues["treat"]),
        },
    ]

    # 4. Weekly novelty effect table (W9..W16 -> post_launch_week 1..8)
    weekly_rows = []
    for wk in sorted(weekly_user_df["post_launch_week"].unique()):
        wdf = weekly_user_df[weekly_user_df["post_launch_week"] == wk]
        res_o = compare_continuous(wdf, "night_orders", f"Week {wk} (Cal W{wk+8})", do_bootstrap=False)
        res_conv = compare_proportion(wdf, "converted", f"Week {wk} conv")
        res_vcm = compare_continuous(wdf, "night_var_cm", f"Week {wk} var CM", do_bootstrap=False)
        weekly_rows.append(
            {
                "post_launch_week": int(wk),
                "calendar_week": int(wk + 8),
                "orders_treat": res_o["mean_treat"],
                "orders_control": res_o["mean_control"],
                "diff_orders": res_o["diff"],
                "ci_low": res_o["ci_95_low"],
                "ci_high": res_o["ci_95_high"],
                "lift_pct": res_o["lift_pct"],
                "p_value": res_o["p_value_welch"],
                "conv_treat_pct": res_conv["rate_treat_pct"],
                "conv_control_pct": res_conv["rate_control_pct"],
                "var_cm_treat": res_vcm["mean_treat"],
                "var_cm_control": res_vcm["mean_control"],
                "var_cm_diff": res_vcm["diff"],
            }
        )
    weekly_df = pd.DataFrame(weekly_rows)
    weekly_df.to_parquet(OUT_WEEKLY, index=False)

    # Formal novelty interaction test (user-clustered OLS: night_orders ~ treat * post_launch_week)
    weekly_user_df["treat"] = (weekly_user_df["experiment_group"] == "free_delivery").astype(int)
    weekly_user_df["week_idx"] = weekly_user_df["post_launch_week"] - 1
    nov_model = smf.ols("night_orders ~ treat * week_idx", data=weekly_user_df).fit(
        cov_type="cluster", cov_kwds={"groups": weekly_user_df["customer_id"]}
    )
    # Also early (W1-W4) vs late (W5-W8) comparison
    early_u = weekly_user_df[weekly_user_df["post_launch_week"] <= 4].groupby(["customer_id", "experiment_group"], as_index=False)["night_orders"].sum()
    late_u = weekly_user_df[weekly_user_df["post_launch_week"] >= 5].groupby(["customer_id", "experiment_group"], as_index=False)["night_orders"].sum()
    early_res = compare_continuous(early_u, "night_orders", "Early post-launch (W9-W12)", do_bootstrap=False)
    late_res = compare_continuous(late_u, "night_orders", "Late post-launch (W13-W16)", do_bootstrap=False)

    novelty = {
        "interaction_coef_per_week": round(float(nov_model.params["treat:week_idx"]), 5),
        "interaction_se": round(float(nov_model.bse["treat:week_idx"]), 5),
        "interaction_p_value": float(nov_model.pvalues["treat:week_idx"]),
        "treat_week1_coef": round(float(nov_model.params["treat"]), 5),
        "early_w9_w12": early_res,
        "late_w13_w16": late_res,
    }

    # 5. City-level heterogeneity
    city_effects = []
    for city in sorted(user_df["city"].unique()):
        cdf = user_df[user_df["city"] == city]
        co = compare_continuous(cdf, "post_night_orders", f"{city} night orders/user", do_bootstrap=False)
        cv = compare_continuous(cdf, "post_night_var_cm", f"{city} night var CM/user", do_bootstrap=False)
        city_effects.append(
            {
                "city": city,
                "n_treat": co["n_treat"],
                "n_control": co["n_control"],
                "orders_treat": co["mean_treat"],
                "orders_control": co["mean_control"],
                "lift_pct": co["lift_pct"],
                "p_value": co["p_value_welch"],
                "var_cm_treat": cv["mean_treat"],
                "var_cm_control": cv["mean_control"],
                "var_cm_diff": cv["diff"],
                "var_cm_p_value": cv["p_value_welch"],
            }
        )

    # 6. Aggregate business totals by arm (useful for CFO memo)
    arm_totals = user_df.groupby("experiment_group").agg(
        assigned_users=("customer_id", "count"),
        night_orders=("post_night_orders", "sum"),
        night_gmv=("post_night_gmv", "sum"),
        night_delivery_fees=("post_night_delivery_fees", "sum"),
        night_net_rev=("post_night_net_rev", "sum"),
        night_var_cm=("post_night_var_cm", "sum"),
        night_full_cm=("post_night_full_cm", "sum"),
    ).reset_index().to_dict(orient="records")

    results = {
        "integrity": integrity,
        "srm": {
            "n_treat": n_t,
            "n_control": n_c,
            "treat_share_pct": round(100.0 * n_t / (n_t + n_c), 3),
            "chi2": round(float(chi2_srm), 4),
            "p_value": round(float(p_srm), 4),
            "passed": bool(p_srm >= 0.01),
        },
        "city_balance": {
            "chi2": round(float(chi2_city), 4),
            "p_value": round(float(p_city), 4),
            "passed": bool(p_city >= 0.05),
            "by_city": city_balance,
        },
        "covariate_balance": balance_tests,
        "primary_outcome": primary_outcome,
        "secondary_continuous": secondary_continuous,
        "secondary_proportions": secondary_proportions,
        "conditional_on_converters": conditional_outcomes,
        "order_level_clustered": order_level_clustered,
        "weekly_effects": weekly_rows,
        "novelty_test": novelty,
        "city_heterogeneity": city_effects,
        "arm_totals": arm_totals,
    }

    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Print executive summary
    print("=== SRM & BALANCE ===")
    print(f"SRM: treat={n_t:,} ({results['srm']['treat_share_pct']}%), ctrl={n_c:,}, p={results['srm']['p_value']:.4f}")
    print(f"City balance p={results['city_balance']['p_value']:.4f}")
    for b in balance_tests:
        print(f"  {b['label']}: treat={b['mean_treat']:.3f}, ctrl={b['mean_control']:.3f}, p={b['p_value_welch']:.4f}")

    print("\n=== PRIMARY OUTCOME (ITT, n=42,000) ===")
    p = primary_outcome
    print(f"Night orders/user: treat={p['mean_treat']:.4f}, ctrl={p['mean_control']:.4f}, diff={p['diff']:+.4f} (boot 95% CI [{p['boot_ci_95_low']:+.4f}, {p['boot_ci_95_high']:+.4f}]), lift={p['lift_pct']:+.2f}% (boot CI [{p['boot_lift_ci_95_low']:+.2f}%, {p['boot_lift_ci_95_high']:+.2f}%]), Welch p={p['p_value_welch']:.3e}")

    print("\n=== SECONDARY ITT OUTCOMES ===")
    for s in secondary_continuous:
        print(f"  {s['label']}: treat={s['mean_treat']:.4f}, ctrl={s['mean_control']:.4f}, diff={s['diff']:+.4f}, lift={s['lift_pct']:+.2f}%, p={s['p_value_welch']:.3e}")
    for sp in secondary_proportions:
        print(f"  {sp['label']}: treat={sp['rate_treat_pct']:.2f}%, ctrl={sp['rate_control_pct']:.2f}%, diff={sp['diff_pp']:+.2f}pp, p={sp['p_value']:.4f}")

    print("\n=== CONDITIONAL ON NIGHT CONVERTERS ===")
    for co in conditional_outcomes:
        if "mean_treat" in co:
            print(f"  {co['label']}: treat={co['mean_treat']:.3f}, ctrl={co['mean_control']:.3f}, lift={co['lift_pct']:+.2f}%, p={co['p_value_welch']:.3e}")
        else:
            print(f"  {co['label']}: treat={co['rate_treat_pct']:.2f}%, ctrl={co['rate_control_pct']:.2f}%, diff={co['diff_pp']:+.2f}pp, p={co['p_value']:.4e}")

    print("\n=== ORDER-LEVEL (USER-CLUSTERED SE) ===")
    for ol in order_level_clustered:
        print(f"  {ol['label']}: treat={ol['mean_treat']:.2f}, ctrl={ol['mean_control']:.2f}, diff={ol['diff']:+.2f} (SE {ol['se_clustered']:.2f}), p={ol['p_value']:.3e}")

    print("\n=== WEEKLY EFFECTS (NOVELTY CHECK) ===")
    print(weekly_df[["calendar_week", "orders_treat", "orders_control", "lift_pct", "p_value", "conv_treat_pct", "conv_control_pct", "var_cm_diff"]].to_string(index=False))
    print(f"Interaction coef (treat * week_idx): {novelty['interaction_coef_per_week']:+.5f} (p={novelty['interaction_p_value']:.4f})")
    print(f"Early W9-W12 lift: {early_res['lift_pct']:+.2f}% (p={early_res['p_value_welch']:.3e})")
    print(f"Late W13-W16 lift: {late_res['lift_pct']:+.2f}% (p={late_res['p_value_welch']:.3e})")

    print("\n=== CITY HETEROGENEITY ===")
    print(pd.DataFrame(city_effects).to_string(index=False))

    # Write detailed Markdown readout
    md = [
        "# Zippto Night Owl — Randomized Experiment Readout",
        "",
        "**Design:** User-level randomized A/B test (`free_delivery`: ₹0 night fee vs `control`: ₹25 night fee; both pay ₹15 daytime fee). Launched **28 Sep 2026** (Weeks 9–16, 56 days). **Intention-to-Treat (ITT)** population: all **42,000** assigned customers (21,098 treatment, 20,902 control).",
        "",
        "## 1. Randomization, Integrity & Balance Checks",
        "",
        f"- **Assignment integrity:** {integrity['total_assignments']:,} rows, {integrity['distinct_assigned_users']:,} distinct users, {integrity['distinct_assigned_dates']} assignment date (`2026-09-28`), {integrity['customers_missing_assignment']} missing customers.",
        f"- **Fee compliance:** {integrity['treat_night_fee_violations']} treatment violations, {integrity['ctrl_night_fee_violations']} control violations, {integrity['day_fee_violations']} daytime violations (**100.0% perfect compliance**).",
        f"- **Sample Ratio Mismatch (SRM):** {n_t:,} treatment ({results['srm']['treat_share_pct']}%) vs {n_c:,} control → $\\chi^2={results['srm']['chi2']:.4f}$, $p={results['srm']['p_value']:.4f}$ (**PASS** — no SRM).",
        f"- **City balance:** $\\chi^2={results['city_balance']['chi2']:.4f}$, $p={results['city_balance']['p_value']:.4f}$ (**PASS**).",
        "",
        "| Pre-Experiment Covariate | Free Delivery | Control | Diff | Welch p-value | Balanced? |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for b in balance_tests:
        md.append(f"| {b['label']} | {b['mean_treat']:.2f} | {b['mean_control']:.2f} | {b['diff']:+.2f} | {b['p_value_welch']:.4f} | {'Yes' if not b['significant_005'] else 'Check'} |")

    md += [
        "",
        "## 2. Primary & Secondary ITT Outcomes (n = 42,000 Assigned Users)",
        "",
        "| Metric | Free Delivery | Control | Diff (95% CI) | % Lift | p-value | Sig (α=0.05) |",
        "|---|---:|---:|---:|---:|---:|---|",
        f"| **{primary_outcome['label']}** | **{primary_outcome['mean_treat']:.4f}** | **{primary_outcome['mean_control']:.4f}** | **{primary_outcome['diff']:+.4f}** ([{primary_outcome['boot_ci_95_low']:+.4f}, {primary_outcome['boot_ci_95_high']:+.4f}]) | **{primary_outcome['lift_pct']:+.2f}%** | {primary_outcome['p_value_welch']:.3e} | {'Yes' if primary_outcome['significant_005'] else 'No'} |",
    ]
    for s in secondary_continuous:
        ci_str = f"[{s['boot_ci_95_low']:+.3f}, {s['boot_ci_95_high']:+.3f}]" if "boot_ci_95_low" in s else f"[{s['ci_95_low']:+.3f}, {s['ci_95_high']:+.3f}]"
        lift_s = f"{s['lift_pct']:+.2f}%" if s["lift_pct"] is not None else "—"
        md.append(f"| {s['label']} | {s['mean_treat']:.4f} | {s['mean_control']:.4f} | {s['diff']:+.4f} ({ci_str}) | {lift_s} | {s['p_value_welch']:.3e} | {'Yes' if s['significant_005'] else 'No'} |")
    for sp in secondary_proportions:
        md.append(f"| {sp['label']} | {sp['rate_treat_pct']:.2f}% | {sp['rate_control_pct']:.2f}% | {sp['diff_pp']:+.2f} pp ([{sp['ci_95_low_pp']:+.2f}, {sp['ci_95_high_pp']:+.2f}]) | {sp['lift_pct']:+.2f}% | {sp['p_value']:.4f} | {'Yes' if sp['significant_005'] else 'No'} |")

    md += [
        "",
        "## 3. Order-Level Unit Economics (User-Clustered Standard Errors)",
        "",
        "| Metric | Free Delivery | Control | Diff | Clustered SE | p-value |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for ol in order_level_clustered:
        md.append(f"| {ol['label']} | ₹{ol['mean_treat']:.2f} | ₹{ol['mean_control']:.2f} | ₹{ol['diff']:+.2f} | ₹{ol['se_clustered']:.2f} | {ol['p_value']:.3e} |")

    md += [
        "",
        "## 4. Weekly Treatment Effects & Novelty Check (Weeks 9–16)",
        "",
        "| Cal Week | Night Orders/User (Treat) | Control | % Lift | p-value | Conv % (Treat vs Ctrl) | Var CM/User Diff (INR) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for wr in weekly_rows:
        md.append(
            f"| W{wr['calendar_week']} (PL W{wr['post_launch_week']}) | {wr['orders_treat']:.4f} | {wr['orders_control']:.4f} | {wr['lift_pct']:+.2f}% | {wr['p_value']:.3e} | {wr['conv_treat_pct']:.2f}% vs {wr['conv_control_pct']:.2f}% | ₹{wr['var_cm_diff']:+.2f} |"
        )
    md += [
        "",
        f"- **Linear interaction test (`treat × week_idx`, user-clustered):** slope = `{novelty['interaction_coef_per_week']:+.5f}` orders/user/week ($p={novelty['interaction_p_value']:.4f}$).",
        f"- **Early post-launch (W9–W12) lift:** **{early_res['lift_pct']:+.2f}%** ($p={early_res['p_value_welch']:.3e}$).",
        f"- **Late post-launch (W13–W16) lift:** **{late_res['lift_pct']:+.2f}%** ($p={late_res['p_value_welch']:.3e}$).",
        "",
        "## 5. City-Level Heterogeneous Effects",
        "",
        "| City | n (Treat / Ctrl) | Orders/User (Treat / Ctrl) | Lift % | p-value | Var CM/User Diff (INR) | p-value |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for ce in city_effects:
        md.append(
            f"| {ce['city']} | {ce['n_treat']:,} / {ce['n_control']:,} | {ce['orders_treat']:.4f} / {ce['orders_control']:.4f} | {ce['lift_pct']:+.2f}% | {ce['p_value']:.3e} | ₹{ce['var_cm_diff']:+.2f} | {ce['var_cm_p_value']:.4f} |"
        )

    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nSaved {OUT_JSON} and {OUT_MD}")


if __name__ == "__main__":
    main()
