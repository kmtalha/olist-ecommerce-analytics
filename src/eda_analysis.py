"""
Reproducible EDA, Statistical Hypothesis Testing, Confounding Controls & Predictive Modeling

Computes:
  1. Accounting Reconciliation across Star Schema grains (0.00 fan-out error)
  2. Headline KPIs, distributions, skewness & non-parametric tests + 95% CIs
  3. Delivery Delay vs Review Score (parametric + non-parametric + Cohen's d + 95% CI)
  4. Top/Worst Categories + On-Time vs Delayed Confounding Check
  5. Repeat Buyer Retention + 90-day & 180-day Right-Censoring Matured Cohort Checks
  6. EMI Impact (Kruskal-Wallis + Mann-Whitney + HC3 Multivariate OLS Confounding Control)
  7. VIF Multicollinearity Check + Out-of-Time Temporal ML Split + PR-AUC + Permutation Importance

Usage:
    python src/eda_analysis.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
from statsmodels.stats.outliers_influence import variance_inflation_factor
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.preprocessing import OneHotEncoder, StandardScaler

STAR_DIR = Path("data/processed/star_schema")
STATE_DIR = Path("data/processed/state")


def r2(val: float | int | None, digits: int = 2) -> float | None:
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return None
    return round(float(val), digits)


def r4(val: float | int | None) -> float | None:
    return r2(val, 4)


def run_eda() -> dict:
    clean_log = json.loads((STATE_DIR / "02_clean_log.json").read_text(encoding="utf-8"))

    orders = pd.read_csv(STAR_DIR / "fact_orders.csv", parse_dates=[
        "order_purchase_date",
        "order_purchase_timestamp",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ])
    items = pd.read_csv(STAR_DIR / "fact_order_items.csv")
    products = pd.read_csv(STAR_DIR / "dim_products.csv")
    payments = pd.read_csv(STAR_DIR / "fact_payments.csv")
    non_del = pd.read_csv(STAR_DIR / "fact_non_delivered_orders.csv")

    # =========================================================================
    # 0. ACCOUNTING RECONCILIATION (Checklist Pillar #1)
    # =========================================================================
    ord_gmv = float(orders["net_revenue"].sum())
    item_gmv = float(items["total_item_value"].sum())
    pay_total_val = float(payments["payment_value"].sum())
    mixed_cat_orders = int((
        items.merge(products[["product_id", "product_category_en"]], on="product_id", how="left")
        .groupby("order_id")["product_category_en"].nunique() > 1
    ).sum())

    accounting_reconciliation = {
        "fact_orders_net_revenue_brl": r2(ord_gmv),
        "fact_order_items_total_gmv_brl": r2(item_gmv),
        "orders_vs_items_diff_brl": r2(ord_gmv - item_gmv),
        "fact_payments_total_brl": r2(pay_total_val),
        "payments_vs_gmv_diff_brl": r2(pay_total_val - ord_gmv),
        "payments_vs_gmv_diff_pct": r4((pay_total_val - ord_gmv) * 100.0 / ord_gmv),
        "multi_category_orders_count": mixed_cat_orders,
        "multi_category_orders_pct": r2(mixed_cat_orders * 100.0 / len(orders)),
    }

    # =========================================================================
    # 1. HEADLINE KPIs (Delivered Orders)
    # =========================================================================
    total_orders = int(len(orders))
    total_items = int(len(items))
    active_customers = int(orders["customer_unique_id"].nunique())
    net_revenue = ord_gmv
    item_revenue = float(orders["item_revenue"].sum())
    freight_value = float(orders["freight_value"].sum())
    total_payment_value = float(orders["payment_value"].sum())
    aov = net_revenue / total_orders
    median_order_value = float(orders["net_revenue"].median())
    order_value_skewness = float(orders["net_revenue"].skew())
    item_aov = item_revenue / total_orders
    freight_share_pct = (freight_value / net_revenue) * 100.0
    avg_items_per_order = total_items / total_orders

    rev_valid = orders.dropna(subset=["review_score"]).copy()
    avg_review_score = float(rev_valid["review_score"].mean())
    five_star_pct = float((rev_valid["review_score"] == 5).mean() * 100.0)
    one_star_pct = float((rev_valid["review_score"] == 1).mean() * 100.0)
    low_review_pct = float((rev_valid["review_score"] <= 2).mean() * 100.0)

    del_valid = orders.dropna(subset=["delivery_delay_avg"]).copy()
    late_delivery_count = int((del_valid["delivery_delay_avg"] > 0).sum())
    ontime_delivery_count = int((del_valid["delivery_delay_avg"] <= 0).sum())
    late_delivery_pct = float((del_valid["delivery_delay_avg"] > 0).mean() * 100.0)
    ontime_delivery_pct = 100.0 - late_delivery_pct
    avg_lead_time = float(del_valid["delivery_lead_time_avg"].mean())
    median_lead_time = float(del_valid["delivery_lead_time_avg"].median())
    avg_delay_days = float(del_valid["delivery_delay_avg"].mean())
    median_delay_days = float(del_valid["delivery_delay_avg"].median())

    cust_orders = orders.groupby("customer_unique_id").agg(
        order_count=("order_id", "nunique"),
        total_revenue=("net_revenue", "sum"),
        avg_review=("review_score", "mean"),
    )
    repeat_buyers = int((cust_orders["order_count"] >= 2).sum())
    onetime_buyers = int((cust_orders["order_count"] == 1).sum())
    repeat_rate_pct = (repeat_buyers / active_customers) * 100.0
    repeat_buyer_revenue = float(cust_orders.loc[cust_orders["order_count"] >= 2, "total_revenue"].sum())
    repeat_revenue_share_pct = (repeat_buyer_revenue / net_revenue) * 100.0

    headline_kpis = {
        "currency": "BRL",
        "total_delivered_orders": total_orders,
        "total_delivered_items": total_items,
        "active_unique_customers": active_customers,
        "net_revenue_brl": r2(net_revenue),
        "item_revenue_brl": r2(item_revenue),
        "freight_revenue_brl": r2(freight_value),
        "total_payment_value_brl": r2(total_payment_value),
        "freight_share_pct": r2(freight_share_pct),
        "product_revenue_share_pct": r2(100.0 - freight_share_pct),
        "average_order_value_brl": r2(aov),
        "median_order_value_brl": r2(median_order_value),
        "order_value_skewness": r2(order_value_skewness),
        "average_item_revenue_per_order_brl": r2(item_aov),
        "avg_items_per_order": r2(avg_items_per_order),
        "reviewed_orders_count": int(len(rev_valid)),
        "avg_review_score": r2(avg_review_score),
        "five_star_pct": r2(five_star_pct),
        "one_star_pct": r2(one_star_pct),
        "low_review_1_2_star_pct": r2(low_review_pct),
        "delivery_dated_orders_count": int(len(del_valid)),
        "late_delivery_count": late_delivery_count,
        "ontime_delivery_count": ontime_delivery_count,
        "late_delivery_pct": r2(late_delivery_pct),
        "ontime_delivery_pct": r2(ontime_delivery_pct),
        "avg_delivery_lead_time_days": r2(avg_lead_time),
        "median_delivery_lead_time_days": r2(median_lead_time),
        "avg_delivery_delay_days": r2(avg_delay_days),
        "median_delivery_delay_days": r2(median_delay_days),
        "repeat_buyers_count": repeat_buyers,
        "onetime_buyers_count": onetime_buyers,
        "repeat_buyer_rate_pct": r2(repeat_rate_pct),
        "repeat_buyer_revenue_brl": r2(repeat_buyer_revenue),
        "repeat_buyer_revenue_share_pct": r2(repeat_revenue_share_pct),
    }

    # =========================================================================
    # 2. NON-DELIVERED / OPERATIONAL LOSS SUMMARY
    # =========================================================================
    non_del_agg = (
        non_del.groupby("order_status")
        .agg(orders=("order_id", "count"), payment_value_brl=("payment_value", "sum"))
        .reset_index()
        .sort_values("orders", ascending=False)
    )
    non_del_total_val = float(non_del["payment_value"].sum())
    canceled_unavailable = non_del[non_del["order_status"].isin(["canceled", "unavailable"])]
    non_delivered_summary = {
        "total_excluded_orders": int(len(non_del)),
        "excluded_pct_of_raw_orders": r2(len(non_del) * 100.0 / clean_log["rows_before"]),
        "total_excluded_payment_value_brl": r2(non_del_total_val),
        "canceled_plus_unavailable_orders": int(len(canceled_unavailable)),
        "canceled_plus_unavailable_pct_of_raw": r2(len(canceled_unavailable) * 100.0 / clean_log["rows_before"]),
        "canceled_plus_unavailable_value_brl": r2(float(canceled_unavailable["payment_value"].sum())),
        "in_flight_orders": int(len(non_del) - len(canceled_unavailable)),
        "in_flight_value_brl": r2(float(non_del_total_val - canceled_unavailable["payment_value"].sum())),
        "by_status": [
            {
                "order_status": str(row["order_status"]),
                "orders": int(row["orders"]),
                "share_of_raw_pct": r2(row["orders"] * 100.0 / clean_log["rows_before"]),
                "payment_value_brl": r2(row["payment_value_brl"]),
            }
            for _, row in non_del_agg.iterrows()
        ],
    }

    # =========================================================================
    # 3. DELIVERY DELAY vs REVIEW SCORE (+ 95% CI & Non-Parametric)
    # =========================================================================
    dr = orders.dropna(subset=["delivery_delay_avg", "review_score"]).copy()
    dr["is_late"] = dr["delivery_delay_avg"] > 0
    dr["is_one_star"] = dr["review_score"] == 1
    dr["is_five_star"] = dr["review_score"] == 5

    ontime_scores = dr.loc[~dr["is_late"], "review_score"]
    late_scores = dr.loc[dr["is_late"], "review_score"]

    t_del, p_del = stats.ttest_ind(ontime_scores, late_scores, equal_var=False)
    u_del, p_u_del = stats.mannwhitneyu(ontime_scores, late_scores, alternative="two-sided")
    spear_delay_r, spear_delay_p = stats.spearmanr(dr["delivery_delay_avg"], dr["review_score"])
    spear_lead_r, spear_lead_p = stats.spearmanr(dr["delivery_lead_time_avg"], dr["review_score"])

    diff_rev = float(ontime_scores.mean() - late_scores.mean())
    se_rev = float(np.sqrt(ontime_scores.var(ddof=1) / len(ontime_scores) + late_scores.var(ddof=1) / len(late_scores)))
    rev_drop_ci_low = diff_rev - 1.96 * se_rev
    rev_drop_ci_high = diff_rev + 1.96 * se_rev

    pooled_std = math.sqrt((ontime_scores.var(ddof=1) + late_scores.var(ddof=1)) / 2.0)
    cohens_d_delay = diff_rev / pooled_std

    ct_late_1star = pd.crosstab(dr["is_late"], dr["is_one_star"])
    chi2_late, p_chi2_late, _, _ = stats.chi2_contingency(ct_late_1star)
    ontime_1star_pct = float(dr.loc[~dr["is_late"], "is_one_star"].mean() * 100.0)
    late_1star_pct = float(dr.loc[dr["is_late"], "is_one_star"].mean() * 100.0)
    one_star_risk_ratio = late_1star_pct / ontime_1star_pct

    def delay_bucket(d: float) -> str:
        if d <= -10:
            return "Very Early (>10d early)"
        if d <= -5:
            return "Early (5-10d early)"
        if d <= 0:
            return "On-Time (0-5d early)"
        if d <= 3:
            return "Slightly Late (1-3d)"
        if d <= 7:
            return "Moderately Late (4-7d)"
        if d <= 14:
            return "Severely Late (8-14d)"
        return "Extreme Delay (15+d)"

    bucket_order = [
        "Very Early (>10d early)",
        "Early (5-10d early)",
        "On-Time (0-5d early)",
        "Slightly Late (1-3d)",
        "Moderately Late (4-7d)",
        "Severely Late (8-14d)",
        "Extreme Delay (15+d)",
    ]
    dr["delay_bucket"] = dr["delivery_delay_avg"].map(delay_bucket)
    bucket_df = (
        dr.groupby("delay_bucket")
        .agg(
            orders=("order_id", "count"),
            avg_review_score=("review_score", "mean"),
            one_star_pct=("is_one_star", lambda s: s.mean() * 100.0),
            five_star_pct=("is_five_star", lambda s: s.mean() * 100.0),
            avg_delay_days=("delivery_delay_avg", "mean"),
        )
        .reindex(bucket_order)
        .reset_index()
    )

    delivery_vs_review = {
        "paired_orders_count": int(len(dr)),
        "ontime_orders": int(len(ontime_scores)),
        "ontime_pct": r2(len(ontime_scores) * 100.0 / len(dr)),
        "ontime_avg_review": r2(ontime_scores.mean()),
        "ontime_one_star_pct": r2(ontime_1star_pct),
        "ontime_five_star_pct": r2(float(dr.loc[~dr["is_late"], "is_five_star"].mean() * 100.0)),
        "late_orders": int(len(late_scores)),
        "late_pct": r2(len(late_scores) * 100.0 / len(dr)),
        "late_avg_review": r2(late_scores.mean()),
        "late_one_star_pct": r2(late_1star_pct),
        "late_five_star_pct": r2(float(dr.loc[dr["is_late"], "is_five_star"].mean() * 100.0)),
        "review_score_drop_points": r2(diff_rev),
        "review_drop_95ci_low": r2(rev_drop_ci_low, 3),
        "review_drop_95ci_high": r2(rev_drop_ci_high, 3),
        "one_star_relative_risk_ratio": r2(one_star_risk_ratio),
        "cohens_d": r2(cohens_d_delay),
        "delay_buckets": [
            {
                "bucket": str(row["delay_bucket"]),
                "orders": int(row["orders"]),
                "share_pct": r2(row["orders"] * 100.0 / len(dr)),
                "avg_review_score": r2(row["avg_review_score"]),
                "one_star_pct": r2(row["one_star_pct"]),
                "five_star_pct": r2(row["five_star_pct"]),
                "avg_delay_days": r2(row["avg_delay_days"]),
            }
            for _, row in bucket_df.iterrows()
        ],
    }

    # =========================================================================
    # 4. TOP & WORST PRODUCT CATEGORIES + ON-TIME CONFOUNDING CHECK
    # =========================================================================
    items_enriched = (
        items.merge(products[["product_id", "product_category_en"]], on="product_id", how="left")
        .merge(
            orders[["order_id", "review_score", "late_delivery_rate", "delivery_lead_time_avg", "delivery_delay_avg", "item_qty"]],
            on="order_id",
            how="left",
        )
    )
    items_enriched["product_category_en"] = items_enriched["product_category_en"].fillna("uncategorized")
    total_item_gmv = float(items_enriched["total_item_value"].sum())

    cat_stats = (
        items_enriched.groupby("product_category_en")
        .agg(
            items_sold=("order_item_id", "count"),
            unique_orders=("order_id", "nunique"),
            item_revenue_brl=("price", "sum"),
            freight_brl=("freight_value", "sum"),
            total_gmv_brl=("total_item_value", "sum"),
            avg_item_price_brl=("price", "mean"),
            avg_review_score=("review_score", "mean"),
            late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0),
            avg_lead_time_days=("delivery_lead_time_avg", "mean"),
            avg_order_items=("item_qty", "mean"),
        )
        .reset_index()
    )
    cat_stats["gmv_share_pct"] = cat_stats["total_gmv_brl"] * 100.0 / total_item_gmv
    cat_stats["freight_ratio_pct"] = cat_stats["freight_brl"] * 100.0 / cat_stats["total_gmv_brl"]

    # On-time vs delayed review split for key spotlight categories
    spotlight_cats = ["office_furniture", "bed_bath_table", "furniture_decor", "health_beauty", "books_general_interest"]
    cat_ontime_confounding = []
    for cat in spotlight_cats:
        sub = items_enriched[items_enriched["product_category_en"] == cat].dropna(subset=["review_score", "late_delivery_rate"])
        cat_ontime_confounding.append({
            "category": cat,
            "ontime_avg_review": r2(sub.loc[sub["late_delivery_rate"] == 0, "review_score"].mean()),
            "late_avg_review": r2(sub.loc[sub["late_delivery_rate"] == 1, "review_score"].mean()),
            "avg_items_per_order": r2(sub["item_qty"].mean()),
        })

    def _cat_records(df_sub: pd.DataFrame) -> list[dict]:
        return [
            {
                "category": str(r["product_category_en"]),
                "unique_orders": int(r["unique_orders"]),
                "items_sold": int(r["items_sold"]),
                "item_revenue_brl": r2(r["item_revenue_brl"]),
                "total_gmv_brl": r2(r["total_gmv_brl"]),
                "gmv_share_pct": r2(r["gmv_share_pct"]),
                "avg_item_price_brl": r2(r["avg_item_price_brl"]),
                "avg_review_score": r2(r["avg_review_score"]),
                "late_delivery_pct": r2(r["late_delivery_pct"]),
                "freight_ratio_pct": r2(r["freight_ratio_pct"]),
                "avg_lead_time_days": r2(r["avg_lead_time_days"]),
                "avg_order_items": r2(r["avg_order_items"]),
            }
            for _, r in df_sub.iterrows()
        ]

    top10_rev = cat_stats.sort_values("total_gmv_brl", ascending=False).head(10)
    top10_rev_share_pct = float(top10_rev["gmv_share_pct"].sum())
    meaningful_cats = cat_stats[cat_stats["unique_orders"] >= 100].copy()
    worst10_review = meaningful_cats.sort_values("avg_review_score", ascending=True).head(10)
    best10_review = meaningful_cats.sort_values("avg_review_score", ascending=False).head(10)
    worst10_late = meaningful_cats.sort_values("late_delivery_pct", ascending=False).head(10)

    category_analysis = {
        "total_categories": int(len(cat_stats)),
        "meaningful_volume_min_orders": 100,
        "meaningful_categories_count": int(len(meaningful_cats)),
        "top10_revenue_combined_share_pct": r2(top10_rev_share_pct),
        "top10_by_revenue": _cat_records(top10_rev),
        "worst10_by_review_min100_orders": _cat_records(worst10_review),
        "best10_by_review_min100_orders": _cat_records(best10_review),
        "worst10_by_late_delivery_min100_orders": _cat_records(worst10_late),
        "ontime_vs_late_confounding_check": cat_ontime_confounding,
    }

    # =========================================================================
    # 5. CUSTOMER REPEAT RATE + RIGHT-CENSORING MATURED COHORT CHECKS
    # =========================================================================
    orders_sorted = orders.sort_values(["customer_unique_id", "order_purchase_timestamp"]).copy()
    orders_sorted["order_rank"] = orders_sorted.groupby("customer_unique_id").cumcount() + 1

    cust_summary = orders_sorted.groupby("customer_unique_id").agg(
        first_date=("order_purchase_date", "first"),
        delivered_orders=("order_id", "nunique"),
        distinct_days=("order_purchase_date", "nunique"),
        total_ltv_brl=("net_revenue", "sum"),
        avg_order_value_brl=("net_revenue", "mean"),
        avg_review_score=("review_score", "mean"),
        late_rate=("late_delivery_rate", "mean"),
        avg_installments=("installments_avg", "mean"),
        first_state=("customer_state", "first"),
        first_category=("product_category_en", "first"),
        first_order_late=("late_delivery_rate", "first"),
    ).reset_index()
    cust_summary["is_repeat"] = cust_summary["delivered_orders"] >= 2
    cust_summary["is_multiday_repeat"] = cust_summary["distinct_days"] >= 2

    first_ord = orders_sorted[orders_sorted["order_rank"] == 1][["customer_unique_id", "order_purchase_timestamp"]]
    second_ord = orders_sorted[orders_sorted["order_rank"] == 2][["customer_unique_id", "order_purchase_timestamp"]]
    rep_gap = first_ord.merge(second_ord, on="customer_unique_id", suffixes=("_1", "_2"))
    rep_gap["gap_days"] = (rep_gap["order_purchase_timestamp_2"] - rep_gap["order_purchase_timestamp_1"]).dt.total_seconds() / 86400.0
    same_day_repeat_count = int((rep_gap["gap_days"] < 1.0).sum())
    same_day_repeat_pct = float((rep_gap["gap_days"] < 1.0).mean() * 100.0)
    multiday_repeat_count = int(cust_summary["is_multiday_repeat"].sum())
    multiday_repeat_rate_pct = float(cust_summary["is_multiday_repeat"].mean() * 100.0)

    first_del_valid = cust_summary.dropna(subset=["first_order_late"])
    ct_first_late = pd.crosstab(first_del_valid["first_order_late"] > 0, first_del_valid["is_repeat"])
    chi2_rep_late, p_chi2_rep_late, _, _ = stats.chi2_contingency(ct_first_late)
    rep_rate_after_ontime = float(first_del_valid.loc[first_del_valid["first_order_late"] == 0, "is_repeat"].mean() * 100.0)
    rep_rate_after_late = float(first_del_valid.loc[first_del_valid["first_order_late"] == 1, "is_repeat"].mean() * 100.0)

    # Matured cohorts (Right-Censoring Check: >=90d and >=180d windows before 2018-08-29)
    matured_cohorts = {}
    for key, cutoff in [("min_90d_window", "2018-05-31"), ("min_180d_window", "2018-02-28")]:
        sub = first_del_valid[first_del_valid["first_date"] <= cutoff]
        r_all = float(sub["is_repeat"].mean() * 100.0)
        r_on = float(sub.loc[sub["first_order_late"] == 0, "is_repeat"].mean() * 100.0)
        r_lt = float(sub.loc[sub["first_order_late"] == 1, "is_repeat"].mean() * 100.0)
        _, p_any, _, _ = stats.chi2_contingency(pd.crosstab(sub["first_order_late"] > 0, sub["is_repeat"]))
        md_on = float(sub.loc[sub["first_order_late"] == 0, "is_multiday_repeat"].mean() * 100.0)
        md_lt = float(sub.loc[sub["first_order_late"] == 1, "is_multiday_repeat"].mean() * 100.0)
        _, p_md, _, _ = stats.chi2_contingency(pd.crosstab(sub["first_order_late"] > 0, sub["is_multiday_repeat"]))
        matured_cohorts[key] = {
            "first_order_cutoff": cutoff,
            "n_buyers": int(len(sub)),
            "overall_repeat_rate_pct": r2(r_all),
            "repeat_ontime_pct": r2(r_on),
            "repeat_late_pct": r2(r_lt),
            "p_value_any_repeat": r4(p_any),
            "multiday_repeat_ontime_pct": r2(md_on),
            "multiday_repeat_late_pct": r2(md_lt),
            "p_value_multiday_repeat": r4(p_md),
        }

    freq_dist = cust_summary["delivered_orders"].apply(lambda x: str(x) if x <= 3 else "4+").value_counts()
    freq_order = ["1", "2", "3", "4+"]
    order_freq_table = [
        {
            "orders_bucket": k,
            "customers": int(freq_dist.get(k, 0)),
            "share_pct": r2(freq_dist.get(k, 0) * 100.0 / active_customers),
        }
        for k in freq_order
    ]

    rep_seg = cust_summary[cust_summary["is_repeat"]]
    one_seg = cust_summary[~cust_summary["is_repeat"]]

    cat_rep = (
        cust_summary.groupby("first_category")
        .agg(
            unique_buyers=("customer_unique_id", "count"),
            repeat_buyers=("is_repeat", "sum"),
            repeat_rate_pct=("is_repeat", lambda s: s.mean() * 100.0),
        )
        .reset_index()
    )
    cat_rep_top = cat_rep[cat_rep["unique_buyers"] >= 500].sort_values("repeat_rate_pct", ascending=False).head(8)

    repeat_buyer_analysis = {
        "total_unique_delivered_buyers": active_customers,
        "repeat_buyers_2plus_orders": repeat_buyers,
        "repeat_buyer_rate_pct": r2(repeat_rate_pct),
        "multiday_repeat_buyers": multiday_repeat_count,
        "multiday_repeat_rate_pct": r2(multiday_repeat_rate_pct),
        "same_day_split_repeat_buyers": same_day_repeat_count,
        "same_day_share_of_repeat_pct": r2(same_day_repeat_pct),
        "median_days_between_1st_and_2nd_order": r2(float(rep_gap["gap_days"].median())),
        "mean_days_between_1st_and_2nd_order": r2(float(rep_gap["gap_days"].mean())),
        "max_orders_by_single_buyer": int(cust_summary["delivered_orders"].max()),
        "onetime_buyer_ltv_brl": r2(float(one_seg["total_ltv_brl"].mean())),
        "repeat_buyer_ltv_brl": r2(float(rep_seg["total_ltv_brl"].mean())),
        "repeat_ltv_multiplier": r2(float(rep_seg["total_ltv_brl"].mean() / one_seg["total_ltv_brl"].mean())),
        "onetime_buyer_aov_brl": r2(float(one_seg["avg_order_value_brl"].mean())),
        "repeat_buyer_aov_brl": r2(float(rep_seg["avg_order_value_brl"].mean())),
        "onetime_buyer_avg_review": r2(float(one_seg["avg_review_score"].mean())),
        "repeat_buyer_avg_review": r2(float(rep_seg["avg_review_score"].mean())),
        "repeat_revenue_brl": r2(repeat_buyer_revenue),
        "repeat_revenue_share_pct": r2(repeat_revenue_share_pct),
        "repeat_rate_after_ontime_1st_order_pct": r2(rep_rate_after_ontime),
        "repeat_rate_after_late_1st_order_pct": r2(rep_rate_after_late),
        "matured_cohort_right_censoring_checks": matured_cohorts,
        "repeat_category_min_buyers": 500,
        "order_frequency_distribution": order_freq_table,
        "top_first_categories_by_repeat_min500": [
            {
                "category": str(r["first_category"]),
                "unique_buyers": int(r["unique_buyers"]),
                "repeat_buyers": int(r["repeat_buyers"]),
                "repeat_rate_pct": r2(r["repeat_rate_pct"]),
            }
            for _, r in cat_rep_top.iterrows()
        ],
    }

    # =========================================================================
    # 5B. RFM CUSTOMER SEGMENTATION (Recency, Frequency, Monetary)
    # =========================================================================
    snapshot_date = orders["order_purchase_date"].max() + pd.Timedelta(days=1)
    rfm = orders.groupby("customer_unique_id").agg(
        last_purchase=("order_purchase_date", "max"),
        frequency=("order_id", "nunique"),
        monetary=("net_revenue", "sum"),
        avg_review=("review_score", "mean"),
    ).reset_index()
    rfm["recency_days"] = (snapshot_date - rfm["last_purchase"]).dt.days
    rfm["r_score"] = pd.qcut(rfm["recency_days"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]).astype(int)
    rfm["m_score"] = pd.qcut(rfm["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    rfm["f_score"] = np.where(rfm["frequency"] >= 3, 5, np.where(rfm["frequency"] == 2, 4, 1))

    def _rfm_segment(row: pd.Series) -> str:
        if row["frequency"] >= 2 and row["r_score"] >= 4 and row["m_score"] >= 4:
            return "Champions"
        if row["frequency"] >= 2:
            return "Loyal Repeaters"
        if row["r_score"] >= 4 and row["m_score"] >= 4:
            return "Recent High-Value"
        if row["r_score"] >= 4:
            return "Recent Standard"
        if row["m_score"] >= 4:
            return "At-Risk High-Value"
        return "Hibernating / One-Time"

    rfm["rfm_segment"] = rfm.apply(_rfm_segment, axis=1)
    rfm_agg = (
        rfm.groupby("rfm_segment")
        .agg(
            customers=("customer_unique_id", "count"),
            total_revenue_brl=("monetary", "sum"),
            avg_recency_days=("recency_days", "mean"),
            avg_frequency=("frequency", "mean"),
            avg_monetary_brl=("monetary", "mean"),
            avg_review_score=("avg_review", "mean"),
        )
        .reset_index()
        .sort_values("total_revenue_brl", ascending=False)
    )
    rfm_segmentation = {
        "snapshot_date": str(snapshot_date.date()),
        "total_unique_buyers": int(len(rfm)),
        "segments": [
            {
                "segment": str(r["rfm_segment"]),
                "customers": int(r["customers"]),
                "customer_share_pct": r2(r["customers"] * 100.0 / len(rfm)),
                "total_revenue_brl": r2(r["total_revenue_brl"]),
                "revenue_share_pct": r2(r["total_revenue_brl"] * 100.0 / net_revenue),
                "avg_recency_days": r2(r["avg_recency_days"]),
                "avg_frequency": r2(r["avg_frequency"]),
                "avg_monetary_brl": r2(r["avg_monetary_brl"]),
                "avg_review_score": r2(r["avg_review_score"]),
            }
            for _, r in rfm_agg.iterrows()
        ],
    }

    # =========================================================================
    # 6. EMI / INSTALLMENTS (+ Non-Parametric, 95% CI & HC3 OLS Confounding)
    # =========================================================================
    pay_total_txns = int(len(payments))
    pay_mix = (
        payments.groupby("payment_type")
        .agg(
            transactions=("order_id", "count"),
            unique_orders=("order_id", "nunique"),
            total_value_brl=("payment_value", "sum"),
            avg_payment_brl=("payment_value", "mean"),
            avg_installments=("payment_installments", "mean"),
        )
        .reset_index()
        .sort_values("total_value_brl", ascending=False)
    )

    cc_orders = orders[orders["payment_type"] == "credit_card"].copy()
    cc_orders["is_emi"] = cc_orders["installments_avg"] >= 2
    cc_full = cc_orders[~cc_orders["is_emi"]]
    cc_emi = cc_orders[cc_orders["is_emi"]]

    t_emi_aov, p_emi_aov = stats.ttest_ind(cc_emi["net_revenue"], cc_full["net_revenue"], equal_var=False)
    u_emi_aov, p_u_emi_aov = stats.mannwhitneyu(cc_emi["net_revenue"], cc_full["net_revenue"], alternative="two-sided")
    t_emi_rev, p_emi_rev = stats.ttest_ind(
        cc_emi["review_score"].dropna(), cc_full["review_score"].dropna(), equal_var=False
    )
    spear_emi_r, spear_emi_p = stats.spearmanr(cc_orders["installments_avg"], cc_orders["net_revenue"])

    diff_emi_aov = float(cc_emi["net_revenue"].mean() - cc_full["net_revenue"].mean())
    se_emi_aov = float(np.sqrt(cc_emi["net_revenue"].var(ddof=1) / len(cc_emi) + cc_full["net_revenue"].var(ddof=1) / len(cc_full)))

    tier_order = ["1x (Full)", "2-3x", "4-6x", "7-10x", "11+x"]
    tier_groups = [cc_orders.loc[cc_orders["installment_tier"] == t, "net_revenue"].values for t in tier_order]
    f_emi_anova, p_emi_anova = stats.f_oneway(*tier_groups)
    kw_emi_h, kw_emi_p = stats.kruskal(*tier_groups)

    # HC3 Robust Multivariate OLS: Does EMI independently lower review score?
    cc_ols = cc_orders.dropna(subset=["review_score", "late_delivery_rate", "delivery_lead_time_avg"]).copy()
    cc_ols["is_emi_int"] = cc_ols["is_emi"].astype(int)
    cc_ols["log_rev"] = np.log1p(cc_ols["net_revenue"])
    X_ols = sm.add_constant(cc_ols[["is_emi_int", "late_delivery_rate", "delivery_lead_time_avg", "log_rev", "item_qty"]])
    ols_hc3 = sm.OLS(cc_ols["review_score"], X_ols).fit(cov_type="HC3")

    cc_tier_df = (
        cc_orders.groupby("installment_tier")
        .agg(
            orders=("order_id", "count"),
            total_revenue_brl=("net_revenue", "sum"),
            aov_brl=("net_revenue", "mean"),
            median_order_brl=("net_revenue", "median"),
            avg_review_score=("review_score", "mean"),
            late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0),
        )
        .reindex(tier_order)
        .reset_index()
    )
    cc_total_rev = float(cc_orders["net_revenue"].sum())
    cc_total_cnt = int(len(cc_orders))

    cc_orders["inst_cap"] = cc_orders["installments_avg"].clip(upper=10).astype(int)
    inst_curve_df = (
        cc_orders.groupby("inst_cap")
        .agg(
            orders=("order_id", "count"),
            aov_brl=("net_revenue", "mean"),
            total_revenue_brl=("net_revenue", "sum"),
            avg_review_score=("review_score", "mean"),
        )
        .reset_index()
    )

    emi_analysis = {
        "total_payment_transactions_value_brl": r2(pay_total_val),
        "payment_type_mix": [
            {
                "payment_type": str(r["payment_type"]),
                "transactions": int(r["transactions"]),
                "txn_share_pct": r2(r["transactions"] * 100.0 / pay_total_txns),
                "total_value_brl": r2(r["total_value_brl"]),
                "value_share_pct": r2(r["total_value_brl"] * 100.0 / pay_total_val),
                "avg_payment_brl": r2(r["avg_payment_brl"]),
                "avg_installments": r2(r["avg_installments"]),
            }
            for _, r in pay_mix.iterrows()
        ],
        "credit_card_orders_count": cc_total_cnt,
        "credit_card_revenue_brl": r2(cc_total_rev),
        "credit_card_revenue_skewness": r2(float(cc_orders["net_revenue"].skew())),
        "credit_card_avg_installments": r2(float(cc_orders["installments_avg"].mean())),
        "credit_card_emi_orders_count": int(len(cc_emi)),
        "credit_card_emi_order_share_pct": r2(len(cc_emi) * 100.0 / cc_total_cnt),
        "credit_card_emi_revenue_brl": r2(float(cc_emi["net_revenue"].sum())),
        "credit_card_emi_revenue_share_pct": r2(float(cc_emi["net_revenue"].sum()) * 100.0 / cc_total_rev),
        "credit_card_full_1x_aov_brl": r2(float(cc_full["net_revenue"].mean())),
        "credit_card_full_1x_median_brl": r2(float(cc_full["net_revenue"].median())),
        "credit_card_emi_2plus_aov_brl": r2(float(cc_emi["net_revenue"].mean())),
        "credit_card_emi_2plus_median_brl": r2(float(cc_emi["net_revenue"].median())),
        "emi_vs_1x_median_multiplier": r2(float(cc_emi["net_revenue"].median() / cc_full["net_revenue"].median())),
        "emi_vs_1x_aov_multiplier": r2(float(cc_emi["net_revenue"].mean() / cc_full["net_revenue"].mean())),
        "emi_vs_1x_aov_lift_brl": r2(diff_emi_aov),
        "emi_vs_1x_aov_lift_95ci_low_brl": r2(diff_emi_aov - 1.96 * se_emi_aov),
        "emi_vs_1x_aov_lift_95ci_high_brl": r2(diff_emi_aov + 1.96 * se_emi_aov),
        "emi_vs_1x_aov_lift_pct": r2(diff_emi_aov * 100.0 / float(cc_full["net_revenue"].mean())),
        "credit_card_1x_avg_review": r2(float(cc_full["review_score"].mean())),
        "credit_card_emi_avg_review": r2(float(cc_emi["review_score"].mean())),
        "hc3_ols_confounding_control": {
            "raw_emi_minus_1x_review_diff": r4(float(cc_ols.loc[cc_ols["is_emi"], "review_score"].mean() - cc_ols.loc[~cc_ols["is_emi"], "review_score"].mean())),
            "controlled_is_emi_coef": r4(float(ols_hc3.params["is_emi_int"])),
            "controlled_is_emi_pvalue": r4(float(ols_hc3.pvalues["is_emi_int"])),
            "controlled_late_delivery_coef": r4(float(ols_hc3.params["late_delivery_rate"])),
            "controlled_item_qty_coef": r4(float(ols_hc3.params["item_qty"])),
            "ols_r2": r4(float(ols_hc3.rsquared)),
        },
        "by_installment_tier": [
            {
                "tier": str(r["installment_tier"]),
                "orders": int(r["orders"]),
                "order_share_pct": r2(r["orders"] * 100.0 / cc_total_cnt),
                "total_revenue_brl": r2(r["total_revenue_brl"]),
                "revenue_share_pct": r2(r["total_revenue_brl"] * 100.0 / cc_total_rev),
                "aov_brl": r2(r["aov_brl"]),
                "median_order_brl": r2(r["median_order_brl"]),
                "avg_review_score": r2(r["avg_review_score"]),
                "late_delivery_pct": r2(r["late_delivery_pct"]),
            }
            for _, r in cc_tier_df.iterrows()
        ],
        "installment_1_to_10plus_curve": [
            {
                "installments": f"{int(r['inst_cap'])}+" if int(r["inst_cap"]) == 10 else str(int(r["inst_cap"])),
                "orders": int(r["orders"]),
                "aov_brl": r2(r["aov_brl"]),
                "total_revenue_brl": r2(r["total_revenue_brl"]),
                "avg_review_score": r2(r["avg_review_score"]),
            }
            for _, r in inst_curve_df.iterrows()
        ],
    }

    # =========================================================================
    # 7. REGIONAL & MONTHLY TREND BREAKDOWNS
    # =========================================================================
    reg_df = (
        orders.groupby("customer_region")
        .agg(
            orders=("order_id", "count"),
            net_revenue_brl=("net_revenue", "sum"),
            aov_brl=("net_revenue", "mean"),
            freight_ratio_pct=("freight_ratio_pct", "mean"),
            avg_lead_time_days=("delivery_lead_time_avg", "mean"),
            late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0),
            avg_review_score=("review_score", "mean"),
        )
        .reset_index()
        .sort_values("net_revenue_brl", ascending=False)
    )
    state_df = (
        orders.groupby("customer_state")
        .agg(
            orders=("order_id", "count"),
            net_revenue_brl=("net_revenue", "sum"),
            aov_brl=("net_revenue", "mean"),
            avg_lead_time_days=("delivery_lead_time_avg", "mean"),
            late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0),
            avg_review_score=("review_score", "mean"),
        )
        .reset_index()
        .sort_values("net_revenue_brl", ascending=False)
    )
    monthly_df = (
        orders.groupby(["order_month", "month_completeness"])
        .agg(
            orders=("order_id", "count"),
            net_revenue_brl=("net_revenue", "sum"),
            aov_brl=("net_revenue", "mean"),
            late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0),
            avg_review_score=("review_score", "mean"),
        )
        .reset_index()
        .sort_values("order_month")
    )
    full_months = monthly_df[monthly_df["month_completeness"] == "Full Active (2017-01..2018-08)"]
    peak_month_row = full_months.sort_values("net_revenue_brl", ascending=False).iloc[0]
    worst_late_month_row = full_months.sort_values("late_delivery_pct", ascending=False).iloc[0]

    segment_breakdowns = {
        "by_region": [
            {
                "region": str(r["customer_region"]),
                "orders": int(r["orders"]),
                "order_share_pct": r2(r["orders"] * 100.0 / total_orders),
                "net_revenue_brl": r2(r["net_revenue_brl"]),
                "revenue_share_pct": r2(r["net_revenue_brl"] * 100.0 / net_revenue),
                "aov_brl": r2(r["aov_brl"]),
                "freight_ratio_pct": r2(r["freight_ratio_pct"]),
                "avg_lead_time_days": r2(r["avg_lead_time_days"]),
                "late_delivery_pct": r2(r["late_delivery_pct"]),
                "avg_review_score": r2(r["avg_review_score"]),
            }
            for _, r in reg_df.iterrows()
        ],
        "top10_states": [
            {
                "state": str(r["customer_state"]),
                "orders": int(r["orders"]),
                "net_revenue_brl": r2(r["net_revenue_brl"]),
                "revenue_share_pct": r2(r["net_revenue_brl"] * 100.0 / net_revenue),
                "avg_lead_time_days": r2(r["avg_lead_time_days"]),
                "late_delivery_pct": r2(r["late_delivery_pct"]),
                "avg_review_score": r2(r["avg_review_score"]),
            }
            for _, r in state_df.head(10).iterrows()
        ],
        "monthly_trend": [
            {
                "order_month": str(r["order_month"]),
                "month_completeness": str(r["month_completeness"]),
                "orders": int(r["orders"]),
                "net_revenue_brl": r2(r["net_revenue_brl"]),
                "aov_brl": r2(r["aov_brl"]),
                "late_delivery_pct": r2(r["late_delivery_pct"]),
                "avg_review_score": r2(r["avg_review_score"]),
            }
            for _, r in monthly_df.iterrows()
        ],
        "trend_highlights": {
            "full_active_months_count": int(len(full_months)),
            "full_active_months_orders": int(full_months["orders"].sum()),
            "partial_edge_months_orders": int(monthly_df["orders"].sum() - full_months["orders"].sum()),
            "full_active_months_order_share_pct": r2(full_months["orders"].sum() * 100.0 / total_orders),
            "peak_revenue_month": str(peak_month_row["order_month"]),
            "peak_month_orders": int(peak_month_row["orders"]),
            "peak_month_revenue_brl": r2(peak_month_row["net_revenue_brl"]),
            "worst_late_delivery_month": str(worst_late_month_row["order_month"]),
            "worst_late_month_pct": r2(worst_late_month_row["late_delivery_pct"]),
            "worst_late_month_review": r2(worst_late_month_row["avg_review_score"]),
            "jan_2017_orders": int(full_months.loc[full_months["order_month"] == "2017-01", "orders"].iloc[0]),
            "aug_2018_orders": int(full_months.loc[full_months["order_month"] == "2018-08", "orders"].iloc[0]),
        },
    }

    # =========================================================================
    # 8. INFERENTIAL HYPOTHESIS TESTS (Parametric + Non-Parametric)
    # =========================================================================
    inferential_tests = [
        {
            "test": "welch_ttest",
            "comparison": "Review Score: On-Time/Early vs Delayed Orders",
            "statistic": r4(t_del),
            "p_value": float(p_del),
            "effect_size_cohens_d": r2(cohens_d_delay),
            "ci_95": [r2(rev_drop_ci_low, 3), r2(rev_drop_ci_high, 3)],
            "significant_at_0_05": bool(p_del < 0.05),
        },
        {
            "test": "mann_whitney_u",
            "comparison": "Review Score Distribution: On-Time/Early vs Delayed",
            "statistic": r2(u_del),
            "p_value": float(p_u_del),
            "significant_at_0_05": bool(p_u_del < 0.05),
        },
        {
            "test": "spearman_correlation",
            "comparison": "Delivery Delay (Days) vs Review Score",
            "statistic": r4(spear_delay_r),
            "p_value": float(spear_delay_p),
            "significant_at_0_05": bool(spear_delay_p < 0.05),
        },
        {
            "test": "spearman_correlation",
            "comparison": "Total Delivery Lead Time (Days) vs Review Score",
            "statistic": r4(spear_lead_r),
            "p_value": float(spear_lead_p),
            "significant_at_0_05": bool(spear_lead_p < 0.05),
        },
        {
            "test": "chi_square",
            "comparison": "Delayed Delivery vs 1-Star Review Rate",
            "statistic": r2(chi2_late),
            "p_value": float(p_chi2_late),
            "relative_risk_ratio": r2(one_star_risk_ratio),
            "significant_at_0_05": bool(p_chi2_late < 0.05),
        },
        {
            "test": "welch_ttest",
            "comparison": "Credit Card AOV: EMI (>=2x) vs Full Payment (1x)",
            "statistic": r4(t_emi_aov),
            "p_value": float(p_emi_aov),
            "ci_95_brl": [r2(diff_emi_aov - 1.96 * se_emi_aov), r2(diff_emi_aov + 1.96 * se_emi_aov)],
            "significant_at_0_05": bool(p_emi_aov < 0.05),
        },
        {
            "test": "mann_whitney_u",
            "comparison": "Credit Card Order Value (Non-Parametric): EMI (>=2x) vs 1x",
            "statistic": r2(u_emi_aov),
            "p_value": float(p_u_emi_aov),
            "significant_at_0_05": bool(p_u_emi_aov < 0.05),
        },
        {
            "test": "one_way_anova",
            "comparison": "Credit Card AOV across 5 Installment Tiers",
            "statistic": r2(f_emi_anova),
            "p_value": float(p_emi_anova),
            "significant_at_0_05": bool(p_emi_anova < 0.05),
        },
        {
            "test": "kruskal_wallis_h",
            "comparison": "Credit Card Order Value across 5 Installment Tiers (Non-Parametric)",
            "statistic": r2(kw_emi_h),
            "p_value": float(kw_emi_p),
            "significant_at_0_05": bool(kw_emi_p < 0.05),
        },
        {
            "test": "spearman_correlation",
            "comparison": "Credit Card Installment Count vs Order Value",
            "statistic": r4(spear_emi_r),
            "p_value": float(spear_emi_p),
            "significant_at_0_05": bool(spear_emi_p < 0.05),
        },
        {
            "test": "welch_ttest",
            "comparison": "Credit Card Review Score (Uncontrolled): EMI (>=2x) vs Full (1x)",
            "statistic": r4(t_emi_rev),
            "p_value": float(p_emi_rev),
            "significant_at_0_05": bool(p_emi_rev < 0.05),
        },
        {
            "test": "chi_square",
            "comparison": "1st Order Late Delivery vs Repeat Purchase Conversion (All Buyers)",
            "statistic": r4(chi2_rep_late),
            "p_value": float(p_chi2_rep_late),
            "significant_at_0_05": bool(p_chi2_rep_late < 0.05),
        },
    ]

    # =========================================================================
    # 9. HONEST OUT-OF-TIME TEMPORAL ML + VIF + PR-AUC + PERMUTATION IMPORTANCE
    # =========================================================================
    model_df = orders.dropna(
        subset=["review_score", "delivery_delay_avg", "delivery_lead_time_avg", "freight_ratio_pct"]
    ).copy()
    model_df["is_low_review"] = (model_df["review_score"] <= 2).astype(int)

    num_features = [
        "delivery_delay_avg",
        "delivery_lead_time_avg",
        "net_revenue",
        "freight_ratio_pct",
        "item_qty",
        "installments_avg",
    ]
    cat_features = ["customer_region", "payment_type"]

    # VIF check on numeric predictors
    X_vif = sm.add_constant(model_df[num_features])
    vifs = {f: r2(variance_inflation_factor(X_vif.values, i + 1)) for i, f in enumerate(num_features)}
    max_vif = max(vifs.values())

    # Temporal split: Train < 2018-05-01, Out-of-time Test >= 2018-05-01
    train_df = model_df[model_df["order_purchase_date"] < "2018-05-01"]
    test_df = model_df[model_df["order_purchase_date"] >= "2018-05-01"]

    pre = ColumnTransformer([
        ("num", StandardScaler(), num_features),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_features),
    ])
    X_train_t = pre.fit_transform(train_df[num_features + cat_features])
    X_test_t = pre.transform(test_df[num_features + cat_features])
    feature_names = num_features + list(pre.named_transformers_["cat"].get_feature_names_out(cat_features))

    clf = HistGradientBoostingClassifier(max_iter=150, max_depth=5, learning_rate=0.08, random_state=42)
    clf.fit(X_train_t, train_df["is_low_review"])
    y_prob = clf.predict_proba(X_test_t)[:, 1]
    y_pred = (y_prob >= 0.5).astype(int)
    base_rate = float(test_df["is_low_review"].mean())
    pr_auc = float(average_precision_score(test_df["is_low_review"], y_prob))

    perm = permutation_importance(clf, X_test_t, test_df["is_low_review"], n_repeats=5, random_state=42, scoring="roc_auc")
    top_perm = sorted(
        [{"feature": f, "auc_drop": r4(v)} for f, v in zip(feature_names, perm.importances_mean)],
        key=lambda d: d["auc_drop"],
        reverse=True,
    )[:6]

    reg = HistGradientBoostingRegressor(max_iter=150, max_depth=5, learning_rate=0.08, random_state=42)
    reg.fit(X_train_t, train_df["review_score"])
    y_reg_pred = np.clip(reg.predict(X_test_t), 1.0, 5.0)

    predictive_metrics = {
        "model": "HistGradientBoosting (Out-of-Time Temporal Split + Permutation Importance)",
        "split_strategy": "Temporal (Train < 2018-05-01, Test >= 2018-05-01)",
        "sample_size": int(len(model_df)),
        "train_size": int(len(train_df)),
        "test_size": int(len(test_df)),
        "numeric_vifs": vifs,
        "max_vif": max_vif,
        "low_review_classifier": {
            "target": "review_score <= 2 (1-2 Star Risk)",
            "test_positive_base_rate_pct": r2(base_rate * 100.0),
            "roc_auc": r4(roc_auc_score(test_df["is_low_review"], y_prob)),
            "pr_auc": r4(pr_auc),
            "pr_auc_lift_vs_baseline": r2(pr_auc / base_rate),
            "accuracy_pct": r2(accuracy_score(test_df["is_low_review"], y_pred) * 100.0),
            "precision_pct": r2(precision_score(test_df["is_low_review"], y_pred) * 100.0),
            "recall_pct": r2(recall_score(test_df["is_low_review"], y_pred) * 100.0),
            "f1_score": r4(f1_score(test_df["is_low_review"], y_pred)),
            "permutation_importance_top6": top_perm,
        },
        "mae": r4(mean_absolute_error(test_df["review_score"], y_reg_pred)),
        "rmse": r4(root_mean_squared_error(test_df["review_score"], y_reg_pred)),
        "r2": r4(r2_score(test_df["review_score"], y_reg_pred)),
    }

    # =========================================================================
    # 10. SAVE SUMMARY METRICS JSON (03_eda_summary.json)
    # =========================================================================
    summary = {
        "dataset_rows": total_orders,
        "timeframe": {
            "start": str(orders["order_purchase_date"].min().date()),
            "end": str(orders["order_purchase_date"].max().date()),
            "full_active_start": "2017-01",
            "full_active_end": "2018-08",
        },
        "accounting_reconciliation": accounting_reconciliation,
        "data_quality_summary": {
            "raw_orders_before_cleaning": clean_log["rows_before"],
            "delivered_orders_after_cleaning": clean_log["rows_after"],
            "excluded_non_delivered_orders": clean_log["rows_dropped"],
            "excluded_pct": clean_log["dropped_pct"],
            "deduplicated_multi_review_orders": clean_log["data_quality_fixes"]["deduplicated_multi_review_orders"],
            "missing_delivery_date_orders": clean_log["data_quality_fixes"]["delivered_orders_missing_delivery_date_kept_with_null_delay"],
            "missing_review_orders": clean_log["data_quality_fixes"]["delivered_orders_missing_review_kept_with_null_score"],
            "missing_payment_orders_imputed": clean_log["data_quality_fixes"]["delivered_orders_missing_payment_imputed_from_net_revenue"],
            "products_missing_category_imputed": clean_log["data_quality_fixes"]["products_missing_category_imputed_uncategorized"],
            "review_comment_pii_redactions": clean_log["data_quality_fixes"]["review_comment_pii_redactions"],
            "star_schema_table_counts": clean_log["star_schema_tables"],
        },
        "headline_kpis": headline_kpis,
        "non_delivered_summary": non_delivered_summary,
        "delivery_vs_review": delivery_vs_review,
        "category_analysis": category_analysis,
        "repeat_buyer_analysis": repeat_buyer_analysis,
        "rfm_segmentation": rfm_segmentation,
        "emi_analysis": emi_analysis,
        "segment_breakdowns": segment_breakdowns,
        "inferential_tests": inferential_tests,
        "predictive_metrics": predictive_metrics,
    }

    out_path = STATE_DIR / "03_eda_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_eda()
    print(json.dumps({
        "status": "success",
        "accounting_reconciliation": res["accounting_reconciliation"],
        "hc3_ols_confounding": res["emi_analysis"]["hc3_ols_confounding_control"],
        "matured_cohorts": res["repeat_buyer_analysis"]["matured_cohort_right_censoring_checks"],
        "rfm_segmentation": res["rfm_segmentation"],
        "predictive_metrics": res["predictive_metrics"],
    }, indent=2))
