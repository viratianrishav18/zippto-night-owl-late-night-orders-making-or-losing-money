# Analytical Methodology — Zippto Night Owl Analytics

## 1. Core Business Definitions
- **Night order:** Placed between `00:00:00` and `03:59:59 IST` (`order_hour_ist IN (0,1,2,3)`). All other hours are **Day**.
- **Since launch:** Orders placed on or after `2026-09-28 00:00:00 IST` (Weeks 9–16; 56 full days through `2026-11-22`).
- **Primary analysis population:** Cleaned, deduplicated, non-test `DELIVERED` orders (`316,981` total; `173,726` post-launch).
- **Refund attribution:** Negative `-R` rows are linked to their original order (`base_order_id`) so refund GMV and refund rates are attributed to the order's original period, hour, city, and experiment arm.

## 2. Unit Economics & Cost Allocation
Per `cost_sheet.json` and `cost_rider_by_hour.csv`:
- **Net Revenue (primary):** `0.22 × (GMV − discount) + delivery_fee`
- **Rider Cost:** `₹58` (00–03 IST), `₹42` (04–05, 22–23 IST), `₹34` (06–21 IST)
- **Packaging Cost:** `₹7` per delivered order
- **Night Store Operating Cost:** `₹2,300` per night-enabled store per post-launch night (`16 × 56 = 896` store-nights = `₹20,60,800`), explicitly built via a `CROSS JOIN` calendar grid so zero-order store-nights are never dropped. Allocated evenly across that store-night's delivered night orders.
- **Contribution Margin:** `Net Revenue − Rider Cost − Packaging Cost − Allocated Night Store Cost`.
- **Sensitivity checks:** We also report (1) refund-adjusted CM (`0.22 × (GMV − refund − discount) + delivery_fee − costs`) and (2) worst-case full-refund CM (deducting 100% of `refund_amount`).

## 3. Experiment Analysis Methodology
- **Unit of randomization:** Customer (`customer_id`), assigned 2026-09-28.
- **Primary estimand:** Intention-to-Treat (ITT) difference and % lift in night delivered orders per **assigned user** (`n = 42,000`: 21,098 `free_delivery`, 20,902 `control`).
- **Balance & integrity:** Chi-square SRM test (50/50 split), chi-square city distribution test, Welch t-tests on pre-launch tenure/orders/GMV/CM, and fee-compliance audit.
- **Inference:** Welch two-sample t-test, Mann-Whitney U (non-parametric robustness), two-proportion z-test (conversion/repeat rates), 4,000-resample non-parametric bootstrap 95% CIs (seed 42), and customer-clustered OLS standard errors for order-level metrics (`AOV`, `CM/order`) and weekly novelty interaction tests (`night_orders ~ treat * week_idx`).

## 4. Forecasting Methodology
- Daily night delivered orders across 56 post-launch days (`2026-09-28` to `2026-11-22`).
- Strict time-based validation split: train W9–W14 (42 days), validate W15–W16 (14 days).
- Models compared via MAE, RMSE, and MAPE: Seasonal Naive (t−7), 14-day Moving Average, Damped Additive Holt-Winters (`s=7`), and Trend + Day-of-Week OLS.
- Winning model refit on all 56 days to forecast 28 days ahead with residual-based 95% prediction intervals widened by `√(1 + h/28)`.
