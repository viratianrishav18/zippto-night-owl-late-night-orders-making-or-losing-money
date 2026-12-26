"""Bonus Analytics: Cross-hour customer behavior + 4-week night demand forecast."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, root_mean_squared_error
from statsmodels.tsa.holtwinters import ExponentialSmoothing

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "processed" / "zippto.duckdb"
OUT_JSON = ROOT / "reports" / "bonus_analytics.json"
OUT_FORECAST_PARQUET = ROOT / "data" / "processed" / "night_demand_forecast.parquet"
OUT_BEHAVIOR_PARQUET = ROOT / "data" / "processed" / "customer_segments.parquet"


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # 1. Daytime behavior of Night Users vs Day-Only Users (post-launch & pre-launch comparison!)
    cust_seg = con.execute("""
        WITH pre AS (
            SELECT
                customer_id,
                COUNT(*) AS pre_day_orders,
                SUM(gmv) AS pre_day_gmv,
                SUM(contribution_margin) AS pre_day_cm
            FROM fact_orders
            WHERE is_post_launch = FALSE
            GROUP BY customer_id
        ),
        post AS (
            SELECT
                customer_id,
                SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS post_night_orders,
                SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS post_day_orders,
                SUM(CASE WHEN is_night THEN gmv ELSE 0 END) AS post_night_gmv,
                SUM(CASE WHEN NOT is_night THEN gmv ELSE 0 END) AS post_day_gmv,
                SUM(CASE WHEN NOT is_night THEN contribution_margin ELSE 0 END) AS post_day_cm,
                SUM(CASE WHEN is_night THEN contribution_margin ELSE 0 END) AS post_night_cm
            FROM fact_orders
            WHERE is_post_launch = TRUE
            GROUP BY customer_id
        )
        SELECT
            e.customer_id,
            e.experiment_group,
            c.city,
            COALESCE(pr.pre_day_orders, 0) AS pre_day_orders,
            COALESCE(pr.pre_day_gmv, 0.0) AS pre_day_gmv,
            COALESCE(po.post_night_orders, 0) AS post_night_orders,
            COALESCE(po.post_day_orders, 0) AS post_day_orders,
            COALESCE(po.post_night_gmv, 0.0) AS post_night_gmv,
            COALESCE(po.post_day_gmv, 0.0) AS post_day_gmv,
            COALESCE(po.post_day_cm, 0.0) AS post_day_cm,
            COALESCE(po.post_night_cm, 0.0) AS post_night_cm,
            CASE
                WHEN COALESCE(po.post_night_orders, 0) > 0 AND COALESCE(po.post_day_orders, 0) > 0 THEN 'Omni (Night + Day)'
                WHEN COALESCE(po.post_night_orders, 0) > 0 THEN 'Night-Only'
                WHEN COALESCE(po.post_day_orders, 0) > 0 THEN 'Day-Only'
                ELSE 'Inactive Post-Launch'
            END AS segment,
            CASE WHEN COALESCE(po.post_night_orders, 0) > 0 THEN 'Night User' ELSE 'Non-Night User' END AS night_user_flag
        FROM fact_experiment_assignments e
        JOIN dim_customers c ON e.customer_id = c.customer_id
        LEFT JOIN pre pr ON e.customer_id = pr.customer_id
        LEFT JOIN post po ON e.customer_id = po.customer_id;
    """).df()
    cust_seg.to_parquet(OUT_BEHAVIOR_PARQUET, index=False)

    seg_summary = (
        cust_seg.groupby("night_user_flag")
        .agg(
            customers=("customer_id", "count"),
            avg_pre_day_orders=("pre_day_orders", "mean"),
            avg_post_day_orders=("post_day_orders", "mean"),
            avg_post_night_orders=("post_night_orders", "mean"),
            avg_post_day_gmv=("post_day_gmv", "mean"),
            avg_post_day_cm=("post_day_cm", "mean"),
            avg_post_night_cm=("post_night_cm", "mean"),
            pct_active_day_post=("post_day_orders", lambda s: 100.0 * (s > 0).mean()),
        )
        .reset_index()
    )
    seg_summary["day_orders_delta_pre_to_post"] = seg_summary["avg_post_day_orders"] - seg_summary["avg_pre_day_orders"]

    four_seg = (
        cust_seg.groupby("segment")
        .agg(
            customers=("customer_id", "count"),
            avg_pre_day_orders=("pre_day_orders", "mean"),
            avg_post_day_orders=("post_day_orders", "mean"),
            avg_post_night_orders=("post_night_orders", "mean"),
            total_post_gmv=("post_day_gmv", lambda s: float(s.sum())),
            total_post_night_gmv=("post_night_gmv", lambda s: float(s.sum())),
        )
        .reset_index()
    )

    # 2. Daily night demand time series (56 post-launch days: 2026-09-28 .. 2026-11-22)
    daily_night = con.execute("""
        SELECT
            CAST(c.order_date AS DATE) AS order_date,
            c.iso_dow,
            c.post_launch_week,
            COALESCE(COUNT(o.order_id), 0) AS night_orders,
            COALESCE(SUM(o.gmv), 0.0) AS night_gmv
        FROM dim_calendar c
        LEFT JOIN fact_orders o
          ON c.order_date = o.order_date AND o.is_night = TRUE
        WHERE c.is_post_launch = TRUE
        GROUP BY c.order_date, c.iso_dow, c.post_launch_week
        ORDER BY c.order_date;
    """).df()
    daily_night["order_date"] = pd.to_datetime(daily_night["order_date"])

    # Hourly-cross-day cohort retention (post_launch_week 1 cohort returning in W2..W8)
    cohort_df = con.execute("""
        WITH user_first_night AS (
            SELECT customer_id, MIN(post_launch_week) AS cohort_week
            FROM fact_orders
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY customer_id
        ),
        activity AS (
            SELECT
                f.cohort_week,
                o.post_launch_week - f.cohort_week AS week_offset,
                COUNT(DISTINCT o.customer_id) AS active_users
            FROM user_first_night f
            JOIN fact_orders o
              ON f.customer_id = o.customer_id
             AND o.is_post_launch = TRUE
             AND o.is_night = TRUE
            GROUP BY 1, 2
        )
        SELECT cohort_week, week_offset, active_users
        FROM activity
        ORDER BY 1, 2;
    """).df()

    con.close()

    # 3. Time-based validation split: train W1-W6 (42 days), validate W7-W8 (14 days)
    y = daily_night["night_orders"].to_numpy(dtype=float)
    train_len = 42
    y_train, y_val = y[:train_len], y[train_len:]

    # Model A: Seasonal Naive (same day-of-week last week)
    pred_snaive = np.array([y_train[train_len - 7 + (i % 7)] for i in range(len(y_val))], dtype=float)

    # Model B: 14-day Moving Average
    pred_ma = np.full(len(y_val), y_train[-14:].mean(), dtype=float)

    # Model C: Holt-Winters Exponential Smoothing (additive trend + weekly seasonality=7)
    hw_val = ExponentialSmoothing(
        y_train, trend="add", seasonal="add", seasonal_periods=7, damped_trend=True
    ).fit(optimized=True)
    pred_hw = hw_val.forecast(len(y_val))

    # Model D: Linear Trend + Day-of-Week OLS (simple interpretable baseline)
    t_all = np.arange(len(y))
    dow_dummies = pd.get_dummies(daily_night["iso_dow"], prefix="dow", drop_first=True, dtype=float)
    X_all = np.column_stack([np.ones(len(y)), t_all, dow_dummies.to_numpy()])
    coef, *_ = np.linalg.lstsq(X_all[:train_len], y_train, rcond=None)
    pred_ols = X_all[train_len:] @ coef

    def score(name: str, yt: np.ndarray, yp: np.ndarray) -> dict:
        return {
            "model": name,
            "mae": round(float(mean_absolute_error(yt, yp)), 2),
            "rmse": round(float(root_mean_squared_error(yt, yp)), 2),
            "mape_pct": round(float(mean_absolute_percentage_error(yt, yp) * 100.0), 2),
        }

    eval_table = [
        score("Seasonal Naive (DOW t-7)", y_val, pred_snaive),
        score("14-Day Moving Average", y_val, pred_ma),
        score("Holt-Winters (Damped Add., s=7)", y_val, pred_hw),
        score("Trend + DOW OLS", y_val, pred_ols),
    ]
    eval_table.sort(key=lambda r: r["rmse"])
    best_model = eval_table[0]["model"]

    # Refit best-performing model class on all 56 days and forecast next 28 days (4 weeks)
    future_dates = pd.date_range(daily_night["order_date"].max() + pd.Timedelta(days=1), periods=28, freq="D")
    hw_full = ExponentialSmoothing(
        y, trend="add", seasonal="add", seasonal_periods=7, damped_trend=True
    ).fit(optimized=True)
    hw_future = hw_full.forecast(28)
    # Residual std from validation split for 95% empirical prediction interval
    resid_std_hw = float(np.std(y_val - pred_hw, ddof=1))

    t_fut = np.arange(len(y), len(y) + 28)
    fut_dow = future_dates.dayofweek + 1
    fut_d_df = pd.get_dummies(fut_dow, prefix="dow", drop_first=True, dtype=float)
    for col in dow_dummies.columns:
        if col not in fut_d_df.columns:
            fut_d_df[col] = 0.0
    fut_d_df = fut_d_df[dow_dummies.columns]
    X_fut = np.column_stack([np.ones(28), t_fut, fut_d_df.to_numpy()])
    coef_full, *_ = np.linalg.lstsq(X_all, y, rcond=None)
    ols_future = X_fut @ coef_full
    resid_std_ols = float(np.std(y_val - pred_ols, ddof=1))

    # Pick winner between HW and OLS (or seasonal naive)
    if "OLS" in best_model:
        f_mean, f_std = ols_future, resid_std_ols
    elif "Holt-Winters" in best_model:
        f_mean, f_std = hw_future, resid_std_hw
    else:
        f_mean = np.array([y[len(y) - 7 + (i % 7)] for i in range(28)], dtype=float)
        f_std = float(np.std(y_val - pred_snaive, ddof=1))

    hist_df = daily_night[["order_date", "night_orders"]].copy()
    hist_df["record_type"] = "Actual"
    hist_df["val_pred"] = np.nan
    hist_df.loc[train_len:, "val_pred"] = pred_ols if "OLS" in best_model else (pred_hw if "Holt-Winters" in best_model else pred_snaive)
    hist_df["forecast"] = np.nan
    hist_df["ci_low"] = np.nan
    hist_df["ci_high"] = np.nan

    # Slight horizon widening factor sqrt(1 + h/28)
    horizon_scale = np.sqrt(1.0 + np.arange(1, 29) / 28.0)
    fut_df = pd.DataFrame(
        {
            "order_date": future_dates,
            "night_orders": np.nan,
            "record_type": "Forecast",
            "val_pred": np.nan,
            "forecast": np.maximum(0.0, f_mean),
            "ci_low": np.maximum(0.0, f_mean - 1.96 * f_std * horizon_scale),
            "ci_high": f_mean + 1.96 * f_std * horizon_scale,
        }
    )
    forecast_combined = pd.concat([hist_df, fut_df], ignore_index=True)
    forecast_combined.to_parquet(OUT_FORECAST_PARQUET, index=False)

    # Save cohort table
    cohort_df.to_parquet(ROOT / "data" / "processed" / "night_cohorts.parquet", index=False)

    out = {
        "night_vs_non_night_behavior": seg_summary.round(3).to_dict(orient="records"),
        "four_segments": four_seg.round(2).to_dict(orient="records"),
        "forecast_validation": {
            "train_days": train_len,
            "validation_days": len(y_val),
            "best_model": best_model,
            "models": eval_table,
            "forecast_horizon_days": 28,
            "forecast_total_28d_orders": round(float(f_mean.sum()), 0),
            "forecast_avg_daily_orders": round(float(f_mean.mean()), 1),
            "actual_last_14d_avg": round(float(y_val.mean()), 1),
        },
    }
    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")

    print("=== NIGHT USERS VS NON-NIGHT USERS ===")
    print(seg_summary.round(3).to_string(index=False))
    print("\n=== 4-WAY SEGMENTS ===")
    print(four_seg.round(2).to_string(index=False))
    print("\n=== FORECAST MODEL COMPARISON (W15-W16 Validation Split) ===")
    print(pd.DataFrame(eval_table).to_string(index=False))
    print(f"Best model: {best_model} -> 4-week forecast avg {f_mean.mean():.1f} orders/night (total {f_mean.sum():,.0f} vs last 14d avg {y_val.mean():.1f})")


if __name__ == "__main__":
    main()
