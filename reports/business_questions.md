# Zippto Night Owl — Answers to All 12 Business Questions

All queries executed directly against `data/processed/zippto.duckdb` using canonical cleaned definitions:
- **Night:** 00:00–03:59 IST (`order_hour_ist IN (0,1,2,3)`). Everything else is **Day**.
- **Since launch:** `created_at_ist >= 2026-09-28 00:00:00 IST` (Weeks 9–16, 56 days).
- **Primary population:** Cleaned, deduplicated, non-test `DELIVERED` orders.
- **Refunds:** Separate `-R` negative rows linked to original delivered orders by `base_order_id`.
- **Costs:** `cost_sheet.json` (`22%` gross margin on `GMV - discount`, `₹7` packaging, `₹2,300` per night-enabled store per night) and `cost_rider_by_hour.csv`.

## Summary Answer Table

| # | Business Question | Final Numerical Answer |
|---|---|---|
| 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| 2 | Net GMV by city since launch (ranked) | 1. Bengaluru: ₹32,123,771.74 · 2. Mumbai: ₹29,164,027.49 · 3. Gurugram: ₹17,017,372.66 · 4. Hyderabad: ₹16,815,852.52 |
| 3 | Share of orders since launch that are night (%) | **16.89%** (29,343.0 / 173,726) |
| 4 | Average order value (GMV): Night vs Day | Night: **₹475.08** · Day: **₹575.30** |
| 5 | On-time delivery %: Night vs Day | Night: **80.31%** · Day: **66.58%** |
| 6 | Contribution margin / order: Night vs Day | Night: **₹-21.52** · Day: **₹+97.17** |
| 7 | City with most negative CM / night order | **Hyderabad** (**₹-52.14**) |
| 8 | Night repeat rate (2+ night orders) | **85.72%** |
| 9 | Refund rate (refunded GMV / GMV): Night vs Day | Night: **2.72%** · Day: **1.81%** |
| 10 | Duplicate order rows removed | **3,702** |
| 11 | Raw rows with UTC timestamps | **102,224.0** (30.04%) |
| 12 | Experiment night orders/user & lift | Free delivery: **0.7467** · Control: **0.6501** · Lift: **+14.85%** |

---

## Detailed Answers, SQL Queries & Interpretations

### Q1. How many delivered orders are there after cleaning (all 16 weeks)?

**Interpretation:** **316,981** clean delivered orders across all 16 weeks (2026-08-03 to 2026-11-22 IST), down from 340,249 raw rows after removing 3,702 duplicates, 900 test orders, 10,005 linked refund rows, and 8,661 cancelled orders.

```sql
SELECT COUNT(*) AS delivered_orders
FROM fact_orders;
```

| delivered_orders |
| --- |
| 316,981 |

### Q2. What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.

**Interpretation:** Ranked by post-launch net GMV (GMV minus linked refunds): #1 Bengaluru (₹32,123,771.74), #2 Mumbai (₹29,164,027.49), #3 Gurugram (₹17,017,372.66), #4 Hyderabad (₹16,815,852.52).

```sql
SELECT
    RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv - refund_amount), 2) AS net_gmv_inr
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY city
ORDER BY net_gmv_inr DESC;
```

| city_rank | city | delivered_orders | gross_gmv_inr | refunded_gmv_inr | net_gmv_inr |
| --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | 58,749 | 32,768,928.70 | 645,156.96 | 32,123,771.74 |
| 2 | Mumbai | 53,326 | 29,750,190.00 | 586,162.51 | 29,164,027.49 |
| 3 | Gurugram | 31,009 | 17,351,666.92 | 334,294.26 | 17,017,372.66 |
| 4 | Hyderabad | 30,642 | 17,133,019.82 | 317,167.30 | 16,815,852.52 |

### Q3. What share of orders since launch are night orders (%)?

**Interpretation:** **16.89%** (29,343.0 of 173,726 post-launch delivered orders) were placed between 00:00 and 03:59 IST.

```sql
SELECT
    COUNT(*) AS total_orders_post_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM fact_orders
WHERE is_post_launch = TRUE;
```

