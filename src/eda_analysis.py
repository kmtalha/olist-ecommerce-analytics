"""
Modular EDA, Statistical Hypothesis Testing, Confounding Controls & Diagnostic ML
Reads Star Schema CSVs (`data/processed/star_schema/`) and persists verified metrics
to `data/processed/state/03_eda_summary.json`.

Usage:
    python src/eda_analysis.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    mean_absolute_error,
    precision_recall_curve,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from statsmodels.stats.outliers_influence import variance_inflation_factor

STAR_DIR = Path("data/processed/star_schema")
STATE_DIR = Path("data/processed/state")


def r2(val: float | int | None, digits: int = 2) -> float | None:
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return None
    return round(float(val), digits)


def r4(val: float | int | None) -> float | None:
    return r2(val, 4)


def load_star_schema(star_dir: Path = STAR_DIR) -> dict[str, pd.DataFrame]:
    """Load normalized Star Schema fact and dimension tables."""
    return {
        "orders": pd.read_csv(
            star_dir / "fact_orders.csv",
            parse_dates=[
                "order_purchase_date",
                "order_purchase_timestamp",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ],
        ),
        "items": pd.read_csv(star_dir / "fact_order_items.csv"),
        "products": pd.read_csv(star_dir / "dim_products.csv"),
        "payments": pd.read_csv(star_dir / "fact_payments.csv"),
        "non_del": pd.read_csv(star_dir / "fact_non_delivered_orders.csv"),
    }


def reconcile_grains(
    orders: pd.DataFrame,
    items: pd.DataFrame,
    products: pd.DataFrame,
    payments: pd.DataFrame,
) -> dict[str, Any]:
    """Verify zero fan-out variance between order grain and item grain."""
    ord_gmv = float(orders["net_revenue"].sum())
    item_gmv = float(items["total_item_value"].sum())
    pay_total = float(payments["payment_value"].sum())
    mixed_cat = int(
        (
            items.merge(products[["product_id", "product_category_en"]], on="product_id", how="left")
            .groupby("order_id")["product_category_en"]
            .nunique()
            > 1
        ).sum()
    )
    return {
        "fact_orders_net_revenue_brl": r2(ord_gmv),
        "fact_order_items_total_gmv_brl": r2(item_gmv),
        "orders_vs_items_diff_brl": r2(ord_gmv - item_gmv),
        "fact_payments_total_brl": r2(pay_total),
        "payments_vs_gmv_diff_brl": r2(pay_total - ord_gmv),
        "payments_vs_gmv_diff_pct": r4((pay_total - ord_gmv) * 100.0 / ord_gmv),
        "multi_category_orders_count": mixed_cat,
        "multi_category_orders_pct": r2(mixed_cat * 100.0 / len(orders)),
    }


def compute_headline_kpis(
    orders: pd.DataFrame,
    items: pd.DataFrame,
    non_del: pd.DataFrame,
    rows_before: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute delivered-order headline KPIs and excluded non-delivered tracker."""
    total_orders = int(len(orders))
    total_items = int(len(items))
    active_customers = int(orders["customer_unique_id"].nunique())
    net_rev = float(orders["net_revenue"].sum())
    item_rev = float(orders["item_revenue"].sum())
    freight_val = float(orders["freight_value"].sum())
    freight_pct = (freight_val / net_rev) * 100.0

    rev_v = orders.dropna(subset=["review_score"])
    del_v = orders.dropna(subset=["delivery_delay_avg"])
    late_cnt = int((del_v["delivery_delay_avg"] > 0).sum())
    late_pct = float((del_v["delivery_delay_avg"] > 0).mean() * 100.0)

    cust = orders.groupby("customer_unique_id").agg(
        n_ord=("order_id", "nunique"), rev=("net_revenue", "sum")
    )
    rep_cnt = int((cust["n_ord"] >= 2).sum())
    rep_rev = float(cust.loc[cust["n_ord"] >= 2, "rev"].sum())

    kpis = {
        "currency": "BRL",
        "total_delivered_orders": total_orders,
        "total_delivered_items": total_items,
        "active_unique_customers": active_customers,
        "net_revenue_brl": r2(net_rev),
        "item_revenue_brl": r2(item_rev),
        "freight_revenue_brl": r2(freight_val),
        "total_payment_value_brl": r2(float(orders["payment_value"].sum())),
        "freight_share_pct": r2(freight_pct),
        "product_revenue_share_pct": r2(100.0 - freight_pct),
        "average_order_value_brl": r2(net_rev / total_orders),
        "median_order_value_brl": r2(float(orders["net_revenue"].median())),
        "order_value_skewness": r2(float(orders["net_revenue"].skew())),
        "average_item_revenue_per_order_brl": r2(item_rev / total_orders),
        "avg_items_per_order": r2(total_items / total_orders),
        "reviewed_orders_count": int(len(rev_v)),
        "avg_review_score": r2(float(rev_v["review_score"].mean())),
        "five_star_pct": r2(float((rev_v["review_score"] == 5).mean() * 100.0)),
        "one_star_pct": r2(float((rev_v["review_score"] == 1).mean() * 100.0)),
        "low_review_1_2_star_pct": r2(float((rev_v["review_score"] <= 2).mean() * 100.0)),
        "delivery_dated_orders_count": int(len(del_v)),
        "late_delivery_count": late_cnt,
        "ontime_delivery_count": int(len(del_v) - late_cnt),
        "late_delivery_pct": r2(late_pct),
        "ontime_delivery_pct": r2(100.0 - late_pct),
        "avg_delivery_lead_time_days": r2(float(del_v["delivery_lead_time_avg"].mean())),
        "median_delivery_lead_time_days": r2(float(del_v["delivery_lead_time_avg"].median())),
        "avg_delivery_delay_days": r2(float(del_v["delivery_delay_avg"].mean())),
        "median_delivery_delay_days": r2(float(del_v["delivery_delay_avg"].median())),
        "repeat_buyers_count": rep_cnt,
        "onetime_buyers_count": active_customers - rep_cnt,
        "repeat_buyer_rate_pct": r2(rep_cnt * 100.0 / active_customers),
        "repeat_buyer_revenue_brl": r2(rep_rev),
        "repeat_buyer_revenue_share_pct": r2(rep_rev * 100.0 / net_rev),
    }

    nd_agg = (
        non_del.groupby("order_status")
        .agg(orders=("order_id", "count"), payment_value_brl=("payment_value", "sum"))
        .reset_index()
        .sort_values("orders", ascending=False)
    )
    nd_tot = float(non_del["payment_value"].sum())
    cu = non_del[non_del["order_status"].isin(["canceled", "unavailable"])]
    non_del_summary = {
        "total_excluded_orders": int(len(non_del)),
        "excluded_pct_of_raw_orders": r2(len(non_del) * 100.0 / rows_before),
        "total_excluded_payment_value_brl": r2(nd_tot),
        "canceled_plus_unavailable_orders": int(len(cu)),
        "canceled_plus_unavailable_pct_of_raw": r2(len(cu) * 100.0 / rows_before),
        "canceled_plus_unavailable_value_brl": r2(float(cu["payment_value"].sum())),
        "in_flight_orders": int(len(non_del) - len(cu)),
        "in_flight_value_brl": r2(nd_tot - float(cu["payment_value"].sum())),
        "by_status": [
            {
                "order_status": str(row["order_status"]),
                "orders": int(row["orders"]),
                "share_of_raw_pct": r2(row["orders"] * 100.0 / rows_before),
                "payment_value_brl": r2(row["payment_value_brl"]),
            }
            for _, row in nd_agg.iterrows()
        ],
    }
    return kpis, non_del_summary


