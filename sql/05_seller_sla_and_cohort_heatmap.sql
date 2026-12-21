-- ============================================================================
-- File: sql/05_seller_sla_and_cohort_heatmap.sql
-- Purpose: Seller-Level Delivery SLA Bottlenecks & Monthly Acquisition Cohorts
-- Concepts: Multi-Fact Joins, Window Share %, DATE_TRUNC() Cohort Indexing
-- Read-only analytical SQL (SELECT / WITH only, NULLIF safe division)
-- ============================================================================

-- Query 5A: Top 15 High-Volume Sellers with Highest Late Delivery Rates (>= 50 orders)
-- Pinpoints operational bottlenecks where seller SLA audits yield highest ROI
WITH seller_orders AS (
    SELECT DISTINCT
        fi.seller_id,
        fi.order_id,
        fo.late_delivery_rate,
        fo.review_score,
        fo.delivery_lead_time_avg
    FROM read_csv_auto('data/processed/star_schema/fact_order_items.csv') fi
    INNER JOIN read_csv_auto('data/processed/star_schema/fact_orders.csv') fo
        ON fi.order_id = fo.order_id
),
seller_gmv AS (
    SELECT
        seller_id,
        ROUND(SUM(total_item_value), 2) AS seller_gmv_brl
    FROM read_csv_auto('data/processed/star_schema/fact_order_items.csv')
    GROUP BY seller_id
),
seller_rollup AS (
    SELECT
        so.seller_id,
        ds.seller_state,
        COUNT(DISTINCT so.order_id) AS delivered_orders,
        sg.seller_gmv_brl,
        COUNT(*) FILTER (WHERE so.late_delivery_rate = 1) AS late_orders,
        ROUND(AVG(so.late_delivery_rate) * 100.0, 2) AS late_delivery_pct,
        ROUND(AVG(so.delivery_lead_time_avg), 2) AS avg_lead_time_days,
        ROUND(AVG(so.review_score), 2) AS avg_review_score
    FROM seller_orders so
    LEFT JOIN seller_gmv sg ON so.seller_id = sg.seller_id
    LEFT JOIN read_csv_auto('data/processed/star_schema/dim_sellers.csv') ds
        ON so.seller_id = ds.seller_id
    GROUP BY so.seller_id, ds.seller_state, sg.seller_gmv_brl
    HAVING COUNT(DISTINCT so.order_id) >= 50
)
SELECT
    DENSE_RANK() OVER (ORDER BY late_delivery_pct DESC, late_orders DESC) AS risk_rank,
    seller_id,
    seller_state,
    delivered_orders,
    seller_gmv_brl,
    late_orders,
    late_delivery_pct,
    avg_lead_time_days,
    avg_review_score
FROM seller_rollup
ORDER BY risk_rank ASC
LIMIT 15;

-- Query 5B: Monthly Acquisition Cohort Retention Matrix (Months 0 to 6)
-- Tracks what % of buyers acquired in each full active 2017-2018 month return in M+1..M+6
WITH buyer_months AS (
    SELECT DISTINCT
        customer_unique_id,
        DATE_TRUNC('month', CAST(order_purchase_date AS DATE)) AS order_month
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv')
    WHERE month_completeness = 'Full Active (2017-01..2018-08)'
),
first_month AS (
    SELECT
        customer_unique_id,
        MIN(order_month) AS cohort_month
    FROM buyer_months
    GROUP BY customer_unique_id
),
cohort_activity AS (
    SELECT
        fm.cohort_month,
        date_diff('month', fm.cohort_month, bm.order_month) AS month_index,
        COUNT(DISTINCT bm.customer_unique_id) AS active_buyers
    FROM buyer_months bm
    INNER JOIN first_month fm ON bm.customer_unique_id = fm.customer_unique_id
    WHERE date_diff('month', fm.cohort_month, bm.order_month) BETWEEN 0 AND 6
    GROUP BY 1, 2
),
cohort_sizes AS (
    SELECT cohort_month, active_buyers AS cohort_size
    FROM cohort_activity
    WHERE month_index = 0
)
SELECT
    strftime(cs.cohort_month, '%Y-%m') AS cohort_month,
    cs.cohort_size,
    ROUND(COALESCE(MAX(CASE WHEN ca.month_index = 1 THEN ca.active_buyers END), 0) * 100.0 / NULLIF(cs.cohort_size, 0), 2) AS m1_ret_pct,
    ROUND(COALESCE(MAX(CASE WHEN ca.month_index = 2 THEN ca.active_buyers END), 0) * 100.0 / NULLIF(cs.cohort_size, 0), 2) AS m2_ret_pct,
    ROUND(COALESCE(MAX(CASE WHEN ca.month_index = 3 THEN ca.active_buyers END), 0) * 100.0 / NULLIF(cs.cohort_size, 0), 2) AS m3_ret_pct,
    ROUND(COALESCE(MAX(CASE WHEN ca.month_index = 4 THEN ca.active_buyers END), 0) * 100.0 / NULLIF(cs.cohort_size, 0), 2) AS m4_ret_pct,
    ROUND(COALESCE(MAX(CASE WHEN ca.month_index = 5 THEN ca.active_buyers END), 0) * 100.0 / NULLIF(cs.cohort_size, 0), 2) AS m5_ret_pct,
    ROUND(COALESCE(MAX(CASE WHEN ca.month_index = 6 THEN ca.active_buyers END), 0) * 100.0 / NULLIF(cs.cohort_size, 0), 2) AS m6_ret_pct
FROM cohort_sizes cs
LEFT JOIN cohort_activity ca ON cs.cohort_month = ca.cohort_month
GROUP BY cs.cohort_month, cs.cohort_size
ORDER BY cs.cohort_month;
