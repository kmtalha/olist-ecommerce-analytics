# Data Cleaning, Assumptions & Quality Reconciliation

## 1. Business Scope & Definitions
- **Currency:** Brazilian Real (`BRL / R$`).
- **Completed Orders Scope:** Primary revenue, delivery SLA, and customer satisfaction KPIs use `delivered` orders (`96,478` of `99,441` raw orders, `97.02%`). Excluded non-delivered orders (`2,963` rows, `2.98%`, `R$ 586,410.35` payment value) are preserved separately in `fact_non_delivered_orders.csv` (`canceled`: 625, `unavailable`: 609, in-flight statuses: 1,729).
- **Net Revenue (GMV):** Olist does not provide product COGS, so `net_revenue` represents Delivered GMV (`item_price + freight_value`), with `item_revenue` (`85.74%`) and `freight_value` (`14.26%`) tracked separately.
- **Repeat Buyer Definition:** Unique `customer_unique_id` with `>= 2` distinct delivered `order_id`s (`2,801 / 93,358 = 3.00%`). Same-day split orders (`853` buyers, `30.45%` of repeats) are flagged separately from multi-day repeat buyers (`2,015`, `2.16%`).
- **Timeframe:** Full delivered window (`2016-09-15` to `2018-08-29`) is kept for totals; monthly trend analysis highlights the 20 complete operating months (`2017-01` to `2018-08`, `96,211` orders = `99.72%`) and flags the 3 partial edge months (`267` orders).

## 2. Data Quality Fixes Applied (`clean_data.py`)
| Check | Count | Handling |
| :--- | ---: | :--- |
| Multi-review orders (fan-out risk) | 547 | Deduplicated to latest review per `order_id` via `ROW_NUMBER()` |
| Delivered orders missing delivery timestamp | 8 | Retained in revenue KPIs; excluded from delay metrics (`NULL`) |
| Delivered orders missing review record | 646 | Retained in revenue KPIs; excluded from review averages (`NULL`) |
| Delivered orders missing payment record | 1 | Imputed from order `net_revenue` |
| Products missing category name | 610 | Imputed as `uncategorized` |
| Untranslated Portuguese categories | 2 | Manually mapped `pc_gamer` and `portable_kitchen_food_preparers` |
| Zero-installment payment rows | 2 | Normalized `0` → `1` |
| Phone-like patterns in review comments | 11 | Redacted via regex; customer/seller IDs & zip prefixes salted SHA-256 hashed |

## 3. Cross-Grain Reconciliation
- `SUM(fact_orders.net_revenue)` = **R$ 15,419,773.75**
- `SUM(fact_order_items.total_item_value)` = **R$ 15,419,773.75** (difference = **R$ 0.00**)
- `SUM(fact_payments.payment_value)` = **R$ 15,422,461.77** (raw source voucher/rounding variance = **0.0174%**)
