-- ============================================================================
-- File: sql/03_category_and_emi_analytics.sql
-- Purpose: Item-Grain Category Pareto, Confounding Quality Check & EMI Impact
-- Concepts: DENSE_RANK(), Cumulative Pareto Window Sum, Conditional Aggregation
-- Read-only analytical SQL (SELECT / WITH only, NULLIF safe division)
-- ============================================================================

-- Query 3A: Top 15 Categories Pareto Analysis (Exact Item-Level Grain)
-- Prevents multi-category order distortion (780 orders contain 2+ categories)
WITH item_enriched AS (
    SELECT
        dp.product_category_en AS category,
        fi.order_id,
        fi.price,
        fi.freight_value,
        fi.total_item_value,
        fo.review_score,
        fo.late_delivery_rate,
        fo.delivery_lead_time_avg,
        fo.item_qty
    FROM read_csv_auto('data/processed/star_schema/fact_order_items.csv') fi
    LEFT JOIN read_csv_auto('data/processed/star_schema/dim_products.csv') dp
        ON fi.product_id = dp.product_id
    LEFT JOIN read_csv_auto('data/processed/star_schema/fact_orders.csv') fo
        ON fi.order_id = fo.order_id
),
cat_agg AS (
    SELECT
        COALESCE(category, 'uncategorized') AS category,
        COUNT(DISTINCT order_id) AS unique_orders,
        COUNT(*) AS items_sold,
        ROUND(SUM(total_item_value), 2) AS total_gmv_brl,
        ROUND(AVG(review_score), 2) AS avg_review_score,
        ROUND(AVG(CASE WHEN late_delivery_rate = 0 THEN review_score END), 2) AS ontime_avg_review,
        ROUND(AVG(CASE WHEN late_delivery_rate = 1 THEN review_score END), 2) AS late_avg_review,
        ROUND(AVG(late_delivery_rate) * 100.0, 2) AS late_delivery_pct,
        ROUND(AVG(item_qty), 2) AS avg_items_per_order
    FROM item_enriched
    GROUP BY 1
),
pareto AS (
    SELECT
        DENSE_RANK() OVER (ORDER BY total_gmv_brl DESC) AS gmv_rank,
        category,
        unique_orders,
        items_sold,
        total_gmv_brl,
        ROUND(total_gmv_brl * 100.0 / NULLIF(SUM(total_gmv_brl) OVER (), 0), 2) AS gmv_share_pct,
        ROUND(
            SUM(total_gmv_brl) OVER (ORDER BY total_gmv_brl DESC) * 100.0
            / NULLIF(SUM(total_gmv_brl) OVER (), 0),
            2
        ) AS cumulative_gmv_share_pct,
        avg_review_score,
        ontime_avg_review,
        late_avg_review,
        late_delivery_pct,
        avg_items_per_order
    FROM cat_agg
)
SELECT *
FROM pareto
WHERE gmv_rank <= 15
ORDER BY gmv_rank;

-- Query 3B: Credit Card EMI Installment Tiers vs. AOV Lift & Revenue Share
WITH cc_tiers AS (
    SELECT
        installment_tier,
        COUNT(DISTINCT order_id) AS orders,
        ROUND(SUM(net_revenue), 2) AS total_revenue_brl,
        ROUND(AVG(net_revenue), 2) AS aov_brl,
        ROUND(MEDIAN(net_revenue), 2) AS median_order_brl,
        ROUND(AVG(review_score), 2) AS avg_review_score,
        ROUND(AVG(late_delivery_rate) * 100.0, 2) AS late_delivery_pct
    FROM read_csv_auto('data/processed/star_schema/fact_orders.csv')
    WHERE payment_type = 'credit_card'
    GROUP BY installment_tier
)
SELECT
    installment_tier,
    orders,
    ROUND(orders * 100.0 / NULLIF(SUM(orders) OVER (), 0), 2) AS order_share_pct,
    total_revenue_brl,
    ROUND(total_revenue_brl * 100.0 / NULLIF(SUM(total_revenue_brl) OVER (), 0), 2) AS revenue_share_pct,
    aov_brl,
    median_order_brl,
    ROUND(
        aov_brl / NULLIF(FIRST_VALUE(aov_brl) OVER (ORDER BY aov_brl ASC), 0),
        2
    ) AS aov_vs_1x_multiplier,
    avg_review_score,
    late_delivery_pct
FROM cc_tiers
ORDER BY aov_brl ASC;
