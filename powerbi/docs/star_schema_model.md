# Power BI Star Schema Architecture — Olist Brazilian E-Commerce

## 1. Entity-Relationship Diagram (Star Schema)

```mermaid
erDiagram
    DimDate ||--o{ FactOrders : "1:M (full_date -> order_purchase_date)"
    DimCustomers ||--o{ FactOrders : "1:M (customer_id)"
    FactOrders ||--o{ FactOrderItems : "1:M (order_id)"
    FactOrders ||--o{ FactPayments : "1:M (order_id)"
    FactOrders ||--o| FactReviews : "1:0..1 (order_id)"
    DimProducts ||--o{ FactOrderItems : "1:M (product_id)"
    DimSellers ||--o{ FactOrderItems : "1:M (seller_id)"
    DimGeolocation ||--o{ DimCustomers : "1:M (zip_code_prefix)"
```

## 2. Table Roles & Grain

| Table | Role | File Path | Grain | Verified Rows |
| :--- | :--- | :--- | :--- | ---: |
| `FactOrders` | Primary Fact (PBIP Loaded) | `analysis/cleaned_data.csv` / `analysis/star_schema/fact_orders.csv` | 1 row per delivered `order_id` | 96,478 |
| `FactOrderItems` | Detail Fact | `analysis/star_schema/fact_order_items.csv` | 1 row per delivered `(order_id, order_item_id)` | 110,197 |
| `FactPayments` | Payment Fact | `analysis/star_schema/fact_payments.csv` | 1 row per delivered `(order_id, payment_sequential)` | 100,756 |
| `FactReviews` | Review Fact (Deduped) | `analysis/star_schema/fact_reviews.csv` | 1 latest review per delivered `order_id` | 95,832 |
| `FactNonDelivered` | Exception Fact | `analysis/star_schema/fact_non_delivered_orders.csv` | 1 row per excluded non-delivered `order_id` | 2,963 |
| `DimDate` | Date Dimension (Marked as Date Table) | Generated via TMDL + `analysis/star_schema/dim_date.csv` | 1 row per calendar day (`2016-09-15`..`2018-08-29`) | 714 |
| `DimCustomers` | Customer Dimension (PII Masked) | `analysis/star_schema/dim_customers.csv` | 1 row per masked `customer_id` (`customer_unique_id` attribute) | 99,441 |
| `DimProducts` | Product Dimension | `analysis/star_schema/dim_products.csv` | 1 row per `product_id` (English category + Top 15 group) | 32,951 |
| `DimSellers` | Seller Dimension (PII Masked) | `analysis/star_schema/dim_sellers.csv` | 1 row per masked `seller_id` | 3,095 |
| `DimGeolocation` | Geo Lookup (PII Masked Zip) | `analysis/star_schema/dim_geolocation.csv` | 1 row per masked `zip_code_prefix` (median lat/lng) | 19,015 |

## 3. Relationship Rules
- All relationships use **Single-Direction (`oneDirection`)** cross-filtering from Dimensions (`1`) → Facts (`*`) to avoid circular dependencies and performance penalties.
- `DimDate[Date]` is marked as the official **Date Table** (`dataCategory: Time`) and sorted by `YearMonthSort = YEAR([Date]) * 100 + MONTH([Date])` so multi-year chronological axis sorting works cleanly across `2016–2018`.
- `customer_id`, `customer_unique_id`, `seller_id`, and `zip_code_prefix` are masked with a deterministic session salted SHA-256 hash (`MASKED_<12-hex>`) so joins stay 100% referentially intact with zero PII exposure.
