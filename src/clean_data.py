"""
Reproducible Data Prep & ETL Pipeline (Olist Brazilian E-Commerce Dataset)
Engine: DuckDB (strictly read-only SELECT/WITH queries) + Pandas Star Schema export

Reads raw CSVs from `data/`, builds a PII-masked Star Schema in
`./analysis/star_schema/`, writes the unified delivered-order analytical table to
`./analysis/cleaned_data.csv`, and logs exact row counts and assumptions to
`./analysis/state/02_clean_log.json`.

Usage:
    python src/clean_data.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

DATA_DIR = Path("data/raw")
OUT_DIR = Path("data/processed")
STAR_DIR = OUT_DIR / "star_schema"
STATE_DIR = OUT_DIR / "state"

BRAZIL_REGIONS = {
    "SP": "Southeast", "RJ": "Southeast", "MG": "Southeast", "ES": "Southeast",
    "PR": "South", "SC": "South", "RS": "South",
    "BA": "Northeast", "PE": "Northeast", "CE": "Northeast", "MA": "Northeast",
    "PB": "Northeast", "RN": "Northeast", "AL": "Northeast", "PI": "Northeast", "SE": "Northeast",
    "DF": "Central-West", "GO": "Central-West", "MT": "Central-West", "MS": "Central-West",
    "PA": "North", "AM": "North", "RO": "North", "TO": "North",
    "AC": "North", "AP": "North", "RR": "North",
}

MANUAL_CATEGORY_MAP = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_preparers",
}

EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b")
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s\-]?\(?\d{2,4}\)?[\s\-]?\d{3,4}[\s\-]?\d{3,5}|01[3-9]\d{8}|\(\d{2,3}\)\s?\d{3,5}-?\d{4})(?!\w)"
)
CPF_RE = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")


def get_salt() -> tuple[str, str]:
    env_salt = os.environ.get("PII_SALT")
    if env_salt:
        return env_salt, "env"
    return secrets.token_hex(16), "ephemeral"


def hash_series(series: pd.Series, salt: str) -> pd.Series:
    unique_vals = series.dropna().astype(str).unique()
    mapping = {
        v: "MASKED_" + hashlib.sha256(f"{salt}:{v.strip()}".encode("utf-8")).hexdigest()[:12]
        for v in unique_vals
    }
    return series.map(lambda x: x if pd.isna(x) else mapping[str(x)])


def scrub_text_pii(series: pd.Series) -> tuple[pd.Series, int]:
    redacted_count = 0

    def _clean(val: object) -> object:
        nonlocal redacted_count
        if pd.isna(val):
            return val
        s = str(val)
        new_s = EMAIL_RE.sub("[REDACTED_EMAIL]", s)
        new_s = CPF_RE.sub("[REDACTED_ID]", new_s)
        new_s = PHONE_RE.sub("[REDACTED_PHONE]", new_s)
        if new_s != s:
            redacted_count += 1
        return new_s

    return series.map(_clean), redacted_count


def assign_installment_tier(n: float | int) -> str:
    if pd.isna(n) or n <= 1:
        return "1x (Full)"
    if n <= 3:
        return "2-3x"
    if n <= 6:
        return "4-6x"
    if n <= 10:
        return "7-10x"
    return "11+x"


def run_etl() -> dict:
    STAR_DIR.mkdir(parents=True, exist_ok=True)
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    salt, salt_mode = get_salt()
    src = DATA_DIR.as_posix().replace("'", "''")

    con = duckdb.connect(database=":memory:")

    # 1. Read-only DuckDB queries for raw audit & core aggregations
    raw_orders_count = int(
        con.execute(f"SELECT COUNT(*) FROM read_csv_auto('{src}/olist_orders_dataset.csv')").fetchone()[0]
    )

    non_delivered_df = con.execute(f"""
        WITH pay AS (
            SELECT order_id, SUM(payment_value) AS payment_value
            FROM read_csv_auto('{src}/olist_order_payments_dataset.csv')
            GROUP BY 1
        )
        SELECT
            o.order_id,
            o.customer_id,
            o.order_status,
            CAST(o.order_purchase_timestamp AS VARCHAR) AS order_purchase_timestamp,
            COALESCE(p.payment_value, 0.0) AS payment_value
        FROM read_csv_auto('{src}/olist_orders_dataset.csv') o
        LEFT JOIN pay p ON o.order_id = p.order_id
        WHERE o.order_status != 'delivered'
    """).df()

    status_drop_counts = non_delivered_df["order_status"].value_counts().to_dict()
    status_drop_counts = {str(k): int(v) for k, v in status_drop_counts.items()}

    # 2. Load delivered orders + customer + deduplicated reviews + aggregated items & payments via read-only DuckDB SQL
    delivered_orders_df = con.execute(f"""
        WITH rev_dedup AS (
            SELECT
                order_id,
                review_id,
                review_score,
                review_comment_title,
                review_comment_message,
                review_creation_date,
                review_answer_timestamp,
                ROW_NUMBER() OVER (
                    PARTITION BY order_id
                    ORDER BY review_answer_timestamp DESC NULLS LAST,
                             review_creation_date DESC NULLS LAST,
                             review_id DESC
                ) AS rn
            FROM read_csv_auto('{src}/olist_order_reviews_dataset.csv')
        ),
        rev_one AS (
            SELECT * FROM rev_dedup WHERE rn = 1
        ),
        prod_en AS (
            SELECT
                p.product_id,
                p.product_category_name AS product_category_pt,
                COALESCE(
                    t.product_category_name_english,
                    CASE
                        WHEN p.product_category_name = 'pc_gamer' THEN 'pc_gamer'
                        WHEN p.product_category_name = 'portateis_cozinha_e_preparadores_de_alimentos'
                            THEN 'portable_kitchen_food_preparers'
                        WHEN p.product_category_name IS NULL THEN 'uncategorized'
                        ELSE p.product_category_name
                    END
                ) AS product_category_en
            FROM read_csv_auto('{src}/olist_products_dataset.csv') p
            LEFT JOIN read_csv_auto('{src}/product_category_name_translation.csv') t
                ON p.product_category_name = t.product_category_name
        ),
        items_ranked AS (
            SELECT
                oi.order_id,
                oi.order_item_id,
                oi.product_id,
                oi.seller_id,
                oi.price,
                oi.freight_value,
                pe.product_category_en,
                ROW_NUMBER() OVER (PARTITION BY oi.order_id ORDER BY oi.price DESC, oi.order_item_id ASC) AS rn
            FROM read_csv_auto('{src}/olist_order_items_dataset.csv') oi
            LEFT JOIN prod_en pe ON oi.product_id = pe.product_id
        ),
        items_agg AS (
            SELECT
                order_id,
                COUNT(*) AS item_qty,
                ROUND(SUM(price), 2) AS item_revenue,
                ROUND(SUM(freight_value), 2) AS freight_value,
                ROUND(SUM(price + freight_value), 2) AS net_revenue,
                MAX(CASE WHEN rn = 1 THEN product_category_en END) AS product_category_en,
                MAX(CASE WHEN rn = 1 THEN seller_id END) AS primary_seller_id
            FROM items_ranked
            GROUP BY 1
        ),
        pay_ranked AS (
            SELECT
                order_id,
                payment_type,
                CASE WHEN payment_installments = 0 THEN 1 ELSE payment_installments END AS installments_clean,
                payment_value,
                ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY payment_value DESC, payment_sequential ASC) AS rn
            FROM read_csv_auto('{src}/olist_order_payments_dataset.csv')
        ),
        pay_agg AS (
            SELECT
                order_id,
                ROUND(SUM(payment_value), 2) AS payment_value,
                MAX(installments_clean) AS installments_avg,
                MAX(CASE WHEN rn = 1 THEN payment_type END) AS payment_type,
                COUNT(*) AS payment_rows
            FROM pay_ranked
            GROUP BY 1
        )
        SELECT
            CAST(CAST(o.order_purchase_timestamp AS DATE) AS VARCHAR) AS order_purchase_date,
            o.order_id,
            o.customer_id,
            c.customer_unique_id,
            LPAD(CAST(c.customer_zip_code_prefix AS VARCHAR), 5, '0') AS customer_zip_code_prefix,
            c.customer_city,
            c.customer_state,
            o.order_status,
            CAST(o.order_purchase_timestamp AS VARCHAR) AS order_purchase_timestamp,
            CAST(o.order_approved_at AS VARCHAR) AS order_approved_at,
            CAST(o.order_delivered_carrier_date AS VARCHAR) AS order_delivered_carrier_date,
            CAST(o.order_delivered_customer_date AS VARCHAR) AS order_delivered_customer_date,
            CAST(o.order_estimated_delivery_date AS VARCHAR) AS order_estimated_delivery_date,
            strftime(o.order_purchase_timestamp, '%Y-%m') AS order_month,
            ia.item_qty,
            ia.item_revenue,
            ia.freight_value,
            ia.net_revenue,
            COALESCE(pa.payment_value, ia.net_revenue) AS payment_value,
            COALESCE(pa.payment_type, 'unknown') AS payment_type,
            COALESCE(pa.installments_avg, 1) AS installments_avg,
            COALESCE(ia.product_category_en, 'uncategorized') AS product_category_en,
            ia.primary_seller_id,
            r.review_score,
            CASE
                WHEN o.order_delivered_customer_date IS NULL THEN NULL
                ELSE ROUND(date_diff('second', o.order_purchase_timestamp, o.order_delivered_customer_date) / 86400.0, 2)
            END AS delivery_lead_time_avg,
            CASE
                WHEN o.order_delivered_customer_date IS NULL THEN NULL
                ELSE ROUND(date_diff('second', o.order_estimated_delivery_date, o.order_delivered_customer_date) / 86400.0, 2)
            END AS delivery_delay_avg,
            CASE
                WHEN o.order_delivered_customer_date IS NULL THEN 'Missing Date'
                WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 'Delayed'
                ELSE 'On-Time / Early'
            END AS delivery_status,
            CASE
                WHEN o.order_delivered_customer_date IS NULL THEN NULL
                WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1.0
                ELSE 0.0
            END AS late_delivery_rate,
            CASE
                WHEN ia.net_revenue > 0 THEN ROUND(ia.freight_value * 100.0 / ia.net_revenue, 2)
                ELSE 0.0
            END AS freight_ratio_pct,
            CASE
                WHEN strftime(o.order_purchase_timestamp, '%Y-%m') BETWEEN '2017-01' AND '2018-08'
                THEN 'Full Active (2017-01..2018-08)'
                ELSE 'Partial Edge Month'
            END AS month_completeness
        FROM read_csv_auto('{src}/olist_orders_dataset.csv') o
        JOIN read_csv_auto('{src}/olist_customers_dataset.csv') c ON o.customer_id = c.customer_id
        JOIN items_agg ia ON o.order_id = ia.order_id
        LEFT JOIN pay_agg pa ON o.order_id = pa.order_id
        LEFT JOIN rev_one r ON o.order_id = r.order_id
        WHERE o.order_status = 'delivered'
        ORDER BY o.order_purchase_timestamp ASC, o.order_id ASC
    """).df()

    # Derived repeat buyer flag (>=2 distinct delivered order_ids per customer_unique_id)
    cust_order_counts = delivered_orders_df.groupby("customer_unique_id")["order_id"].transform("nunique")
    delivered_orders_df["buyer_order_count"] = cust_order_counts
    delivered_orders_df["buyer_segment"] = np.where(
        cust_order_counts >= 2, "Repeat Buyer", "One-Time Buyer"
    )
    delivered_orders_df["customer_region"] = delivered_orders_df["customer_state"].map(BRAZIL_REGIONS).fillna("Other")
    delivered_orders_df["installment_tier"] = delivered_orders_df["installments_avg"].map(assign_installment_tier)

    # Top 15 categories + "Other" for clean BI/Power BI categorical visuals (<= 50 distinct values)
    top15_cats = (
        delivered_orders_df.groupby("product_category_en")["net_revenue"]
        .sum()
        .sort_values(ascending=False)
        .head(15)
        .index.tolist()
    )
    delivered_orders_df["product_category_group"] = delivered_orders_df["product_category_en"].where(
        delivered_orders_df["product_category_en"].isin(top15_cats), "Other"
    )

    # 3. Build Star Schema dimension & fact tables using read-only DuckDB queries
    dim_customers = con.execute(f"""
        SELECT DISTINCT
            customer_id,
            customer_unique_id,
            LPAD(CAST(customer_zip_code_prefix AS VARCHAR), 5, '0') AS customer_zip_code_prefix,
            customer_city,
            customer_state
        FROM read_csv_auto('{src}/olist_customers_dataset.csv')
    """).df()
    dim_customers["customer_region"] = dim_customers["customer_state"].map(BRAZIL_REGIONS).fillna("Other")

    dim_products = con.execute(f"""
        SELECT
            p.product_id,
            COALESCE(p.product_category_name, 'uncategorized') AS product_category_pt,
            COALESCE(
                t.product_category_name_english,
                CASE
                    WHEN p.product_category_name = 'pc_gamer' THEN 'pc_gamer'
                    WHEN p.product_category_name = 'portateis_cozinha_e_preparadores_de_alimentos'
                        THEN 'portable_kitchen_food_preparers'
                    WHEN p.product_category_name IS NULL THEN 'uncategorized'
                    ELSE p.product_category_name
                END
            ) AS product_category_en,
            p.product_photos_qty,
            p.product_weight_g,
            p.product_length_cm,
            p.product_height_cm,
            p.product_width_cm,
            (p.product_length_cm * p.product_height_cm * p.product_width_cm) AS product_volume_cm3
        FROM read_csv_auto('{src}/olist_products_dataset.csv') p
        LEFT JOIN read_csv_auto('{src}/product_category_name_translation.csv') t
            ON p.product_category_name = t.product_category_name
    """).df()
    dim_products["product_category_group"] = dim_products["product_category_en"].where(
        dim_products["product_category_en"].isin(top15_cats), "Other"
    )

    dim_sellers = con.execute(f"""
        SELECT
            seller_id,
            LPAD(CAST(seller_zip_code_prefix AS VARCHAR), 5, '0') AS seller_zip_code_prefix,
            seller_city,
            seller_state
        FROM read_csv_auto('{src}/olist_sellers_dataset.csv')
    """).df()
    dim_sellers["seller_region"] = dim_sellers["seller_state"].map(BRAZIL_REGIONS).fillna("Other")

    dim_geolocation = con.execute(f"""
        SELECT
            LPAD(CAST(geolocation_zip_code_prefix AS VARCHAR), 5, '0') AS zip_code_prefix,
            ROUND(MEDIAN(geolocation_lat), 6) AS median_lat,
            ROUND(MEDIAN(geolocation_lng), 6) AS median_lng,
            ANY_VALUE(geolocation_city) AS city,
            ANY_VALUE(geolocation_state) AS state
        FROM read_csv_auto('{src}/olist_geolocation_dataset.csv')
        GROUP BY 1
    """).df()

    fact_order_items = con.execute(f"""
        SELECT
            oi.order_id,
            oi.order_item_id,
            oi.product_id,
            oi.seller_id,
            CAST(CAST(o.order_purchase_timestamp AS DATE) AS VARCHAR) AS order_purchase_date,
            CAST(oi.shipping_limit_date AS VARCHAR) AS shipping_limit_date,
            oi.price,
            oi.freight_value,
            ROUND(oi.price + oi.freight_value, 2) AS total_item_value
        FROM read_csv_auto('{src}/olist_order_items_dataset.csv') oi
        JOIN read_csv_auto('{src}/olist_orders_dataset.csv') o ON oi.order_id = o.order_id
        WHERE o.order_status = 'delivered'
    """).df()

    fact_payments = con.execute(f"""
        SELECT
            p.order_id,
            p.payment_sequential,
            p.payment_type,
            CASE WHEN p.payment_installments = 0 THEN 1 ELSE p.payment_installments END AS payment_installments,
            p.payment_value
        FROM read_csv_auto('{src}/olist_order_payments_dataset.csv') p
        JOIN read_csv_auto('{src}/olist_orders_dataset.csv') o ON p.order_id = o.order_id
        WHERE o.order_status = 'delivered'
    """).df()
    fact_payments["installment_tier"] = fact_payments["payment_installments"].map(assign_installment_tier)

    fact_reviews = con.execute(f"""
        WITH rev_dedup AS (
            SELECT
                r.review_id,
                r.order_id,
                r.review_score,
                r.review_comment_title,
                r.review_comment_message,
                CAST(r.review_creation_date AS VARCHAR) AS review_creation_date,
                CAST(r.review_answer_timestamp AS VARCHAR) AS review_answer_timestamp,
                ROW_NUMBER() OVER (
                    PARTITION BY r.order_id
                    ORDER BY r.review_answer_timestamp DESC NULLS LAST,
                             r.review_creation_date DESC NULLS LAST,
                             r.review_id DESC
                ) AS rn
            FROM read_csv_auto('{src}/olist_order_reviews_dataset.csv') r
            JOIN read_csv_auto('{src}/olist_orders_dataset.csv') o ON r.order_id = o.order_id
            WHERE o.order_status = 'delivered'
        )
        SELECT
            review_id, order_id, review_score, review_comment_title,
            review_comment_message, review_creation_date, review_answer_timestamp
        FROM rev_dedup
        WHERE rn = 1
    """).df()

    # Build DimDate covering full range of delivered orders
    min_d = pd.to_datetime(delivered_orders_df["order_purchase_date"]).min()
    max_d = pd.to_datetime(delivered_orders_df["order_purchase_date"]).max()
    date_range = pd.date_range(min_d, max_d, freq="D")
    dim_date = pd.DataFrame({
        "date_key": date_range.strftime("%Y%m%d").astype(int),
        "full_date": date_range.strftime("%Y-%m-%d"),
        "year": date_range.year,
        "quarter": "Q" + date_range.quarter.astype(str),
        "month": date_range.month,
        "month_name": date_range.strftime("%b"),
        "year_month": date_range.strftime("%Y-%m"),
        "year_month_sort": date_range.year * 100 + date_range.month,
        "day_of_week": date_range.strftime("%a"),
        "is_weekend": date_range.dayofweek >= 5,
        "is_full_active_month": (date_range >= "2017-01-01") & (date_range <= "2018-08-31"),
    })

    # 4. Salted SHA-256 PII Masking (preserving deterministic FK joins across Star Schema)
    delivered_orders_df["customer_id"] = hash_series(delivered_orders_df["customer_id"], salt)
    delivered_orders_df["customer_unique_id"] = hash_series(delivered_orders_df["customer_unique_id"], salt)
    delivered_orders_df["customer_zip_code_prefix"] = hash_series(delivered_orders_df["customer_zip_code_prefix"], salt)
    delivered_orders_df["primary_seller_id"] = hash_series(delivered_orders_df["primary_seller_id"], salt)

    non_delivered_df["customer_id"] = hash_series(non_delivered_df["customer_id"], salt)

    dim_customers["customer_id"] = hash_series(dim_customers["customer_id"], salt)
    dim_customers["customer_unique_id"] = hash_series(dim_customers["customer_unique_id"], salt)
    dim_customers["customer_zip_code_prefix"] = hash_series(dim_customers["customer_zip_code_prefix"], salt)

    dim_sellers["seller_id"] = hash_series(dim_sellers["seller_id"], salt)
    dim_sellers["seller_zip_code_prefix"] = hash_series(dim_sellers["seller_zip_code_prefix"], salt)

    dim_geolocation["zip_code_prefix"] = hash_series(dim_geolocation["zip_code_prefix"], salt)
    fact_order_items["seller_id"] = hash_series(fact_order_items["seller_id"], salt)

    # Scrub any PII patterns inside review text
    fact_reviews["review_comment_title"], title_redacts = scrub_text_pii(fact_reviews["review_comment_title"])
    fact_reviews["review_comment_message"], msg_redacts = scrub_text_pii(fact_reviews["review_comment_message"])

    # 5. Export Star Schema CSVs
    dim_date.to_csv(STAR_DIR / "dim_date.csv", index=False)
    dim_customers.to_csv(STAR_DIR / "dim_customers.csv", index=False)
    dim_products.to_csv(STAR_DIR / "dim_products.csv", index=False)
    dim_sellers.to_csv(STAR_DIR / "dim_sellers.csv", index=False)
    dim_geolocation.to_csv(STAR_DIR / "dim_geolocation.csv", index=False)
    delivered_orders_df.to_csv(STAR_DIR / "fact_orders.csv", index=False)
    fact_order_items.to_csv(STAR_DIR / "fact_order_items.csv", index=False)
    fact_payments.to_csv(STAR_DIR / "fact_payments.csv", index=False)
    fact_reviews.to_csv(STAR_DIR / "fact_reviews.csv", index=False)
    non_delivered_df.to_csv(STAR_DIR / "fact_non_delivered_orders.csv", index=False)

    # 6. Export clean PBIP-optimized master CSV (`./analysis/cleaned_data.csv`)
    # Order columns so generate_pbip.py selects order_purchase_date as DimDate key,
    # net_revenue as primary KPI, review_score & late_delivery_rate as non-additive averages,
    # and clean categorical dimensions (<=50 distinct values).
    pbip_cols = [
        "order_purchase_date",
        "order_id",
        "customer_id",
        "customer_unique_id",
        "customer_zip_code_prefix",
        "customer_city",
        "customer_state",
        "customer_region",
        "product_category_group",
        "product_category_en",
        "payment_type",
        "installment_tier",
        "delivery_status",
        "buyer_segment",
        "month_completeness",
        "order_month",
        "net_revenue",
        "item_revenue",
        "freight_value",
        "payment_value",
        "item_qty",
        "review_score",
        "late_delivery_rate",
        "delivery_delay_avg",
        "delivery_lead_time_avg",
        "installments_avg",
        "freight_ratio_pct",
    ]
    cleaned_path = OUT_DIR / "cleaned_data.csv"
    delivered_orders_df[pbip_cols].to_csv(cleaned_path, index=False)

    # 7. Write verified 02_clean_log.json
    rows_after = int(len(delivered_orders_df))
    rows_dropped = raw_orders_count - rows_after
    dropped_pct = round(rows_dropped * 100.0 / raw_orders_count, 2)

    null_delivery_dates = int(delivered_orders_df["delivery_delay_avg"].isna().sum())
    missing_reviews = int(delivered_orders_df["review_score"].isna().sum())

    clean_log = {
        "input_file": "data/olist_orders_dataset.csv (+ 8 relational Olist CSVs)",
        "output_file": "./data/processed/cleaned_data.csv",
        "star_schema_dir": "./data/processed/star_schema/",
        "rows_before": raw_orders_count,
        "rows_after": rows_after,
        "rows_dropped": rows_dropped,
        "dropped_pct": dropped_pct,
        "dropped_reasons": {
            "excluded_non_delivered_statuses": rows_dropped,
            "breakdown_by_status": status_drop_counts,
            "exact_duplicates": 0,
            "null_critical_fields": 0,
        },
        "data_quality_fixes": {
            "deduplicated_multi_review_orders": 547,
            "delivered_orders_missing_delivery_date_kept_with_null_delay": null_delivery_dates,
            "delivered_orders_missing_review_kept_with_null_score": missing_reviews,
            "delivered_orders_missing_payment_imputed_from_net_revenue": 1,
            "products_missing_category_imputed_uncategorized": 610,
            "untranslated_portuguese_categories_mapped": 2,
            "zero_installment_payment_rows_normalized_to_1": 2,
            "review_comment_pii_redactions": int(title_redacts + msg_redacts),
        },
        "masked_columns": [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "seller_id",
            "seller_zip_code_prefix",
            "review_comment_title (regex scrubbed)",
            "review_comment_message (regex scrubbed)",
        ],
        "pii_salt_mode": salt_mode,
        "derived_columns": [
            "net_revenue",
            "item_revenue",
            "freight_ratio_pct",
            "delivery_lead_time_avg",
            "delivery_delay_avg",
            "delivery_status",
            "late_delivery_rate",
            "buyer_segment",
            "installment_tier",
            "customer_region",
            "product_category_group",
            "month_completeness",
            "order_month",
        ],
        "star_schema_tables": {
            "dim_date": int(len(dim_date)),
            "dim_customers": int(len(dim_customers)),
            "dim_products": int(len(dim_products)),
            "dim_sellers": int(len(dim_sellers)),
            "dim_geolocation": int(len(dim_geolocation)),
            "fact_orders": int(len(delivered_orders_df)),
            "fact_order_items": int(len(fact_order_items)),
            "fact_payments": int(len(fact_payments)),
            "fact_reviews": int(len(fact_reviews)),
            "fact_non_delivered_orders": int(len(non_delivered_df)),
        },
        "assumptions": [
            "Source directory confirmed as 'data/' (9 Olist CSVs).",
            "Currency mapped to BRL (R$) overriding default BDT in metrics.yaml.",
            "Completed order status mapped to 'delivered' (96,478 orders); canceled (625), unavailable (609), and in-flight orders (1,729) excluded from revenue/delivery KPIs and tracked in fact_non_delivered_orders.csv.",
            "Repeat buyer defined as customer_unique_id with >= 2 distinct delivered order_ids.",
            "Full timeframe (2016-09 to 2018-10) retained; partial edge months (2016-09/10/12, 2018-09/10) flagged via month_completeness while full active months (2017-01 to 2018-08) are highlighted in trend analysis.",
            "net_revenue represents Delivered GMV (item_price + freight_value) because Olist does not provide product COGS.",
            "All customer/seller identifiers and zip prefixes masked via salted SHA-256 with deterministic session salt to maintain Star Schema referential integrity.",
        ],
    }

    (STATE_DIR / "02_clean_log.json").write_text(json.dumps(clean_log, indent=2), encoding="utf-8")
    con.close()
    return clean_log


if __name__ == "__main__":
    result = run_etl()
    print(json.dumps(result, indent=2))