| total_orders_post_launch | night_orders | night_order_share_pct |
| --- | --- | --- |
| 173,726 | 29,343.00 | 16.89 |

### Q4. What is the average order value (GMV) of night orders and of day orders since launch?

**Interpretation:** Night AOV is **₹475.08** vs Day AOV **₹575.30** (Night is ₹-100.22 per order).

```sql
SELECT
    period_label,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv_inr,
    ROUND(MEDIAN(gmv), 2) AS median_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_inr
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY period_label
ORDER BY period_label DESC;
```

| period_label | orders | avg_gmv_inr | median_gmv_inr | avg_net_gmv_inr |
| --- | --- | --- | --- | --- |
| Night | 29,343 | 475.08 | 429.37 | 462.16 |
| Day | 144,383 | 575.30 | 519.79 | 564.89 |

### Q5. What is the on-time % (delivered within promised minutes) for night and for day orders since launch?

**Interpretation:** Night on-time % is **80.31%** (avg 12.51 min vs 15.00 min promised) vs Day **66.58%** (avg 9.12 min vs 10.00 min promised).

```sql
SELECT
    period_label,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY period_label
ORDER BY period_label DESC;
```

| period_label | orders | on_time_orders | on_time_pct | avg_delivered_min | avg_promised_min |
| --- | --- | --- | --- | --- | --- |
| Night | 29,343 | 23,566.00 | 80.31 | 12.51 | 15.00 |
| Day | 144,383 | 96,136.00 | 66.58 | 9.12 | 10.00 |

### Q6. What is the contribution margin per order for night and for day orders since launch (including store-nights with no orders)?

**Interpretation:** Under the exact `cost_sheet.json` formula (`0.22*(GMV - discount) + delivery_fee - rider - packaging - night_store`), Night CM/order is **₹-21.52** vs Day **₹+97.17**. Sensitivity (refund-adjusted 22% margin loss): Night ₹-24.36 vs Day ₹+94.88. All 896 store-nights (₹2,060,800) are included; 0 zero-order nights occurred.

```sql
WITH period_stats AS (
    SELECT
        period_label,
        COUNT(*) AS orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_inr) AS rider_cost,
        SUM(packaging_cost_inr) AS packaging_cost,
        SUM(night_store_cost_allocated_inr) AS night_store_cost_orders,
        SUM(net_revenue_refund_adj) AS net_revenue_refund_adj,
        SUM(net_revenue_full_refund) AS net_revenue_full_refund
    FROM fact_orders
    WHERE is_post_launch = TRUE
    GROUP BY period_label
),
store_fixed AS (
    SELECT SUM(night_store_cost_inr) AS total_fixed_night_store_cost
    FROM fact_store_operating_costs
)
SELECT
    p.period_label,
    p.orders,
    ROUND(p.net_revenue / p.orders, 2) AS net_rev_per_order,
    ROUND(p.rider_cost / p.orders, 2) AS rider_cost_per_order,
    ROUND(p.packaging_cost / p.orders, 2) AS pkg_cost_per_order,
    ROUND(CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost / p.orders ELSE 0.0 END, 2) AS store_cost_per_order,
    ROUND((p.net_revenue - p.rider_cost - p.packaging_cost - CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost ELSE 0.0 END) / p.orders, 2) AS cm_per_order_inr,
    ROUND((p.net_revenue_refund_adj - p.rider_cost - p.packaging_cost - CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost ELSE 0.0 END) / p.orders, 2) AS cm_per_order_refund_adj_inr,
    ROUND((p.net_revenue_full_refund - p.rider_cost - p.packaging_cost - CASE WHEN p.period_label = 'Night' THEN s.total_fixed_night_store_cost ELSE 0.0 END) / p.orders, 2) AS cm_per_order_full_refund_inr
FROM period_stats p
CROSS JOIN store_fixed s
ORDER BY p.period_label DESC;
```

