"""
Automated verification tests for the Olist E-Commerce Analytics pipeline.
Designed to run cleanly both locally (with full CSVs) and in GitHub Actions CI
(without excluded raw Kaggle CSVs, using verified JSON state + synthetic unit fixtures).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from clean_data import hash_series, scrub_text_pii
from eda_analysis import _evaluate_binary_model, _find_optimal_pr_threshold, reconcile_grains

STATE_DIR = ROOT / "data" / "processed" / "state"
CLEAN_LOG_PATH = STATE_DIR / "02_clean_log.json"
SUMMARY_PATH = STATE_DIR / "03_eda_summary.json"
IMAGES_DIR = ROOT / "images"
POWERBI_DIR = ROOT / "powerbi"

EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s\-]?\(?\d{2,4}\)?[\s\-]?\d{3,4}[\s\-]?\d{3,5}|01[3-9]\d{8}|\(\d{3}\)\s?\d{3}-\d{4})(?!\w)"
)
HARDCODED_PBI_RE = re.compile(
    r'File\.Contents\(\s*"(?:[A-Za-z]:\\|/(?:Users|home)/)[^"]+"\s*\)',
    re.IGNORECASE,
)


def test_clean_log_and_eda_summary_row_counts() -> None:
    clean_log = json.loads(CLEAN_LOG_PATH.read_text(encoding="utf-8"))
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))

    assert clean_log["rows_before"] == 99441
    assert clean_log["rows_after"] == 96478
    assert clean_log["rows_dropped"] == clean_log["rows_before"] - clean_log["rows_after"]
    assert summary["dataset_rows"] == clean_log["rows_after"]
    assert summary["headline_kpis"]["total_delivered_orders"] == clean_log["rows_after"]


def test_cross_grain_accounting_reconciliation() -> None:
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    rec = summary["accounting_reconciliation"]

    assert rec["orders_vs_items_diff_brl"] == 0.0
    assert rec["fact_orders_net_revenue_brl"] == rec["fact_order_items_total_gmv_brl"]
    assert abs(rec["payments_vs_gmv_diff_pct"]) < 0.05


def test_ml_baseline_and_threshold_tuning_metrics() -> None:
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    pm = summary["predictive_metrics"]
    lr = pm["logistic_regression_baseline"]
    hgb = pm["low_review_classifier"]

    assert pm["max_vif"] < 5.0
    assert "post-delivery diagnostic" in pm["framing"].lower()
    assert hgb["roc_auc"] > lr["roc_auc"]
    assert hgb["pr_auc"] > lr["pr_auc"]
    assert hgb["tuned_recall_pct"] > hgb["default_0_5_recall_pct"]
    assert hgb["tuned_f1_score"] > hgb["default_0_5_f1_score"]
    assert hgb["top_20pct_risk_capture_pct"] > 40.0


def test_zero_raw_pii_in_tracked_artifacts() -> None:
    targets = [
        ROOT / "README.md",
        ROOT / "reports" / "EXECUTIVE_REPORT.md",
        ROOT / "reports" / "EXECUTIVE_REPORT_BN.md",
        ROOT / "reports" / "DATA_QUALITY_NOTES.md",
        CLEAN_LOG_PATH,
        SUMMARY_PATH,
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        for pat in (EMAIL_RE, SSN_RE, PHONE_RE):
            matches = [m.group(0) for m in pat.finditer(text) if "MASKED_" not in m.group(0)]
            assert matches == [], f"Potential PII leak in {path.name}: {matches}"


def test_portable_powerbi_paths_and_parameter() -> None:
    expr_path = POWERBI_DIR / "Olist_Executive_Dashboard.SemanticModel" / "definition" / "expressions.tmdl"
    fact_path = POWERBI_DIR / "Olist_Executive_Dashboard.SemanticModel" / "definition" / "tables" / "FactOrders.tmdl"
    assert expr_path.exists(), "expressions.tmdl with DataFolderPath parameter is missing"
    assert "expression DataFolderPath" in expr_path.read_text(encoding="utf-8")
    assert "File.Contents(DataFolderPath" in fact_path.read_text(encoding="utf-8")

    for ext in ("*.tmdl", "*.pq", "*.m"):
        for fp in POWERBI_DIR.rglob(ext):
            text = fp.read_text(encoding="utf-8", errors="ignore")
            assert not HARDCODED_PBI_RE.search(text), f"Hardcoded local File.Contents path in {fp.name}"
            assert "F:\\" not in text and "F:/" not in text, f"Personal drive letter leaked in {fp.name}"


def test_all_charts_reproducible_and_referenced_in_readme() -> None:
    script_text = (ROOT / "src" / "generate_charts.py").read_text(encoding="utf-8")
    readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
    charts = sorted(p.name for p in IMAGES_DIR.glob("*.png"))

    assert len(charts) == 7
    for fname in charts:
        assert fname in script_text, f"Orphan chart missing from src/generate_charts.py: {fname}"
        assert fname in readme_text, f"Chart missing from README.md gallery: {fname}"


def test_reconcile_grains_synthetic_fixture() -> None:
    orders = pd.DataFrame({"order_id": ["o1", "o2"], "net_revenue": [150.0, 200.0]})
    items = pd.DataFrame({
        "order_id": ["o1", "o1", "o2"],
        "product_id": ["p1", "p2", "p3"],
        "total_item_value": [100.0, 50.0, 200.0],
    })
    products = pd.DataFrame({
        "product_id": ["p1", "p2", "p3"],
        "product_category_en": ["health_beauty", "watches_gifts", "health_beauty"],
    })
    payments = pd.DataFrame({"order_id": ["o1", "o2"], "payment_value": [150.0, 200.0]})

    rec = reconcile_grains(orders, items, products, payments)
    assert rec["orders_vs_items_diff_brl"] == 0.0
    assert rec["payments_vs_gmv_diff_brl"] == 0.0
    assert rec["multi_category_orders_count"] == 1


def test_pr_threshold_tuning_and_top20_capture_synthetic() -> None:
    y_true = np.array([1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    y_prob = np.array([0.42, 0.38, 0.35, 0.29, 0.25, 0.18, 0.15, 0.12, 0.10, 0.09,
                       0.08, 0.07, 0.06, 0.05, 0.05, 0.04, 0.04, 0.03, 0.02, 0.01])
    thresh = _find_optimal_pr_threshold(y_true, y_prob)
    metrics = _evaluate_binary_model(y_true, y_prob, thresh)

    assert thresh < 0.5
    assert metrics["tuned_recall_pct"] == 100.0
    assert metrics["top_20pct_risk_capture_pct"] == 100.0
    assert metrics["top_20pct_capture_lift"] == 5.0


def test_pii_hashing_and_text_redaction_synthetic() -> None:
    ids = pd.Series(["cust_abc", "cust_abc", "cust_xyz", None])
    masked = hash_series(ids, salt="unit-test-salt")
    assert masked.iloc[0].startswith("MASKED_")
    assert masked.iloc[0] == masked.iloc[1]
    assert masked.iloc[0] != masked.iloc[2]
    assert pd.isna(masked.iloc[3])

    comments = pd.Series(["Email me at test@example.com", "Call +55 11 98765-4321", "Clean comment"])
    cleaned, n_redacted = scrub_text_pii(comments)
    assert n_redacted == 2
    assert "[REDACTED_EMAIL]" in cleaned.iloc[0]
    assert "[REDACTED_PHONE]" in cleaned.iloc[1]


@pytest.mark.skipif(
    not (ROOT / "data" / "processed" / "cleaned_data.csv").exists(),
    reason="Local cleaned_data.csv is gitignored in CI; runs automatically on local workstations.",
)
def test_local_cleaned_csv_row_count_and_masked_ids() -> None:
    df = pd.read_csv(
        ROOT / "data" / "processed" / "cleaned_data.csv",
        usecols=["customer_id", "customer_unique_id", "customer_zip_code_prefix"],
    )
    assert len(df) == 96478
    for col in ("customer_id", "customer_unique_id", "customer_zip_code_prefix"):
        assert df[col].dropna().astype(str).str.startswith("MASKED_").all()