def _assign_delay_bucket(d: float) -> str:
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


def analyze_delivery_sla(orders: pd.DataFrame) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Quantify delivery delay cliff vs. review scores with parametric & non-parametric tests."""
    dr = orders.dropna(subset=["delivery_delay_avg", "review_score"]).copy()
    dr["is_late"] = dr["delivery_delay_avg"] > 0
    dr["is_one_star"] = dr["review_score"] == 1
    dr["is_five_star"] = dr["review_score"] == 5

    on_s = dr.loc[~dr["is_late"], "review_score"]
    lt_s = dr.loc[dr["is_late"], "review_score"]
    t_del, p_del = stats.ttest_ind(on_s, lt_s, equal_var=False)
    u_del, p_u_del = stats.mannwhitneyu(on_s, lt_s, alternative="two-sided")
    sp_d_r, sp_d_p = stats.spearmanr(dr["delivery_delay_avg"], dr["review_score"])
    sp_l_r, sp_l_p = stats.spearmanr(dr["delivery_lead_time_avg"], dr["review_score"])
    chi2_l, p_chi2_l, _, _ = stats.chi2_contingency(pd.crosstab(dr["is_late"], dr["is_one_star"]))

    diff = float(on_s.mean() - lt_s.mean())
    se = float(np.sqrt(on_s.var(ddof=1) / len(on_s) + lt_s.var(ddof=1) / len(lt_s)))
    cohens_d = diff / math.sqrt((on_s.var(ddof=1) + lt_s.var(ddof=1)) / 2.0)
    on_1s = float(dr.loc[~dr["is_late"], "is_one_star"].mean() * 100.0)
    lt_1s = float(dr.loc[dr["is_late"], "is_one_star"].mean() * 100.0)
    rr_1s = lt_1s / on_1s

    bucket_order = [
        "Very Early (>10d early)", "Early (5-10d early)", "On-Time (0-5d early)",
        "Slightly Late (1-3d)", "Moderately Late (4-7d)", "Severely Late (8-14d)",
        "Extreme Delay (15+d)",
    ]
    dr["delay_bucket"] = dr["delivery_delay_avg"].map(_assign_delay_bucket)
    bdf = (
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

    delivery_block = {
        "paired_orders_count": int(len(dr)),
        "ontime_orders": int(len(on_s)),
        "ontime_pct": r2(len(on_s) * 100.0 / len(dr)),
        "ontime_avg_review": r2(float(on_s.mean())),
        "ontime_one_star_pct": r2(on_1s),
        "ontime_five_star_pct": r2(float(dr.loc[~dr["is_late"], "is_five_star"].mean() * 100.0)),
        "late_orders": int(len(lt_s)),
        "late_pct": r2(len(lt_s) * 100.0 / len(dr)),
        "late_avg_review": r2(float(lt_s.mean())),
        "late_one_star_pct": r2(lt_1s),
        "late_five_star_pct": r2(float(dr.loc[dr["is_late"], "is_five_star"].mean() * 100.0)),
        "review_score_drop_points": r2(diff),
        "review_drop_95ci_low": r2(diff - 1.96 * se, 3),
        "review_drop_95ci_high": r2(diff + 1.96 * se, 3),
        "one_star_relative_risk_ratio": r2(rr_1s),
        "cohens_d": r2(cohens_d),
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
            for _, row in bdf.iterrows()
        ],
    }
    tests = [
        {"test": "welch_ttest", "comparison": "Review Score: On-Time/Early vs Delayed Orders", "statistic": r4(t_del), "p_value": float(p_del), "effect_size_cohens_d": r2(cohens_d), "ci_95": [r2(diff - 1.96 * se, 3), r2(diff + 1.96 * se, 3)], "significant_at_0_05": bool(p_del < 0.05)},
        {"test": "mann_whitney_u", "comparison": "Review Score Distribution: On-Time/Early vs Delayed", "statistic": r2(u_del), "p_value": float(p_u_del), "significant_at_0_05": bool(p_u_del < 0.05)},
        {"test": "spearman_correlation", "comparison": "Delivery Delay (Days) vs Review Score", "statistic": r4(sp_d_r), "p_value": float(sp_d_p), "significant_at_0_05": bool(sp_d_p < 0.05)},
        {"test": "spearman_correlation", "comparison": "Total Delivery Lead Time (Days) vs Review Score", "statistic": r4(sp_l_r), "p_value": float(sp_l_p), "significant_at_0_05": bool(sp_l_p < 0.05)},
        {"test": "chi_square", "comparison": "Delayed Delivery vs 1-Star Review Rate", "statistic": r2(chi2_l), "p_value": float(p_chi2_l), "relative_risk_ratio": r2(rr_1s), "significant_at_0_05": bool(p_chi2_l < 0.05)},
    ]
    return delivery_block, tests


def _format_cat_records(df_sub: pd.DataFrame) -> list[dict[str, Any]]:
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


def analyze_categories(
    items: pd.DataFrame,
    products: pd.DataFrame,
    orders: pd.DataFrame,
) -> dict[str, Any]:
    """Compute exact item-grain category GMV, quality rankings, and on-time confounding."""
    enriched = (
        items.merge(products[["product_id", "product_category_en"]], on="product_id", how="left")
        .merge(
            orders[["order_id", "review_score", "late_delivery_rate", "delivery_lead_time_avg", "item_qty"]],
            on="order_id",
            how="left",
        )
    )
    enriched["product_category_en"] = enriched["product_category_en"].fillna("uncategorized")
    total_gmv = float(enriched["total_item_value"].sum())

    cat_stats = (
        enriched.groupby("product_category_en")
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
    cat_stats["gmv_share_pct"] = cat_stats["total_gmv_brl"] * 100.0 / total_gmv
    cat_stats["freight_ratio_pct"] = cat_stats["freight_brl"] * 100.0 / cat_stats["total_gmv_brl"]

    spotlight = ["office_furniture", "bed_bath_table", "furniture_decor", "health_beauty", "books_general_interest"]
    confounding = []
    for cat in spotlight:
        sub = enriched[enriched["product_category_en"] == cat].dropna(subset=["review_score", "late_delivery_rate"])
        confounding.append({
            "category": cat,
            "ontime_avg_review": r2(sub.loc[sub["late_delivery_rate"] == 0, "review_score"].mean()),
            "late_avg_review": r2(sub.loc[sub["late_delivery_rate"] == 1, "review_score"].mean()),
            "avg_items_per_order": r2(sub["item_qty"].mean()),
        })

    top10 = cat_stats.sort_values("total_gmv_brl", ascending=False).head(10)
    meaningful = cat_stats[cat_stats["unique_orders"] >= 100]
    return {
        "total_categories": int(len(cat_stats)),
        "meaningful_volume_min_orders": 100,
        "meaningful_categories_count": int(len(meaningful)),
        "top10_revenue_combined_share_pct": r2(float(top10["gmv_share_pct"].sum())),
        "top10_by_revenue": _format_cat_records(top10),
        "worst10_by_review_min100_orders": _format_cat_records(meaningful.sort_values("avg_review_score").head(10)),
        "best10_by_review_min100_orders": _format_cat_records(meaningful.sort_values("avg_review_score", ascending=False).head(10)),
        "worst10_by_late_delivery_min100_orders": _format_cat_records(meaningful.sort_values("late_delivery_pct", ascending=False).head(10)),
        "ontime_vs_late_confounding_check": confounding,
    }


def _assign_rfm_segment(row: pd.Series) -> str:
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


def compute_rfm_segments(orders: pd.DataFrame) -> dict[str, Any]:
    """Segment unique buyers by Recency, Frequency, and Monetary quintiles."""
    net_rev = float(orders["net_revenue"].sum())
    snapshot = orders["order_purchase_date"].max() + pd.Timedelta(days=1)
    rfm = orders.groupby("customer_unique_id").agg(
        last_purchase=("order_purchase_date", "max"),
        frequency=("order_id", "nunique"),
        monetary=("net_revenue", "sum"),
        avg_review=("review_score", "mean"),
    ).reset_index()
    rfm["recency_days"] = (snapshot - rfm["last_purchase"]).dt.days
    rfm["r_score"] = pd.qcut(rfm["recency_days"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]).astype(int)
    rfm["m_score"] = pd.qcut(rfm["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    rfm["rfm_segment"] = rfm.apply(_assign_rfm_segment, axis=1)

    agg = (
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
    return {
        "snapshot_date": str(snapshot.date()),
        "total_unique_buyers": int(len(rfm)),
        "segments": [
            {
                "segment": str(r["rfm_segment"]),
                "customers": int(r["customers"]),
                "customer_share_pct": r2(r["customers"] * 100.0 / len(rfm)),
                "total_revenue_brl": r2(r["total_revenue_brl"]),
                "revenue_share_pct": r2(r["total_revenue_brl"] * 100.0 / net_rev),
                "avg_recency_days": r2(r["avg_recency_days"]),
                "avg_frequency": r2(r["avg_frequency"]),
                "avg_monetary_brl": r2(r["avg_monetary_brl"]),
                "avg_review_score": r2(r["avg_review_score"]),
            }
            for _, r in agg.iterrows()
        ],
    }


def analyze_rfm_cohorts(
    orders: pd.DataFrame,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Compute repeat retention, matured 90d/180d right-censoring cohorts, and RFM segments."""
    net_rev = float(orders["net_revenue"].sum())
    orders_s = orders.sort_values(["customer_unique_id", "order_purchase_timestamp"]).copy()
    orders_s["order_rank"] = orders_s.groupby("customer_unique_id").cumcount() + 1

    cust = orders_s.groupby("customer_unique_id").agg(
        first_date=("order_purchase_date", "first"),
        delivered_orders=("order_id", "nunique"),
        distinct_days=("order_purchase_date", "nunique"),
        total_ltv_brl=("net_revenue", "sum"),
        avg_order_value_brl=("net_revenue", "mean"),
        avg_review_score=("review_score", "mean"),
        first_category=("product_category_en", "first"),
        first_order_late=("late_delivery_rate", "first"),
    ).reset_index()
    cust["is_repeat"] = cust["delivered_orders"] >= 2
    cust["is_multiday_repeat"] = cust["distinct_days"] >= 2

    gap = (
        orders_s[orders_s["order_rank"] == 1][["customer_unique_id", "order_purchase_timestamp"]]
        .merge(orders_s[orders_s["order_rank"] == 2][["customer_unique_id", "order_purchase_timestamp"]], on="customer_unique_id", suffixes=("_1", "_2"))
    )
    gap["gap_days"] = (gap["order_purchase_timestamp_2"] - gap["order_purchase_timestamp_1"]).dt.total_seconds() / 86400.0

    valid = cust.dropna(subset=["first_order_late"])
    chi2_rep, p_chi2_rep, _, _ = stats.chi2_contingency(pd.crosstab(valid["first_order_late"] > 0, valid["is_repeat"]))

    matured: dict[str, Any] = {}
    for key, cutoff in [("min_90d_window", "2018-05-31"), ("min_180d_window", "2018-02-28")]:
        sub = valid[valid["first_date"] <= cutoff]
        _, p_any, _, _ = stats.chi2_contingency(pd.crosstab(sub["first_order_late"] > 0, sub["is_repeat"]))
        _, p_md, _, _ = stats.chi2_contingency(pd.crosstab(sub["first_order_late"] > 0, sub["is_multiday_repeat"]))
        matured[key] = {
            "first_order_cutoff": cutoff,
            "n_buyers": int(len(sub)),
            "overall_repeat_rate_pct": r2(float(sub["is_repeat"].mean() * 100.0)),
            "repeat_ontime_pct": r2(float(sub.loc[sub["first_order_late"] == 0, "is_repeat"].mean() * 100.0)),
            "repeat_late_pct": r2(float(sub.loc[sub["first_order_late"] == 1, "is_repeat"].mean() * 100.0)),
            "p_value_any_repeat": r4(p_any),
            "multiday_repeat_ontime_pct": r2(float(sub.loc[sub["first_order_late"] == 0, "is_multiday_repeat"].mean() * 100.0)),
            "multiday_repeat_late_pct": r2(float(sub.loc[sub["first_order_late"] == 1, "is_multiday_repeat"].mean() * 100.0)),
            "p_value_multiday_repeat": r4(p_md),
        }

    rep_seg = cust[cust["is_repeat"]]
    one_seg = cust[~cust["is_repeat"]]
    freq_dist = cust["delivered_orders"].apply(lambda x: str(x) if x <= 3 else "4+").value_counts()
    cat_rep = (
        cust.groupby("first_category")
        .agg(unique_buyers=("customer_unique_id", "count"), repeat_buyers=("is_repeat", "sum"), repeat_rate_pct=("is_repeat", lambda s: s.mean() * 100.0))
        .reset_index()
    )
    top_cat_rep = cat_rep[cat_rep["unique_buyers"] >= 500].sort_values("repeat_rate_pct", ascending=False).head(8)

    repeat_block = {
        "total_unique_delivered_buyers": int(len(cust)),
        "repeat_buyers_2plus_orders": int(len(rep_seg)),
        "repeat_buyer_rate_pct": r2(len(rep_seg) * 100.0 / len(cust)),
        "multiday_repeat_buyers": int(cust["is_multiday_repeat"].sum()),
        "multiday_repeat_rate_pct": r2(float(cust["is_multiday_repeat"].mean() * 100.0)),
        "same_day_split_repeat_buyers": int((gap["gap_days"] < 1.0).sum()),
        "same_day_share_of_repeat_pct": r2(float((gap["gap_days"] < 1.0).mean() * 100.0)),
        "median_days_between_1st_and_2nd_order": r2(float(gap["gap_days"].median())),
        "mean_days_between_1st_and_2nd_order": r2(float(gap["gap_days"].mean())),
        "max_orders_by_single_buyer": int(cust["delivered_orders"].max()),
        "onetime_buyer_ltv_brl": r2(float(one_seg["total_ltv_brl"].mean())),
        "repeat_buyer_ltv_brl": r2(float(rep_seg["total_ltv_brl"].mean())),
        "repeat_ltv_multiplier": r2(float(rep_seg["total_ltv_brl"].mean() / one_seg["total_ltv_brl"].mean())),
        "onetime_buyer_aov_brl": r2(float(one_seg["avg_order_value_brl"].mean())),
        "repeat_buyer_aov_brl": r2(float(rep_seg["avg_order_value_brl"].mean())),
        "onetime_buyer_avg_review": r2(float(one_seg["avg_review_score"].mean())),
        "repeat_buyer_avg_review": r2(float(rep_seg["avg_review_score"].mean())),
        "repeat_revenue_brl": r2(float(rep_seg["total_ltv_brl"].sum())),
        "repeat_revenue_share_pct": r2(float(rep_seg["total_ltv_brl"].sum()) * 100.0 / net_rev),
        "repeat_rate_after_ontime_1st_order_pct": r2(float(valid.loc[valid["first_order_late"] == 0, "is_repeat"].mean() * 100.0)),
        "repeat_rate_after_late_1st_order_pct": r2(float(valid.loc[valid["first_order_late"] == 1, "is_repeat"].mean() * 100.0)),
        "matured_cohort_right_censoring_checks": matured,
        "repeat_category_min_buyers": 500,
        "order_frequency_distribution": [
            {"orders_bucket": k, "customers": int(freq_dist.get(k, 0)), "share_pct": r2(freq_dist.get(k, 0) * 100.0 / len(cust))}
            for k in ["1", "2", "3", "4+"]
        ],
        "top_first_categories_by_repeat_min500": [
            {"category": str(r["first_category"]), "unique_buyers": int(r["unique_buyers"]), "repeat_buyers": int(r["repeat_buyers"]), "repeat_rate_pct": r2(r["repeat_rate_pct"])}
            for _, r in top_cat_rep.iterrows()
        ],
    }
    chi2_test = {
        "test": "chi_square",
        "comparison": "1st Order Late Delivery vs Repeat Purchase Conversion (All Buyers)",
        "statistic": r4(chi2_rep),
        "p_value": float(p_chi2_rep),
        "significant_at_0_05": bool(p_chi2_rep < 0.05),
    }
    return repeat_block, compute_rfm_segments(orders), chi2_test