| period_label | orders | net_rev_per_order | rider_cost_per_order | pkg_cost_per_order | store_cost_per_order | cm_per_order_inr | cm_per_order_refund_adj_inr | cm_per_order_full_refund_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Night | 29,343 | 113.71 | 58.00 | 7.00 | 70.23 | -21.52 | -24.36 | -34.44 |
| Day | 144,383 | 138.99 | 34.81 | 7.00 | 0.00 | 97.17 | 94.88 | 86.76 |

### Q7. Which city has the most negative contribution margin per night order?

**Interpretation:** **Hyderabad** has the most negative contribution margin per night order at **₹-52.14** (₹-263,896.17 total night CM across 5,061 orders).

```sql
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_inr) AS rider_cost,
        SUM(packaging_cost_inr) AS packaging_cost,
        SUM(net_revenue_refund_adj) AS net_revenue_refund_adj
    FROM fact_orders
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY city
),
city_store_costs AS (
    SELECT
        city,
        SUM(night_store_cost_inr) AS total_night_store_cost,
        COUNT(*) AS total_store_nights,
        SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_nights
    FROM fact_store_operating_costs
    GROUP BY city
)
SELECT
    c.city,
    c.night_orders,
    s.total_store_nights,
    s.zero_order_nights,
    ROUND(c.net_revenue / c.night_orders, 2) AS net_rev_per_order,
    ROUND(c.rider_cost / c.night_orders, 2) AS rider_cost_per_order,
    ROUND(s.total_night_store_cost / c.night_orders, 2) AS store_cost_per_order,
    ROUND((c.net_revenue - c.rider_cost - c.packaging_cost - s.total_night_store_cost) / c.night_orders, 2) AS cm_per_night_order_inr,
    ROUND((c.net_revenue_refund_adj - c.rider_cost - c.packaging_cost - s.total_night_store_cost) / c.night_orders, 2) AS cm_per_night_order_refund_adj_inr,
    ROUND(c.net_revenue - c.rider_cost - c.packaging_cost - s.total_night_store_cost, 2) AS total_night_cm_inr
FROM city_orders c
JOIN city_store_costs s ON c.city = s.city
ORDER BY cm_per_night_order_inr ASC;
```

| city | night_orders | total_store_nights | zero_order_nights | net_rev_per_order | rider_cost_per_order | store_cost_per_order | cm_per_night_order_inr | cm_per_night_order_refund_adj_inr | total_night_cm_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hyderabad | 5,061 | 224 | 0.00 | 114.65 | 58.00 | 101.80 | -52.14 | -54.67 | -263,896.17 |
| Gurugram | 5,239 | 224 | 0.00 | 112.68 | 58.00 | 98.34 | -50.65 | -53.49 | -265,379.95 |
| Mumbai | 8,973 | 224 | 0.00 | 113.01 | 58.00 | 57.42 | -9.41 | -12.34 | -84,421.58 |
| Bengaluru | 10,070 | 224 | 0.00 | 114.39 | 58.00 | 51.16 | -1.77 | -4.69 | -17,815.72 |

### Q8. What is the night repeat rate (of customers with >=1 night order since launch, % placing >=2)?

**Interpretation:** **85.72%** (7,687.0 of 8,968 night customers placed 2+ night orders since launch; mean 3.27 night orders/customer).

```sql
WITH user_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM fact_orders
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 2) AS avg_night_orders_per_night_customer
FROM user_night_orders;
```

| night_customers | repeat_night_customers | night_repeat_rate_pct | avg_night_orders_per_night_customer |
| --- | --- | --- | --- |
| 8,968 | 7,687.00 | 85.72 | 3.27 |

### Q9. What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?

**Interpretation:** Night refund rate (refunded GMV / GMV) is **2.72%** (4.62% of orders) vs Day **1.81%** (2.99% of orders).

```sql
SELECT
    period_label,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END), 2) AS refunded_order_pct,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_gmv_pct
FROM fact_orders
WHERE is_post_launch = TRUE
GROUP BY period_label
ORDER BY period_label DESC;
```

