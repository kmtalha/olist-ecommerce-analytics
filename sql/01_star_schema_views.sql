-- ============================================================================
-- File: sql/01_star_schema_views.sql
-- Purpose: Star Schema Relational Modeling & Fan-Out-Free Order Grain (DuckDB)
-- Concepts: Multi-CTE Star Schema, ROW_NUMBER() Deduplication, Accounting Audit
-- Read-only analytical SQL (SELECT / WITH only, NULLIF safe division)
-- ============================================================================

-- Query 1A: Deduplicated Star Schema FactOrders Preview (Zero Fan-Out Risk)
-- Problem solved: 547 Olist orders have multiple review records. Joining raw
-- reviews directly to orders duplicates GMV. ROW_NUMBER() keeps 1 latest review.
WITH reviews_dedup AS (
    SELECT
        order_id,
        review_score,
        review_creation_date,
        review_answer_timestamp,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY review_answer_timestamp DESC NULLS LAST,
                     review_creation_date DESC NULLS LAST,
                     review_id DESC
        ) AS rn
    FROM read_csv_auto('data/raw/olist_order_reviews_dataset.csv')
),
items_agg AS (
    SELECT
        order_id,
        COUNT(*) AS item_qty,
        ROUND(SUM(price), 2) AS item_revenue,
        ROUND(SUM(freight_value), 2) AS freight_value,
        ROUND(SUM(price + freight_value), 2) AS net_revenue
    FROM read_csv_auto('data/raw/olist_order_items_dataset.csv')
    GROUP BY order_id
),
payments_agg AS (
    SELECT
        order_id,
        ROUND(SUM(payment_value), 2) AS total_payment_value,
        MAX(CASE WHEN payment_installments = 0 THEN 1 ELSE payment_installments END) AS max_installments
    FROM read_csv_auto('data/raw/olist_order_payments_dataset.csv')
    GROUP BY order_id
),
fact_orders_star AS (
    SELECT
        o.order_id,
        CAST(o.order_purchase_timestamp AS DATE) AS order_purchase_date,
        c.customer_unique_id,
        c.customer_state,
        ia.item_qty,
        ia.item_revenue,
        ia.freight_value,
        ia.net_revenue,
        COALESCE(pa.total_payment_value, ia.net_revenue) AS payment_value,
        COALESCE(pa.max_installments, 1) AS installments,
        r.review_score,
        ROUND(
            date_diff('second', o.order_estimated_delivery_date, o.order_delivered_customer_date) / 86400.0,
            2
        ) AS delivery_delay_days
    FROM read_csv_auto('data/raw/olist_orders_dataset.csv') o
    INNER JOIN read_csv_auto('data/raw/olist_customers_dataset.csv') c
        ON o.customer_id = c.customer_id
    INNER JOIN items_agg ia
        ON o.order_id = ia.order_id
    LEFT JOIN payments_agg pa
        ON o.order_id = pa.order_id
    LEFT JOIN reviews_dedup r
        ON o.order_id = r.order_id AND r.rn = 1
    WHERE o.order_status = 'delivered'
)
SELECT
    COUNT(DISTINCT order_id) AS delivered_orders,
    COUNT(DISTINCT customer_unique_id) AS unique_buyers,
    ROUND(SUM(net_revenue), 2) AS total_delivered_gmv_brl,
    ROUND(SUM(item_revenue), 2) AS total_item_revenue_brl,
    ROUND(SUM(freight_value), 2) AS total_freight_brl,
    ROUND(SUM(freight_value) * 100.0 / NULLIF(SUM(net_revenue), 0), 2) AS freight_share_pct,
    ROUND(AVG(review_score), 2) AS avg_review_score
FROM fact_orders_star;

-- Query 1B: Star Schema Cross-Grain Accounting Reconciliation Check
-- Verifies FactOrders GMV == FactOrderItems GMV (target diff = 0.00 BRL)
WITH ord_tot AS (
    SELECT ROUND(SUM(net_revenue), 2) AS orders_gmv
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv')
),
item_tot AS (
    SELECT ROUND(SUM(total_item_value), 2) AS items_gmv
    FROM read_csv_auto('data/processed/star_schema/fact_order_items.csv')
),
pay_tot AS (
    SELECT ROUND(SUM(payment_value), 2) AS payments_total
    FROM read_csv_auto('data/processed/star_schema/fact_payments.csv')
)
SELECT
    o.orders_gmv,
    i.items_gmv,
    ROUND(o.orders_gmv - i.items_gmv, 2) AS orders_vs_items_diff_brl,
    p.payments_total,
    ROUND((p.payments_total - o.orders_gmv) * 100.0 / NULLIF(o.orders_gmv, 0), 4) AS payments_variance_pct
FROM ord_tot o
CROSS JOIN item_tot i
CROSS JOIN pay_tot p;
