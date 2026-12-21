-- ============================================================================
-- File: sql/02_revenue_and_delivery_sla.sql
-- Purpose: Monthly Revenue Velocity, Window Functions & Delivery Delay Cliff
-- Concepts: CTEs, LAG() MoM Growth, Rolling 3M Moving Avg, Cumulative GMV
-- Read-only analytical SQL (SELECT / WITH only, NULLIF safe division)
-- ============================================================================

-- Query 2A: Monthly Revenue Trend, MoM Growth % & 3-Month Rolling GMV
-- Filters to the 20 Full Active Months (2017-01 to 2018-08) to avoid edge bias
WITH monthly_base AS (
    SELECT
        order_month,
        COUNT(DISTINCT order_id) AS delivered_orders,
        ROUND(SUM(net_revenue), 2) AS monthly_gmv_brl,
        ROUND(AVG(net_revenue), 2) AS aov_brl,
        ROUND(AVG(late_delivery_rate) * 100.0, 2) AS late_delivery_pct,
        ROUND(AVG(review_score), 2) AS avg_review_score
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv')
    WHERE month_completeness = 'Full Active (2017-01..2018-08)'
    GROUP BY order_month
)
SELECT
    order_month,
    delivered_orders,
    monthly_gmv_brl,
    ROUND(
        (monthly_gmv_brl - LAG(monthly_gmv_brl) OVER (ORDER BY order_month)) * 100.0
        / NULLIF(LAG(monthly_gmv_brl) OVER (ORDER BY order_month), 0),
        2
    ) AS mom_gmv_growth_pct,
    ROUND(
        AVG(monthly_gmv_brl) OVER (
            ORDER BY order_month
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS rolling_3m_avg_gmv_brl,
    ROUND(
        SUM(monthly_gmv_brl) OVER (ORDER BY order_month),
        2
    ) AS cumulative_gmv_brl,
    late_delivery_pct,
    avg_review_score
FROM monthly_base
ORDER BY order_month;

-- Query 2B: Delivery Delay Cliff vs. Review Score & 1-Star Risk Concentration
WITH delay_buckets AS (
    SELECT
        CASE
            WHEN delivery_delay_avg <= -10 THEN '1. Very Early (>10d early)'
            WHEN delivery_delay_avg <= -5  THEN '2. Early (5-10d early)'
            WHEN delivery_delay_avg <= 0   THEN '3. On-Time (0-5d early)'
            WHEN delivery_delay_avg <= 3   THEN '4. Slightly Late (1-3d)'
            WHEN delivery_delay_avg <= 7   THEN '5. Moderately Late (4-7d)'
            WHEN delivery_delay_avg <= 14  THEN '6. Severely Late (8-14d)'
            ELSE '7. Extreme Delay (15+d)'
        END AS delay_bucket,
        review_score,
        delivery_delay_avg
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv')
    WHERE delivery_delay_avg IS NOT NULL
      AND review_score IS NOT NULL
)
SELECT
    delay_bucket,
    COUNT(*) AS orders,
    ROUND(COUNT(*) * 100.0 / NULLIF(SUM(COUNT(*)) OVER (), 0), 2) AS order_share_pct,
    ROUND(AVG(review_score), 2) AS avg_review_score,
    ROUND(AVG(CASE WHEN review_score = 1 THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS one_star_rate_pct,
    ROUND(AVG(CASE WHEN review_score = 5 THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS five_star_rate_pct,
    ROUND(AVG(delivery_delay_avg), 2) AS avg_delay_days
FROM delay_buckets
GROUP BY delay_bucket
ORDER BY delay_bucket;

-- Query 2C: Non-Delivered Operational Loss Breakdown (Excluded Non-Delivered Orders)
SELECT
    order_status,
    COUNT(DISTINCT order_id) AS excluded_orders,
    ROUND(SUM(payment_value), 2) AS payment_value_at_risk_brl,
    ROUND(
        SUM(payment_value) * 100.0 / NULLIF(SUM(SUM(payment_value)) OVER (), 0),
        2
    ) AS share_of_excluded_value_pct
FROM read_csv_auto('data/processed/star_schema/fact_non_delivered_orders.csv')
GROUP BY order_status
ORDER BY excluded_orders DESC;