| period_label | delivered_orders | refunded_orders | refunded_order_pct | gross_gmv_inr | refunded_gmv_inr | refund_rate_gmv_pct |
| --- | --- | --- | --- | --- | --- | --- |
| Night | 29,343 | 1,357.00 | 4.62 | 13,940,154.26 | 378,998.28 | 2.72 |
| Day | 144,383 | 4,320.00 | 2.99 | 83,063,651.18 | 1,503,782.75 | 1.81 |

### Q10. How many duplicate order rows did you remove?

**Interpretation:** **3,702** duplicate `order_id` rows removed (3,477.0 DELIVERED, 123.0 REFUNDED, 102.0 CANCELLED; 3,685.0 non-test + 17.0 test). All duplicate pairs shared identical IST timestamps (0.0s diff).

```sql
SELECT
    COUNT(*) AS duplicate_order_id_rows_removed,
    SUM(CASE WHEN NOT is_test_order THEN 1 ELSE 0 END) AS non_test_duplicates,
    SUM(CASE WHEN is_test_order THEN 1 ELSE 0 END) AS test_duplicates,
    SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_duplicates,
    SUM(CASE WHEN status = 'REFUNDED' THEN 1 ELSE 0 END) AS refund_duplicates,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_duplicates
FROM audit_removed_duplicates;
```

| duplicate_order_id_rows_removed | non_test_duplicates | test_duplicates | delivered_duplicates | refund_duplicates | cancelled_duplicates |
| --- | --- | --- | --- | --- | --- |
| 3,702 | 3,685.00 | 17.00 | 3,477.00 | 123.00 | 102.00 |

### Q11. How many raw rows have timestamps stamped in UTC?

**Interpretation:** **102,224.0** raw rows (30.04%) were stamped in UTC (`source_system = 'legacy_pos'`, trailing `Z`). All converted to IST (`+05:30`).

```sql
SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) AS utc_stamped_raw_rows,
    SUM(CASE WHEN NOT is_utc_raw THEN 1 ELSE 0 END) AS ist_stamped_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders_staged;
```

| total_raw_rows | utc_stamped_raw_rows | ist_stamped_raw_rows | utc_share_pct |
| --- | --- | --- | --- |
| 340,249 | 102,224.00 | 238,025.00 | 30.04 |

### Q12. Experiment: how many night orders per assigned user did free_delivery and control place since launch, and what is the % lift?

**Interpretation:** `free_delivery`: **0.7467** night orders/assigned user (15,754.0 / 21,098) vs `control`: **0.6501** (13,589.0 / 20,902). Lift = **+14.85%**.

```sql
WITH user_outcomes AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM fact_experiment_assignments e
    LEFT JOIN fact_orders o
      ON e.customer_id = o.customer_id
     AND o.is_post_launch = TRUE
     AND o.is_night = TRUE
    GROUP BY e.customer_id, e.experiment_group
),
arm_summary AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS ordering_users,
        SUM(night_orders)::DOUBLE / COUNT(*) AS night_orders_per_user
    FROM user_outcomes
    GROUP BY experiment_group
)
SELECT
    a.experiment_group,
    a.assigned_users,
    a.total_night_orders,
    a.ordering_users,
    ROUND(a.night_orders_per_user, 4) AS night_orders_per_assigned_user,
    ROUND(100.0 * a.ordering_users / a.assigned_users, 2) AS night_conversion_pct,
    CASE
        WHEN a.experiment_group = 'free_delivery'
        THEN ROUND(100.0 * (a.night_orders_per_user / (SELECT night_orders_per_user FROM arm_summary WHERE experiment_group = 'control') - 1.0), 2)
        ELSE 0.0
    END AS lift_vs_control_pct
FROM arm_summary a
ORDER BY a.experiment_group DESC;
```

| experiment_group | assigned_users | total_night_orders | ordering_users | night_orders_per_assigned_user | night_conversion_pct | lift_vs_control_pct |
| --- | --- | --- | --- | --- | --- | --- |
| free_delivery | 21,098 | 15,754.00 | 4,542.00 | 0.7467 | 21.53 | 14.85 |
| control | 20,902 | 13,589.00 | 4,426.00 | 0.6501 | 21.18 | 0.00 |