def run_confounding_ols(
    orders: pd.DataFrame,
    payments: pd.DataFrame,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Analyze payment mix, credit card EMI AOV lift, and HC3 robust multivariate OLS."""
    pay_val = float(payments["payment_value"].sum())
    pay_txns = int(len(payments))
    pay_mix = (
        payments.groupby("payment_type")
        .agg(transactions=("order_id", "count"), total_value_brl=("payment_value", "sum"), avg_payment_brl=("payment_value", "mean"), avg_installments=("payment_installments", "mean"))
        .reset_index()
        .sort_values("total_value_brl", ascending=False)
    )

    cc = orders[orders["payment_type"] == "credit_card"].copy()
    cc["is_emi"] = cc["installments_avg"] >= 2
    cc_1x = cc[~cc["is_emi"]]
    cc_emi = cc[cc["is_emi"]]

    t_aov, p_aov = stats.ttest_ind(cc_emi["net_revenue"], cc_1x["net_revenue"], equal_var=False)
    u_aov, p_u_aov = stats.mannwhitneyu(cc_emi["net_revenue"], cc_1x["net_revenue"], alternative="two-sided")
    t_rev, p_rev = stats.ttest_ind(cc_emi["review_score"].dropna(), cc_1x["review_score"].dropna(), equal_var=False)
    sp_r, sp_p = stats.spearmanr(cc["installments_avg"], cc["net_revenue"])

    diff_aov = float(cc_emi["net_revenue"].mean() - cc_1x["net_revenue"].mean())
    se_aov = float(np.sqrt(cc_emi["net_revenue"].var(ddof=1) / len(cc_emi) + cc_1x["net_revenue"].var(ddof=1) / len(cc_1x)))

    tiers = ["1x (Full)", "2-3x", "4-6x", "7-10x", "11+x"]
    groups = [cc.loc[cc["installment_tier"] == t, "net_revenue"].values for t in tiers]
    f_anova, p_anova = stats.f_oneway(*groups)
    kw_h, kw_p = stats.kruskal(*groups)

    cc_ols = cc.dropna(subset=["review_score", "late_delivery_rate", "delivery_lead_time_avg"]).copy()
    cc_ols["is_emi_int"] = cc_ols["is_emi"].astype(int)
    cc_ols["log_rev"] = np.log1p(cc_ols["net_revenue"])
    X_ols = sm.add_constant(cc_ols[["is_emi_int", "late_delivery_rate", "delivery_lead_time_avg", "log_rev", "item_qty"]])
    fit = sm.OLS(cc_ols["review_score"], X_ols).fit(cov_type="HC3")

    tier_df = (
        cc.groupby("installment_tier")
        .agg(orders=("order_id", "count"), total_revenue_brl=("net_revenue", "sum"), aov_brl=("net_revenue", "mean"), median_order_brl=("net_revenue", "median"), avg_review_score=("review_score", "mean"), late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0))
        .reindex(tiers)
        .reset_index()
    )
    cc["inst_cap"] = cc["installments_avg"].clip(upper=10).astype(int)
    curve_df = cc.groupby("inst_cap").agg(orders=("order_id", "count"), aov_brl=("net_revenue", "mean"), total_revenue_brl=("net_revenue", "sum"), avg_review_score=("review_score", "mean")).reset_index()

    cc_rev = float(cc["net_revenue"].sum())
    cc_cnt = int(len(cc))
    emi_block = {
        "total_payment_transactions_value_brl": r2(pay_val),
        "payment_type_mix": [
            {"payment_type": str(r["payment_type"]), "transactions": int(r["transactions"]), "txn_share_pct": r2(r["transactions"] * 100.0 / pay_txns), "total_value_brl": r2(r["total_value_brl"]), "value_share_pct": r2(r["total_value_brl"] * 100.0 / pay_val), "avg_payment_brl": r2(r["avg_payment_brl"]), "avg_installments": r2(r["avg_installments"])}
            for _, r in pay_mix.iterrows()
        ],
        "credit_card_orders_count": cc_cnt,
        "credit_card_revenue_brl": r2(cc_rev),
        "credit_card_revenue_skewness": r2(float(cc["net_revenue"].skew())),
        "credit_card_avg_installments": r2(float(cc["installments_avg"].mean())),
        "credit_card_emi_orders_count": int(len(cc_emi)),
        "credit_card_emi_order_share_pct": r2(len(cc_emi) * 100.0 / cc_cnt),
        "credit_card_emi_revenue_brl": r2(float(cc_emi["net_revenue"].sum())),
        "credit_card_emi_revenue_share_pct": r2(float(cc_emi["net_revenue"].sum()) * 100.0 / cc_rev),
        "credit_card_full_1x_aov_brl": r2(float(cc_1x["net_revenue"].mean())),
        "credit_card_full_1x_median_brl": r2(float(cc_1x["net_revenue"].median())),
        "credit_card_emi_2plus_aov_brl": r2(float(cc_emi["net_revenue"].mean())),
        "credit_card_emi_2plus_median_brl": r2(float(cc_emi["net_revenue"].median())),
        "emi_vs_1x_median_multiplier": r2(float(cc_emi["net_revenue"].median() / cc_1x["net_revenue"].median())),
        "emi_vs_1x_aov_multiplier": r2(float(cc_emi["net_revenue"].mean() / cc_1x["net_revenue"].mean())),
        "emi_vs_1x_aov_lift_brl": r2(diff_aov),
        "emi_vs_1x_aov_lift_95ci_low_brl": r2(diff_aov - 1.96 * se_aov),
        "emi_vs_1x_aov_lift_95ci_high_brl": r2(diff_aov + 1.96 * se_aov),
        "emi_vs_1x_aov_lift_pct": r2(diff_aov * 100.0 / float(cc_1x["net_revenue"].mean())),
        "credit_card_1x_avg_review": r2(float(cc_1x["review_score"].mean())),
        "credit_card_emi_avg_review": r2(float(cc_emi["review_score"].mean())),
        "hc3_ols_confounding_control": {
            "raw_emi_minus_1x_review_diff": r4(float(cc_ols.loc[cc_ols["is_emi"], "review_score"].mean() - cc_ols.loc[~cc_ols["is_emi"], "review_score"].mean())),
            "controlled_is_emi_coef": r4(float(fit.params["is_emi_int"])),
            "controlled_is_emi_pvalue": r4(float(fit.pvalues["is_emi_int"])),
            "controlled_late_delivery_coef": r4(float(fit.params["late_delivery_rate"])),
            "controlled_item_qty_coef": r4(float(fit.params["item_qty"])),
            "ols_r2": r4(float(fit.rsquared)),
        },
        "by_installment_tier": [
            {"tier": str(r["installment_tier"]), "orders": int(r["orders"]), "order_share_pct": r2(r["orders"] * 100.0 / cc_cnt), "total_revenue_brl": r2(r["total_revenue_brl"]), "revenue_share_pct": r2(r["total_revenue_brl"] * 100.0 / cc_rev), "aov_brl": r2(r["aov_brl"]), "median_order_brl": r2(r["median_order_brl"]), "avg_review_score": r2(r["avg_review_score"]), "late_delivery_pct": r2(r["late_delivery_pct"])}
            for _, r in tier_df.iterrows()
        ],
        "installment_1_to_10plus_curve": [
            {"installments": f"{int(r['inst_cap'])}+" if int(r["inst_cap"]) == 10 else str(int(r["inst_cap"])), "orders": int(r["orders"]), "aov_brl": r2(r["aov_brl"]), "total_revenue_brl": r2(r["total_revenue_brl"]), "avg_review_score": r2(r["avg_review_score"])}
            for _, r in curve_df.iterrows()
        ],
    }
    tests = [
        {"test": "welch_ttest", "comparison": "Credit Card AOV: EMI (>=2x) vs Full Payment (1x)", "statistic": r4(t_aov), "p_value": float(p_aov), "ci_95_brl": [r2(diff_aov - 1.96 * se_aov), r2(diff_aov + 1.96 * se_aov)], "significant_at_0_05": bool(p_aov < 0.05)},
        {"test": "mann_whitney_u", "comparison": "Credit Card Order Value (Non-Parametric): EMI (>=2x) vs 1x", "statistic": r2(u_aov), "p_value": float(p_u_aov), "significant_at_0_05": bool(p_u_aov < 0.05)},
        {"test": "one_way_anova", "comparison": "Credit Card AOV across 5 Installment Tiers", "statistic": r2(f_anova), "p_value": float(p_anova), "significant_at_0_05": bool(p_anova < 0.05)},
        {"test": "kruskal_wallis_h", "comparison": "Credit Card Order Value across 5 Installment Tiers (Non-Parametric)", "statistic": r2(kw_h), "p_value": float(kw_p), "significant_at_0_05": bool(kw_p < 0.05)},
        {"test": "spearman_correlation", "comparison": "Credit Card Installment Count vs Order Value", "statistic": r4(sp_r), "p_value": float(sp_p), "significant_at_0_05": bool(sp_p < 0.05)},
        {"test": "welch_ttest", "comparison": "Credit Card Review Score (Uncontrolled): EMI (>=2x) vs Full (1x)", "statistic": r4(t_rev), "p_value": float(p_rev), "significant_at_0_05": bool(p_rev < 0.05)},
    ]
    return emi_block, tests


def analyze_regions_and_trends(orders: pd.DataFrame) -> dict[str, Any]:
    """Build regional, top-10 state, and monthly trend summaries."""
    tot_ord = int(len(orders))
    net_rev = float(orders["net_revenue"].sum())

    reg_df = orders.groupby("customer_region").agg(
        orders=("order_id", "count"), net_revenue_brl=("net_revenue", "sum"), aov_brl=("net_revenue", "mean"),
        freight_ratio_pct=("freight_ratio_pct", "mean"), avg_lead_time_days=("delivery_lead_time_avg", "mean"),
        late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0), avg_review_score=("review_score", "mean"),
    ).reset_index().sort_values("net_revenue_brl", ascending=False)

    st_df = orders.groupby("customer_state").agg(
        orders=("order_id", "count"), net_revenue_brl=("net_revenue", "sum"),
        avg_lead_time_days=("delivery_lead_time_avg", "mean"), late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0),
        avg_review_score=("review_score", "mean"),
    ).reset_index().sort_values("net_revenue_brl", ascending=False)

    m_df = orders.groupby(["order_month", "month_completeness"]).agg(
        orders=("order_id", "count"), net_revenue_brl=("net_revenue", "sum"), aov_brl=("net_revenue", "mean"),
        late_delivery_pct=("late_delivery_rate", lambda s: s.mean() * 100.0), avg_review_score=("review_score", "mean"),
    ).reset_index().sort_values("order_month")

    full_m = m_df[m_df["month_completeness"] == "Full Active (2017-01..2018-08)"]
    peak = full_m.sort_values("net_revenue_brl", ascending=False).iloc[0]
    worst = full_m.sort_values("late_delivery_pct", ascending=False).iloc[0]

    return {
        "by_region": [
            {"region": str(r["customer_region"]), "orders": int(r["orders"]), "order_share_pct": r2(r["orders"] * 100.0 / tot_ord), "net_revenue_brl": r2(r["net_revenue_brl"]), "revenue_share_pct": r2(r["net_revenue_brl"] * 100.0 / net_rev), "aov_brl": r2(r["aov_brl"]), "freight_ratio_pct": r2(r["freight_ratio_pct"]), "avg_lead_time_days": r2(r["avg_lead_time_days"]), "late_delivery_pct": r2(r["late_delivery_pct"]), "avg_review_score": r2(r["avg_review_score"])}
            for _, r in reg_df.iterrows()
        ],
        "top10_states": [
            {"state": str(r["customer_state"]), "orders": int(r["orders"]), "net_revenue_brl": r2(r["net_revenue_brl"]), "revenue_share_pct": r2(r["net_revenue_brl"] * 100.0 / net_rev), "avg_lead_time_days": r2(r["avg_lead_time_days"]), "late_delivery_pct": r2(r["late_delivery_pct"]), "avg_review_score": r2(r["avg_review_score"])}
            for _, r in st_df.head(10).iterrows()
        ],
        "monthly_trend": [
            {"order_month": str(r["order_month"]), "month_completeness": str(r["month_completeness"]), "orders": int(r["orders"]), "net_revenue_brl": r2(r["net_revenue_brl"]), "aov_brl": r2(r["aov_brl"]), "late_delivery_pct": r2(r["late_delivery_pct"]), "avg_review_score": r2(r["avg_review_score"])}
            for _, r in m_df.iterrows()
        ],
        "trend_highlights": {
            "full_active_months_count": int(len(full_m)),
            "full_active_months_orders": int(full_m["orders"].sum()),
            "partial_edge_months_orders": int(m_df["orders"].sum() - full_m["orders"].sum()),
            "full_active_months_order_share_pct": r2(full_m["orders"].sum() * 100.0 / tot_ord),
            "peak_revenue_month": str(peak["order_month"]),
            "peak_month_orders": int(peak["orders"]),
            "peak_month_revenue_brl": r2(peak["net_revenue_brl"]),
            "worst_late_delivery_month": str(worst["order_month"]),
            "worst_late_month_pct": r2(worst["late_delivery_pct"]),
            "worst_late_month_review": r2(worst["avg_review_score"]),
            "jan_2017_orders": int(full_m.loc[full_m["order_month"] == "2017-01", "orders"].iloc[0]),
            "aug_2018_orders": int(full_m.loc[full_m["order_month"] == "2018-08", "orders"].iloc[0]),
        },
    }


def _find_optimal_pr_threshold(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """Pick F1-maximizing probability threshold on a validation Precision-Recall curve."""
    prec, rec, thresh = precision_recall_curve(y_true, y_prob)
    denom = prec[:-1] + rec[:-1]
    f1s = np.divide(2 * prec[:-1] * rec[:-1], denom, out=np.zeros_like(denom), where=denom > 0)
    return float(thresh[int(np.argmax(f1s))])


def _evaluate_binary_model(y_true: np.ndarray, y_prob: np.ndarray, threshold: float) -> dict[str, Any]:
    """Compute ROC-AUC, PR-AUC, Top-20% risk decile capture, and thresholded metrics."""
    base_rate = float(np.mean(y_true))
    pr_auc = float(average_precision_score(y_true, y_prob))
    y_pred = (y_prob >= threshold).astype(int)

    top_k = max(1, int(round(0.20 * len(y_true))))
    top_idx = np.argsort(y_prob)[::-1][:top_k]
    top20_capture = float(y_true[top_idx].sum() / max(1, y_true.sum())) * 100.0

    return {
        "roc_auc": r4(roc_auc_score(y_true, y_prob)),
        "pr_auc": r4(pr_auc),
        "pr_auc_lift_vs_baseline": r2(pr_auc / base_rate),
        "tuned_threshold": r4(threshold),
        "tuned_accuracy_pct": r2(accuracy_score(y_true, y_pred) * 100.0),
        "tuned_precision_pct": r2(precision_score(y_true, y_pred, zero_division=0) * 100.0),
        "tuned_recall_pct": r2(recall_score(y_true, y_pred, zero_division=0) * 100.0),
        "tuned_f1_score": r4(f1_score(y_true, y_pred, zero_division=0)),
        "top_20pct_risk_capture_pct": r2(top20_capture),
        "top_20pct_capture_lift": r2(top20_capture / 20.0),
    }


def train_and_tune_models(orders: pd.DataFrame) -> dict[str, Any]:
    """
    Post-delivery diagnostic / root-cause risk model (not checkout-time prediction,
    because delivery_delay_avg and delivery_lead_time_avg are observed post-delivery).
    Compares LogisticRegression baseline vs HistGradientBoosting on out-of-time split,
    with PR-curve threshold tuned strictly on an internal temporal validation slice.
    """
    mdf = orders.dropna(subset=["review_score", "delivery_delay_avg", "delivery_lead_time_avg", "freight_ratio_pct"]).copy()
    mdf["is_low_review"] = (mdf["review_score"] <= 2).astype(int)
    num_f = ["delivery_delay_avg", "delivery_lead_time_avg", "net_revenue", "freight_ratio_pct", "item_qty", "installments_avg"]
    cat_f = ["customer_region", "payment_type"]

    X_vif = sm.add_constant(mdf[num_f])
    vifs = {f: r2(variance_inflation_factor(X_vif.values, i + 1)) for i, f in enumerate(num_f)}

    # Strict temporal splits: internal val (2018-03..2018-04) tunes threshold; final test >= 2018-05-01
    sub_tr = mdf[mdf["order_purchase_date"] < "2018-03-01"]
    val_df = mdf[(mdf["order_purchase_date"] >= "2018-03-01") & (mdf["order_purchase_date"] < "2018-05-01")]
    train_df = mdf[mdf["order_purchase_date"] < "2018-05-01"]
    test_df = mdf[mdf["order_purchase_date"] >= "2018-05-01"]

    def _fit_pre(df_fit: pd.DataFrame) -> ColumnTransformer:
        return ColumnTransformer([
            ("num", StandardScaler(), num_f),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_f),
        ]).fit(df_fit[num_f + cat_f])

    pre_val = _fit_pre(sub_tr)
    X_sub_tr, X_val = pre_val.transform(sub_tr[num_f + cat_f]), pre_val.transform(val_df[num_f + cat_f])
    y_val = val_df["is_low_review"].values

    lr_val = LogisticRegression(max_iter=500, random_state=42).fit(X_sub_tr, sub_tr["is_low_review"])
    hgb_val = HistGradientBoostingClassifier(max_iter=150, max_depth=5, learning_rate=0.08, random_state=42).fit(X_sub_tr, sub_tr["is_low_review"])
    lr_thresh = _find_optimal_pr_threshold(y_val, lr_val.predict_proba(X_val)[:, 1])
    hgb_thresh = _find_optimal_pr_threshold(y_val, hgb_val.predict_proba(X_val)[:, 1])

    # Refit on full pre-May training window and evaluate on strictly held-out test set (>= 2018-05-01)
    pre = _fit_pre(train_df)
    X_tr, X_te = pre.transform(train_df[num_f + cat_f]), pre.transform(test_df[num_f + cat_f])
    y_te = test_df["is_low_review"].values
    fnames = num_f + list(pre.named_transformers_["cat"].get_feature_names_out(cat_f))

    lr_cls = LogisticRegression(max_iter=500, random_state=42).fit(X_tr, train_df["is_low_review"])
    lr_prob = lr_cls.predict_proba(X_te)[:, 1]
    lr_metrics = _evaluate_binary_model(y_te, lr_prob, lr_thresh)

    hgb_cls = HistGradientBoostingClassifier(max_iter=150, max_depth=5, learning_rate=0.08, random_state=42).fit(X_tr, train_df["is_low_review"])
    hgb_prob = hgb_cls.predict_proba(X_te)[:, 1]
    hgb_metrics = _evaluate_binary_model(y_te, hgb_prob, hgb_thresh)
    y_pred_default = (hgb_prob >= 0.5).astype(int)

    perm = permutation_importance(hgb_cls, X_te, y_te, n_repeats=5, random_state=42, scoring="roc_auc")
    top_perm = sorted(
        [{"feature": f, "auc_drop": r4(v)} for f, v in zip(fnames, perm.importances_mean)],
        key=lambda d: d["auc_drop"],
        reverse=True,
    )[:6]

    reg = HistGradientBoostingRegressor(max_iter=150, max_depth=5, learning_rate=0.08, random_state=42).fit(X_tr, train_df["review_score"])
    y_reg_pred = np.clip(reg.predict(X_te), 1.0, 5.0)

    return {
        "model": "Post-Delivery Diagnostic Risk Model (HistGradientBoosting vs LogisticRegression Baseline)",
        "framing": "Post-delivery diagnostic / root-cause risk model (not checkout-time prediction; delivery_delay_avg and delivery_lead_time_avg are observed post-delivery)",
        "split_strategy": "Temporal (Train < 2018-05-01, Validation 2018-03..04 for PR-threshold tuning, Test >= 2018-05-01)",
        "sample_size": int(len(mdf)),
        "train_size": int(len(train_df)),
        "validation_size": int(len(val_df)),
        "test_size": int(len(test_df)),
        "numeric_vifs": vifs,
        "max_vif": max(vifs.values()),
        "logistic_regression_baseline": {
            "target": "review_score <= 2 (1-2 Star Risk)",
            **lr_metrics,
        },
        "low_review_classifier": {
            "target": "review_score <= 2 (1-2 Star Risk)",
            "test_positive_base_rate_pct": r2(float(np.mean(y_te)) * 100.0),
            "default_0_5_accuracy_pct": r2(accuracy_score(y_te, y_pred_default) * 100.0),
            "default_0_5_precision_pct": r2(precision_score(y_te, y_pred_default, zero_division=0) * 100.0),
            "default_0_5_recall_pct": r2(recall_score(y_te, y_pred_default, zero_division=0) * 100.0),
            "default_0_5_f1_score": r4(f1_score(y_te, y_pred_default, zero_division=0)),
            **hgb_metrics,
            "permutation_importance_top6": top_perm,
        },
        "mae": r4(mean_absolute_error(test_df["review_score"], y_reg_pred)),
        "rmse": r4(root_mean_squared_error(test_df["review_score"], y_reg_pred)),
        "r2": r4(r2_score(test_df["review_score"], y_reg_pred)),
    }


def run_eda(star_dir: Path = STAR_DIR, state_dir: Path = STATE_DIR) -> dict[str, Any]:
    """Orchestrate modular EDA, statistical tests, RFM, and diagnostic ML pipeline."""
    clean_log = json.loads((state_dir / "02_clean_log.json").read_text(encoding="utf-8"))
    tables = load_star_schema(star_dir)
    orders, items, products, payments, non_del = (
        tables["orders"], tables["items"], tables["products"], tables["payments"], tables["non_del"],
    )

    reconciliation = reconcile_grains(orders, items, products, payments)
    headline_kpis, non_delivered_summary = compute_headline_kpis(orders, items, non_del, clean_log["rows_before"])
    delivery_vs_review, del_tests = analyze_delivery_sla(orders)
    category_analysis = analyze_categories(items, products, orders)
    repeat_analysis, rfm_segmentation, rep_test = analyze_rfm_cohorts(orders)
    emi_analysis, emi_tests = run_confounding_ols(orders, payments)
    segment_breakdowns = analyze_regions_and_trends(orders)
    predictive_metrics = train_and_tune_models(orders)

    summary = {
        "dataset_rows": int(len(orders)),
        "timeframe": {
            "start": str(orders["order_purchase_date"].min().date()),
            "end": str(orders["order_purchase_date"].max().date()),
            "full_active_start": "2017-01",
            "full_active_end": "2018-08",
        },
        "accounting_reconciliation": reconciliation,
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
        "repeat_buyer_analysis": repeat_analysis,
        "rfm_segmentation": rfm_segmentation,
        "emi_analysis": emi_analysis,
        "segment_breakdowns": segment_breakdowns,
        "inferential_tests": del_tests + emi_tests + [rep_test],
        "predictive_metrics": predictive_metrics,
    }

    (state_dir / "03_eda_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = run_eda()
    print(json.dumps({
        "status": "success",
        "accounting_reconciliation": result["accounting_reconciliation"],
        "predictive_metrics": result["predictive_metrics"],
    }, indent=2))
