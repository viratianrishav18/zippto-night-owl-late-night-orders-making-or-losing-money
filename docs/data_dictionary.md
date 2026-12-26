# Data Dictionary — Zippto Night Owl Analytics

## Source Files (`data/raw/extracted/`)

| File | Rows | Key Columns | Description |
|---|---:|---|---|
| `orders.csv` | 340,249 | `order_id` | Raw order and refund event rows across 16 weeks (2026-08-03 to 2026-11-22 IST) with mixed UTC/IST timestamps, city spelling variants, duplicate rows, and QA test orders. |
| `customers.csv` | 42,000 | `customer_id` | Registered customer dimension with canonical `city` and `signup_date`. |
| `stores.csv` | 28 | `store_id` | Store dimension (7 stores per city; 4 `night_enabled = True` per city = 16 night-enabled stores). |
| `riders.csv` | 240 | `rider_id` | Rider fleet dimension (60 riders per city). |
| `experiment_assignment.csv` | 42,000 | `customer_id` | Randomized assignment (`free_delivery` vs `control`) for all 42,000 customers on `2026-09-28`. |
| `cost_rider_by_hour.csv` | 24 | `hour` | Hourly rider payout per delivered order (₹58 for 00–03, ₹42 for 04–05 & 22–23, ₹34 for 06–21). |
| `cost_sheet.json` | 1 obj | — | `gross_margin_on_goods = 0.22`, `packaging_cost_per_order = 7.0`, `night_store_cost_per_store_per_night_inr = 2300.0`. |

## DuckDB Analytical Schema (`data/processed/zippto.duckdb`)

| Table / View | Grain | Rows | Description |
|---|---|---:|---|
| `raw_orders_staged` | Raw row | 340,249 | All raw rows with parsed audit flags (`is_utc_raw`, `created_at_ist`, `city_clean`, `is_duplicate_order_id`, `is_test_order`, `is_refund_row`, `exclusion_reason`). |
| `fact_orders` | Delivered order | 316,981 | Primary analytical table: deduplicated, non-test `DELIVERED` orders with linked refund amounts, costs, net revenue, and contribution margin. |
| `fact_orders_all_clean` | Non-refund order | 325,642 | Cleaned unique non-test orders including `CANCELLED` (8,661) for operational diagnostics. |
| `fact_refunds` | Refund event | 10,005 | Unique non-test `-R` refund rows linked to original `DELIVERED` orders via `base_order_id`. |
| `fact_experiment_assignments` | Customer | 42,000 | Complete ITT assignment denominator (`free_delivery`: 21,098; `control`: 20,902). |
| `fact_store_operating_costs` | Store × night | 896 | Explicit `CROSS JOIN` of 16 night-enabled stores × 56 post-launch nights (`₹2,300` each = `₹20,60,800`), including zero-order night tracking. |
| `fact_order_costs` | Delivered order | 316,981 | Per-order rider, packaging, and allocated night store operating costs. |
| `dim_customers` | Customer | 42,000 | Customer attributes (`city`, `signup_date`). |
| `dim_stores` | Store | 28 | Store attributes (`city`, `night_enabled`). |
| `dim_riders` | Rider | 240 | Rider attributes (`city`). |
| `dim_calendar` | Date | 112 | Calendar dimension (`2026-08-03` to `2026-11-22`), week numbers (`W1`–`W16`), `is_post_launch`, `post_launch_week`. |
| `dim_rider_cost_by_hour` | Hour (0–23) | 24 | Hourly rider cost schedule. |
| `audit_removed_duplicates` | Removed row | 3,702 | Full audit log of deduplicated rows. |
| `audit_removed_test_orders` | Removed row | 900 | Full audit log of excluded QA test orders. |
| `vw_post_launch_orders` | Delivered order | 173,726 | Convenience view of `fact_orders` filtered to `is_post_launch = TRUE`. |
| `vw_unit_economics_summary` | Period × city × hour band | — | Pre-aggregated unit economics metrics view. |

## Key Derived Fields in `fact_orders`

- `created_at_ist`: Order creation timestamp normalized to Asia/Kolkata (IST, naive).
- `is_night`: `TRUE` iff `order_hour_ist IN (0, 1, 2, 3)`.
- `is_post_launch`: `TRUE` iff `created_at_ist >= '2026-09-28 00:00:00'`.
- `is_on_time`: `TRUE` iff `delivered_minutes <= promised_minutes` (Day promised SLA = 10 min; Night promised SLA = 15 min).
- `refund_amount`: Positive INR value of linked `-R` refund row (`0.0` if not refunded).
- `net_gmv`: `gmv - refund_amount`.
- `net_revenue`: Exact `cost_sheet.json` formula: `0.22 * (gmv - discount) + delivery_fee`.
- `contribution_margin`: `net_revenue - rider_cost_inr - packaging_cost_inr - night_store_cost_allocated_inr`.
- `contribution_margin_refund_adj`: Sensitivity replacing `gmv` with `(gmv - refund_amount)` in the 22% goods margin term.
- `contribution_margin_full_refund`: Worst-case sensitivity deducting 100% of `refund_amount` from net revenue.
