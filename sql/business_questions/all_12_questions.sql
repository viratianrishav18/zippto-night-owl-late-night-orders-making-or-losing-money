-- Zippto Night Owl Analytics: All 12 Official Business Questions
-- Engine: DuckDB


-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders
FROM fact_orders;


-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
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


-- Q3: What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_orders_post_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM fact_orders
WHERE is_post_launch = TRUE;


-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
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


-- Q5: What is the on-time % (delivered within promised minutes) for night and for day orders since launch?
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


-- Q6: What is the contribution margin per order for night and for day orders since launch (including store-nights with no orders)?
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


-- Q7: Which city has the most negative contribution margin per night order?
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


-- Q8: What is the night repeat rate (of customers with >=1 night order since launch, % placing >=2)?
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


-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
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


-- Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) AS duplicate_order_id_rows_removed,
    SUM(CASE WHEN NOT is_test_order THEN 1 ELSE 0 END) AS non_test_duplicates,
    SUM(CASE WHEN is_test_order THEN 1 ELSE 0 END) AS test_duplicates,
    SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_duplicates,
    SUM(CASE WHEN status = 'REFUNDED' THEN 1 ELSE 0 END) AS refund_duplicates,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_duplicates
FROM audit_removed_duplicates;


-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) AS utc_stamped_raw_rows,
    SUM(CASE WHEN NOT is_utc_raw THEN 1 ELSE 0 END) AS ist_stamped_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders_staged;


-- Q12: Experiment: how many night orders per assigned user did free_delivery and control place since launch, and what is the % lift?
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
