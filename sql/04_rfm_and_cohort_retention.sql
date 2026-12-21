-- ============================================================================
-- File: sql/04_rfm_and_cohort_retention.sql
-- Purpose: Customer RFM Segmentation, Inter-Purchase Gap & Matured Cohorts
-- Concepts: NTILE(5) Window Functions, LEAD()/ROW_NUMBER(), Right-Censoring
-- Read-only analytical SQL (SELECT / WITH only, NULLIF safe division)
-- ============================================================================

-- Query 4A: RFM Customer Segmentation on Masked customer_unique_id
-- Snapshot date = max(order_purchase_date) + 1 day (2018-08-30)
WITH snapshot AS (
    SELECT CAST(MAX(order_purchase_date) AS DATE) + INTERVAL 1 DAY AS ref_date
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv')
),
customer_rfm AS (
    SELECT
        fo.customer_unique_id,
        date_diff('day', MAX(CAST(fo.order_purchase_date AS DATE)), s.ref_date) AS recency_days,
        COUNT(DISTINCT fo.order_id) AS frequency,
        ROUND(SUM(fo.net_revenue), 2) AS monetary_brl,
        AVG(fo.review_score) AS avg_review_score
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv') fo
    CROSS JOIN snapshot s
    GROUP BY fo.customer_unique_id, s.ref_date
),
rfm_scored AS (
    SELECT
        customer_unique_id,
        recency_days,
        frequency,
        monetary_brl,
        avg_review_score,
        -- Lower recency_days gets higher R score (5 = most recent)
        NTILE(5) OVER (ORDER BY recency_days DESC, customer_unique_id) AS r_score,
        -- Higher monetary gets higher M score (5 = top spenders)
        NTILE(5) OVER (ORDER BY monetary_brl ASC, customer_unique_id) AS m_score,
        CASE
            WHEN frequency >= 3 THEN 5
            WHEN frequency = 2  THEN 4
            ELSE 1
        END AS f_score
    FROM customer_rfm
),
rfm_labeled AS (
    SELECT
        *,
        CASE
            WHEN frequency >= 2 AND r_score >= 4 AND m_score >= 4 THEN 'Champions'
            WHEN frequency >= 2                                    THEN 'Loyal Repeaters'
            WHEN r_score >= 4 AND m_score >= 4                     THEN 'Recent High-Value'
            WHEN r_score >= 4                                      THEN 'Recent Standard'
            WHEN m_score >= 4                                      THEN 'At-Risk High-Value'
            ELSE 'Hibernating / One-Time'
        END AS rfm_segment
    FROM rfm_scored
)
SELECT
    rfm_segment,
    COUNT(*) AS customers,
    ROUND(COUNT(*) * 100.0 / NULLIF(SUM(COUNT(*)) OVER (), 0), 2) AS customer_share_pct,
    ROUND(SUM(monetary_brl), 2) AS total_revenue_brl,
    ROUND(SUM(monetary_brl) * 100.0 / NULLIF(SUM(SUM(monetary_brl)) OVER (), 0), 2) AS revenue_share_pct,
    ROUND(AVG(recency_days), 1) AS avg_recency_days,
    ROUND(AVG(frequency), 2) AS avg_frequency,
    ROUND(AVG(monetary_brl), 2) AS avg_ltv_brl,
    ROUND(AVG(avg_review_score), 2) AS avg_review_score
FROM rfm_labeled
GROUP BY rfm_segment
ORDER BY total_revenue_brl DESC;

-- Query 4B: Right-Censoring Matured Cohort Repeat Rate (1st Order Late vs On-Time)
-- Evaluates buyers with at least 180 days of observation window (<= 2018-02-28)
WITH ordered_purchases AS (
    SELECT
        customer_unique_id,
        order_id,
        CAST(order_purchase_date AS DATE) AS purchase_date,
        late_delivery_rate,
        ROW_NUMBER() OVER (
            PARTITION BY customer_unique_id
            ORDER BY order_purchase_timestamp ASC, order_id ASC
        ) AS order_seq,
        LEAD(CAST(order_purchase_timestamp AS TIMESTAMP)) OVER (
            PARTITION BY customer_unique_id
            ORDER BY order_purchase_timestamp ASC, order_id ASC
        ) AS next_purchase_ts,
        CAST(order_purchase_timestamp AS TIMESTAMP) AS curr_purchase_ts
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv')
),
buyer_cohort AS (
    SELECT
        customer_unique_id,
        MIN(purchase_date) AS first_order_date,
        MAX(CASE WHEN order_seq = 1 THEN late_delivery_rate END) AS first_order_late,
        COUNT(DISTINCT order_id) AS total_orders,
        COUNT(DISTINCT purchase_date) AS distinct_days,
        MAX(
            CASE
                WHEN order_seq = 1 AND next_purchase_ts IS NOT NULL
                THEN date_diff('second', curr_purchase_ts, next_purchase_ts) / 86400.0
            END
        ) AS days_to_second_order
    FROM ordered_purchases
    GROUP BY customer_unique_id
)
SELECT
    CASE WHEN first_order_late = 1 THEN '1st Order Delayed' ELSE '1st Order On-Time' END AS first_delivery_exp,
    COUNT(*) AS matured_180d_buyers,
    COUNT(*) FILTER (WHERE total_orders >= 2) AS repeat_buyers,
    ROUND(COUNT(*) FILTER (WHERE total_orders >= 2) * 100.0 / NULLIF(COUNT(*), 0), 2) AS repeat_rate_pct,
    ROUND(COUNT(*) FILTER (WHERE distinct_days >= 2) * 100.0 / NULLIF(COUNT(*), 0), 2) AS multiday_repeat_rate_pct,
    ROUND(MEDIAN(days_to_second_order), 2) AS median_days_to_2nd_order
FROM buyer_cohort
WHERE first_order_date <= DATE '2018-02-28'
  AND first_order_late IS NOT NULL
GROUP BY 1
ORDER BY 1;
