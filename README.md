# Olist Brazilian E-Commerce — Revenue, Delivery SLA & Customer Retention Analysis

[![CI — Pipeline Verification & Tests](https://github.com/kmtalha/olist-ecommerce-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/kmtalha/olist-ecommerce-analytics/actions/workflows/ci.yml)

An end-to-end data analytics project analyzing **99,441 orders** across 9 relational tables from the Brazilian E-Commerce Public Dataset by Olist (`2016–2018`). Using **DuckDB, SQL, Python, Excel, and Power BI (`.pbip`)**, this project investigates what drives marketplace revenue, why customer satisfaction drops, and how to improve repeat retention.

---

## Business Problem

E-commerce marketplaces often grow top-line GMV while quietly losing long-term value to logistics delays and low customer retention. Using Olist's order, item, payment, review, customer, product, and seller tables, this analysis answers four core business questions:

1. **Delivery SLA Impact:** How severely do late deliveries hurt customer review scores and 1-star complaint rates?
2. **Category Portfolio:** Which categories drive GMV, and which high-volume categories suffer from hidden satisfaction bottlenecks?
3. **Customer Retention & RFM:** Why is repeat purchasing so low (`customer_unique_id`), does a late first order reduce retention, and which customer segments offer the highest win-back ROI?
4. **Installments (EMI) Impact:** How much do credit card installments lift Average Order Value (AOV), and do installments independently affect reviews once delivery delays are controlled?

---

## Key Business Findings

| Metric | Result | Business Takeaway |
| :--- | ---: | :--- |
| **Delivered GMV** | **R$ 15,419,773.75** | `96,478` delivered orders (`93,358` unique buyers); `85.74%` product sales + `14.26%` freight |
| **Excluded Non-Delivered Value** | **R$ 586,410.35** | `2,963` non-delivered orders (`2.98%`) tracked separately (`canceled` + `unavailable` = `R$ 269,735.11`) |
| **Order Value (Mean / Median)** | **R$ 159.83 / R$ 105.28** | Right-skewed distribution (`skew = 9.01`), validated with both parametric and non-parametric tests |
| **Late Delivery Review Drop** | **4.29★ → 2.56★ (-1.73★)** | `95% CI [1.693, 1.768]`, Cohen's `d = 1.21`; delayed orders carry **`7.02x` higher 1-star risk** (`46.24%` vs `6.59%`) |
| **Repeat Buyer Rate** | **3.00%** (`3.98%` in 180d cohort) | True multi-day repeat rate is `2.16%`; repeat buyers generate **`1.92x` LTV** (`R$ 308.53` vs `R$ 160.73`) |
| **Top RFM Win-Back Segment** | **At-Risk High-Value (`22.16%`)** | `20,690` buyers represent **`40.04%` of GMV** (`R$ 6.17M`) with the lowest average rating (`4.04★`) |
| **Credit Card EMI (`2+` Inst.)** | **80.58% of Card Revenue** | **`1.96x` Mean AOV lift** (`R$ 197.08` vs `R$ 100.62`), **`1.88x` Median lift** (`p < 0.0001`) |
| **Post-Delivery Risk Model** | **PR-AUC `0.3104` / Top-20% `48.0%`** | Out-of-time temporal split (`Test >= 2018-05-01`, `3.10x` PR lift); PR-tuned Recall **`32.44%`** (`F1 0.3531`) vs. `16.40%` default |

### Deeper Diagnostic Insights
- **4-Day Delay Cliff:** Reviews remain strong when orders arrive early or on time (`4.15★–4.32★`), dip slightly at 1–3 days late (`3.76★`), and collapse past 4 days late (`2.32★`, `53.02%` 1-star; `1.71★` and `69.55%` 1-star at 15+ days late).
- **Post-Delivery Diagnostic Risk Model (Not a Checkout-Time Predictor):** Because `delivery_delay_avg` and `delivery_lead_time_avg` are observed only post-delivery, the classification model is framed as a **post-delivery diagnostic and proactive customer-support triage model**. On a strict out-of-time temporal split (`Train < 2018-05-01`, `Validation 2018-03..04` for threshold tuning, `Test >= 2018-05-01` with `10.0%` low-review base rate), `HistGradientBoostingClassifier` outperforms the `LogisticRegression` baseline (`ROC-AUC 0.6898` vs `0.6693`; `PR-AUC 0.3104` vs `0.2444`). Tuning the probability threshold on the validation PR curve (`0.2298` vs default `0.50`) nearly doubles Recall from **`16.40%` to `32.44%`** (`F1 0.2596 → 0.3531`, Precision `38.74%`), and flagging the **top 20% highest-risk orders** captures **`48.00%`** of all 1–2 star reviews (`2.40x` lift).
- **Multi-Item Fulfillment Bottleneck:** Permutation importance and HC3 robust OLS (`-0.34★` per extra item) revealed that multi-item orders (`item_qty`, `0.0729` AUC drop) are the #1 non-linear driver of low reviews. Even on **on-time deliveries**, `office_furniture` (`2.01` avg items/order) averages only `3.62★`, compared to `4.60★` for on-time `books_general_interest`.
- **EMI Confounding Check:** Raw comparisons showed slightly lower ratings on EMI orders (`4.12★` vs `4.22★`), but controlling for late delivery, lead time, order value, and item count in an HC3 OLS model shrank the EMI coefficient by over two-thirds (`-0.0969` → `-0.0317`), showing fulfillment complexity on large orders—not installment payments—drives lower ratings.
- **Right-Censoring Cohort Check:** Restricting retention analysis to buyers with at least 180 days of observation (`n = 55,523`) confirms that a delayed first delivery reduces repeat conversion (`4.04%` on-time vs `3.19%` late, `p = 0.0068`).
- **Seller SLA Concentration:** Across `2,970` active delivered sellers (`425` with `>= 50` orders), the worst high-volume sellers experience **`25.0%–30.14%` late delivery rates** (nearly 4x the `8.11%` marketplace average), dragging their ratings down to `3.03★–3.14★` (`sql/05_seller_sla_and_cohort_heatmap.sql`).

---

## Interactive Power BI Dashboard & Visuals

### Power BI Desktop Project (`.pbip` — Portable Parameterized Refresh)
Open [`powerbi/Olist_Executive_Dashboard.pbip`](powerbi/Olist_Executive_Dashboard.pbip) in Power BI Desktop and set the `DataFolderPath` parameter (**Home → Transform data → Edit parameters**, see [`powerbi/HOW_TO_OPEN_IN_POWER_BI.md`](powerbi/HOW_TO_OPEN_IN_POWER_BI.md)). The report includes 3 pages (**Executive Overview**, **Category & SLA Risk**, **EMI & Retention**), a `DimDate` + `FactOrders` semantic model, and custom DAX measures (`DIVIDE`, `VAR ... RETURN`) with **zero hardcoded local paths**.

![Power BI Executive Overview Dashboard Preview](powerbi/dashboard_preview.png)

### Analytical Chart Gallery (7 High-DPI Charts — Reproduced via `src/generate_charts.py`)
| Delivery Delay Cliff (`7.02x` 1-Star Risk) | Credit Card EMI Impact (`1.96x` AOV Lift) |
| :---: | :---: |
| ![Delivery Delay vs Review Score](images/02_delivery_delay_vs_review_score.png) | ![EMI Installments Impact](images/05_emi_installments_impact.png) |

| Monthly GMV & March 2018 Logistics Shock | Top GMV vs. Bottom Review Categories |
| :---: | :---: |
| ![Monthly Revenue and Late Rate](images/01_monthly_revenue_and_late_rate.png) | ![Top and Worst Categories](images/03_top_and_worst_categories.png) |

| RFM Customer Value & Win-Back Segments (`40.04%` At-Risk GMV) | Regional Logistics Friction (Lead Time vs. Rating) |
| :---: | :---: |
| ![RFM Customer Segmentation](images/07_rfm_customer_segments.png) | ![Regional Logistics Friction](images/06_regional_logistics_and_review.png) |

| Customer Repeat Retention & LTV Multiplier (`1.92x` LTV) |
| :---: |
| ![Repeat Buyer LTV and Category Retention](images/04_repeat_buyer_and_retention.png) |

---

## Data Modeling & SQL Architecture

```mermaid
flowchart LR
    RAW["data/raw/ (9 Olist CSVs)"] --> ETL["DuckDB ETL + PII Hashing\n(src/clean_data.py)"]
    ETL --> STAR["10-Table Star Schema\n(5 Dims + 5 Facts, R$ 0.00 Diff)"]
    STAR --> SQL["sql/ (5 SQL Modules:\nStar Schema, Window, Pareto, RFM, Seller SLA)"]
    STAR --> EDA["src/eda_analysis.py\n(SciPy, HC3 OLS, RFM & Diagnostic ML)"]
    EDA --> NB["notebooks/01_eda_and_modeling.ipynb\n(Executed with Inline Plots)"]
    EDA --> BI["powerbi/ (.pbip) + excel/ (.xlsx)\n+ images/ (7 Charts) + reports/"]
```

- **Fan-Out Prevention:** `547` orders contain multiple review rows and `780` orders span multiple categories. Reviews are deduplicated to the latest record via `ROW_NUMBER()`, category revenue is aggregated at item grain (`fact_order_items`), and cross-grain GMV reconciles to **R$ 0.00**.
- **Privacy Handling:** Customer IDs, seller IDs, and zip prefixes are hashed with a deterministic salted SHA-256 hash to preserve Star Schema joins without exposing raw identifiers; 11 phone-like patterns in review comments were redacted.

---

## Repository Structure

```text
olist-ecommerce-analytics/
├── README.md                                 # Project overview & key insights
├── LICENSE                                   # MIT License
├── requirements.txt                          # Python dependencies
├── .gitignore                                # Excludes raw/large CSVs and local caches
├── .github/workflows/ci.yml                  # Automated pytest CI on push & PR
├── data/
│   ├── README.md                             # Kaggle download instructions
│   └── processed/state/                      # Summary JSON metrics (raw/star CSVs gitignored)
├── sql/                                      # 5 commented SQL modules (Star Schema, Window, Pareto, RFM, Seller SLA & Cohort Matrix)
├── src/                                      # Modular Python pipeline (clean, eda, charts, excel)
├── tests/
│   └── test_pipeline.py                      # Automated pytest verification suite
├── notebooks/
│   └── 01_eda_and_modeling.ipynb             # Executed Jupyter Notebook with inline charts
├── powerbi/
│   ├── Olist_Executive_Dashboard.pbip        # 3-page Power BI Desktop Project (DataFolderPath parameterized)
│   ├── HOW_TO_OPEN_IN_POWER_BI.md            # Parameter setup & refresh guide
│   ├── dashboard_preview.png                 # Dashboard preview image
│   └── docs/                                 # Star Schema ERD, DAX measures, Power Query M, Mobile guide
├── excel/
│   └── Olist_Executive_Workbook.xlsx         # 8-tab formatted Excel workbook with live formulas
├── reports/
│   ├── EXECUTIVE_REPORT.md                   # English Executive Report (zero-code, verified)
│   ├── EXECUTIVE_REPORT_BN.md                # Bangla Executive Report
│   └── DATA_QUALITY_NOTES.md                 # Data cleaning rules & cross-grain reconciliation
└── images/                                   # 7 high-DPI (300 DPI) dark-mode PNG charts
```

---

## How to Run Locally

1. **Install Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
2. **Download the raw dataset:** Place the 9 Olist CSVs from Kaggle (see [`data/README.md`](data/README.md)) inside `data/raw/`.
3. **Run the end-to-end pipeline & tests:**
   ```powershell
   python src/clean_data.py
   python src/eda_analysis.py
   python src/generate_charts.py
   python src/build_excel_workbook.py
   pytest -v
   ```
4. **Explore deliverables:**
   - **Notebook:** [`notebooks/01_eda_and_modeling.ipynb`](notebooks/01_eda_and_modeling.ipynb)
   - **SQL Suite:** [`sql/`](sql/) (`01_star_schema_views.sql` – `05_seller_sla_and_cohort_heatmap.sql`)
   - **Power BI:** Open [`powerbi/Olist_Executive_Dashboard.pbip`](powerbi/Olist_Executive_Dashboard.pbip), update `DataFolderPath` via **Home → Transform data → Edit parameters**, and click **Refresh**
   - **Excel:** [`excel/Olist_Executive_Workbook.xlsx`](excel/Olist_Executive_Workbook.xlsx)
   - **Reports:** [`reports/EXECUTIVE_REPORT.md`](reports/EXECUTIVE_REPORT.md) (English), [`reports/EXECUTIVE_REPORT_BN.md`](reports/EXECUTIVE_REPORT_BN.md) (Bangla), and [`reports/DATA_QUALITY_NOTES.md`](reports/DATA_QUALITY_NOTES.md)

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
