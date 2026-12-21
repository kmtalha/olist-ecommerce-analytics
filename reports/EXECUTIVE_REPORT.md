# Olist Brazilian E-Commerce — Executive Analytics Report

**Report Date:** 2026-12-21 | **Dataset Window:** 2016-09-15 to 2018-08-29 (20 complete active months from January 2017 to August 2018) | **Currency:** Brazilian Real (BRL / R\$) | **Scope:** Delivered Orders (Bangla edition available in [EXECUTIVE_REPORT_BN.md](EXECUTIVE_REPORT_BN.md))

---

## 1. Executive Summary & Headline KPIs

Across **96,478** delivered orders (**110,197** items and **93,358** unique buyers) reconciled across order and item grains with **R\$ 0.00** variance, Olist demonstrates strong top-line scaling powered by credit card installment financing (**80.58%** of credit card revenue). However, long-term marketplace profitability is constrained by **late-delivery satisfaction cliffs**, **multi-item fulfillment friction**, and **low customer retention** (**3.00%** overall repeat rate).

| Headline KPI | Verified Metric | Business Context |
| :--- | ---: | :--- |
| **Total Delivered GMV (Net Revenue)** | **R\$ 15,419,773.75** | Product revenue R\$ 13,221,498.11 (85.74%) + Freight R\$ 2,198,275.64 (14.26%) |
| **Delivered Orders / Items Sold** | **96,478** / **110,197** | Average 1.14 items per order; cross-grain reconciliation gap R\$ 0.00 |
| **Order Value (Mean / Median AOV)** | **R\$ 159.83** / **R\$ 105.28** | Right-skewed (skewness 9.01); item-only AOV is R\$ 137.04 |
| **Active Unique Buyers** | **93,358** | Tracked at unique customer level |
| **Average Customer Review Score** | **4.16** (out of 5) | 59.22% five-star, 9.76% one-star, and 12.81% low (1 or 2 star) reviews |
| **Late Delivery Rate** | **8.11%** (7,820 orders) | 91.89% on-time or early; mean lead time 12.56 days (median 10.22 days) |
| **Repeat Buyer Rate (2+ Orders)** | **3.00%** (3.98% in 180 day cohort) | True multi-day repeat rate 2.16% (2,015 buyers); repeat revenue share 5.60% |
| **Credit Card EMI Revenue Share** | **80.58%** (R\$ 9,749,120.92) | 67.93% of credit card orders use installments; 1.96x mean AOV lift vs. full payment |

### Monthly Revenue Trajectory & Logistics Shocks
The **20** complete operating months from January 2017 through August 2018 represent **99.72%** (**96,211**) of delivered orders, while **3** partial edge months in late 2016 contain only **267** orders. Volume grew from **750** orders in January 2017 to a Black Friday peak of **7,289** orders (**R\$ 1,153,364.20** GMV) in November 2017 and stabilized at **6,351** orders in August 2018. Operational bottlenecks triggered severe late-delivery spikes in November 2017 (**14.31%** late), February 2018 (**15.99%** late), and March 2018 (**21.36%** late, dragging monthly average reviews down to **3.81**).

![Monthly Delivered GMV vs Late Delivery Rate](../images/01_monthly_revenue_and_late_rate.png)

---

## 2. Key Findings & Root-Cause Analysis

### A. Delivery Delay Cliff & Post-Delivery Diagnostic Risk Modeling
Across **95,824** delivered orders with both delivery timestamps and reviews, late delivery causes a dramatic satisfaction collapse verified by both parametric and non-parametric tests:

- **On-Time or Early Orders (88,169 orders / 92.01%):** Average review **4.29**, five-star rate **62.43%**, and one-star rate **6.59%**.
- **Delayed Orders (7,655 orders / 7.99%):** Average review plunges by **1.73** points (95% CI: **1.693** to **1.768**) to **2.56**, five-star rate drops to **22.21%**, and one-star complaints surge to **46.24%** — a **7.02x** relative risk multiplier (Welch's t = **89.4619**, Cohen's d = **1.21**, Mann-Whitney U and Chi-Square = **12,572.02**, all `p < 0.0001`).
- **Severity Cliff Across Delay Buckets:**
  - Very early (over 10 days early, **56,927** orders): **4.32** average review, **6.47%** one-star.
  - Slightly late (1 to 3 days late, **2,634** orders): **3.76** average review, **13.86%** one-star.
  - Moderately late (4 to 7 days late, **1,773** orders): **2.32** average review, **53.02%** one-star.
  - Severely late (8 to 14 days late, **1,744** orders): **1.74** average review, **68.18%** one-star.
  - Extreme delay (15 or more days late, **1,504** orders): **1.71** average review, **69.55%** one-star.
- **Post-Delivery Diagnostic / Root-Cause Risk Model (Not a Checkout-Time Predictor):** Because delivery delay and total delivery lead time are observed only after fulfillment, this model serves as a **post-delivery diagnostic and proactive customer-support triage tool** rather than a checkout-time predictor. Evaluated on a strict out-of-time temporal split (**70,582** pre-May training orders, **13,700** validation orders for Precision-Recall threshold tuning, and **25,242** strictly held-out test orders from 2018-05-01 onward with a **10.0%** low-review base rate; maximum VIF **1.67**):
  - **Logistic Regression Baseline:** ROC-AUC **0.6693**, PR-AUC **0.2444** (**2.44x** baseline lift), tuned F1 **0.2577** (Recall **18.65%**, Precision **41.64%**), Top **20%** risk decile capture **43.68%** (**2.18x** lift).
  - **Gradient Boosting Classifier (`HistGradientBoosting`):** Outperforms the linear baseline with ROC-AUC **0.6898** and PR-AUC **0.3104** (**3.10x** lift over the **10.0%** base rate). Tuning the probability threshold on the validation PR curve to **0.2298** (versus default **0.5**) nearly doubles Recall from **16.40%** to **32.44%** and raises F1 from **0.2596** to **0.3531** (Precision **38.74%**, Accuracy **88.11%**). Operationally, flagging the **top 20%** highest-risk deliveries captures **48.00%** of all low reviews (**2.40x** lift over random outreach). The companion regression model achieves MAE **0.8552**, RMSE **1.1118**, and R-squared **0.116**.
  - **Hidden Non-Linear Root Cause (`item_qty`):** Out-of-time permutation importance surfaces **multi-item order count** (ROC-AUC drop **0.0729**) as the single strongest non-linear risk driver, ahead of delivery delay (**0.0321**) and delivery lead time (**0.0304**). In HC3 robust multivariate OLS, each additional item lowers ratings by **-0.3429** stars alongside **-1.2994** stars for late delivery.

![Delivery Delay vs Customer Review Score](../images/02_delivery_delay_vs_review_score.png)

### B. Category Portfolio & On-Time Quality Confounding
Across **74** product categories (aggregated at exact item grain to avoid distortion from the **780** multi-category orders, **0.81%**), the top 10 categories generate **62.38%** of total GMV, yet major revenue drivers exhibit acute satisfaction deficits:

- **Top 5 Categories by Delivered GMV:**
  1. **Health & Beauty:** **R\$ 1,412,089.53** (**9.16%** share, **8,647** orders, **4.19** rating, **4.34** on-time rating, **9.05%** late).
  2. **Watches & Gifts:** **R\$ 1,264,333.12** (**8.20%** share, **5,495** orders, **4.07** rating).
  3. **Bed, Bath & Table:** **R\$ 1,225,209.26** (**7.95%** share, **9,272** orders, **3.92** rating, **4.05** on-time rating, **1.46** average items per order).
  4. **Sports & Leisure:** **R\$ 1,118,256.91** (**7.25%** share, **7,530** orders, **4.17** rating).
  5. **Computers & Accessories:** **R\$ 1,032,723.77** (**6.70%** share, **6,530** orders, **3.99** rating).
- **Lowest-Rated Meaningful Categories (52 categories with at least 100 orders):**
  - **Office Furniture** ranks worst at **3.52** (**1,254** orders, **20.84** day average lead time, **20.00%** freight ratio, **R\$ 335,211.36** GMV). Crucially, even **on-time** office furniture orders average just **3.62** (averaging **2.01** items per order), compared to **4.60** for on-time **Books General Interest** (**4.51** overall). Together with **Furniture Decor** (**3.95**, **4.08** on-time, **1.77** items per order), **Audio** (**3.84**, highest late rate **12.71%**), **Home Comfort** (**3.85**, **10.26%** late), **Fixed Telephony** (**3.76**), and **Fashion Male Clothing** (**3.76**), this confirms product/packaging quality and partial-shipment defects alongside logistics delays.
- **Highest-Rated Categories (at least 100 orders):** **Books General Interest (4.51)**, **Books Technical (4.39)**, **Food & Drink (4.36)**, and **Luggage Accessories (4.35**, **5.39%** late).

![Top and Worst Product Categories](../images/03_top_and_worst_categories.png)

### C. Customer Repeat Retention, Right-Censoring Cohorts & RFM Segmentation
Of **93,358** unique delivered buyers, **90,557** (**97.00%**) purchased only once and **2,801** (**3.00%**) placed two or more delivered orders (**2,573** placed two orders, **181** placed three, **47** placed four or more; maximum **15** orders).

- **Same-Day Split Orders vs. True Retention:** Among repeat buyers, **30.45%** (**853** buyers) placed their second order within one day; true multi-day repeat retention is only **2.16%** (**2,015** buyers), with a median repurchase gap of **28.98** days (mean **81.21** days).
- **Matured Cohort Right-Censoring Verification:** Controlling for right-censoring confirms both higher baseline retention for matured cohorts and a statistically significant retention penalty from a late first delivery:
  - Minimum **90** day observation window (**75,385** buyers acquired through 2018-05-31): **3.46%** overall repeat rate; **3.52%** after an on-time first order vs. **2.80%** after a late first order (`p = 0.0023`; multi-day **2.57%** vs. **1.80%**, `p = 0.0002`).
  - Minimum **180** day observation window (**55,523** buyers acquired through 2018-02-28): **3.98%** overall repeat rate; **4.04%** on-time vs. **3.19%** late (`p = 0.0068`; multi-day **2.92%** vs. **2.11%**, `p = 0.0028`). Across all buyers, conversion is **3.04%** vs. **2.52%** (Chi-Square = **6.2654**, `p = 0.0123`).
- **LTV Leverage & Top Repeat Categories:** Repeat buyers deliver **1.92x** LTV (**R\$ 308.53** vs. **R\$ 160.73**), contributing **5.60%** of total GMV (**R\$ 864,187.46**). Among categories with at least **500** first-order buyers, **Home Appliances (8.74%)**, **Fashion Bags & Accessories (5.67%)**, **Furniture Decor (4.61%)**, and **Bed, Bath & Table (4.42%)** lead repeat conversion.
- **RFM Customer Segmentation (Snapshot 2018-08-30):**
  - **At-Risk High-Value (20,690 buyers / 22.16%):** Hold **40.04%** of total GMV (**R\$ 6,173,445.30**, average LTV **R\$ 298.38**, average recency **336.26** days) while recording the lowest satisfaction (**4.04**) of any segment — the single highest-ROI win-back audience.
  - **Recent High-Value (14,414 / 15.44%):** **28.24%** of GMV (**R\$ 4,354,374.15**, average LTV **R\$ 302.09**, average recency **91.90** days).
  - **Hibernating / One-Time (33,727 / 36.13%):** **15.85%** of GMV (**R\$ 2,443,920.70**, average LTV **R\$ 72.46**).
  - **Recent Standard (21,726 / 23.27%):** **10.27%** of GMV (**R\$ 1,583,846.14**, average review **4.25**).
  - **Loyal Repeaters (1,816 / 1.95%):** **3.22%** of GMV (**R\$ 497,216.31**, average frequency **2.08**).
  - **Champions (985 / 1.06%):** **2.38%** of GMV (**R\$ 366,971.15**), highest LTV (**R\$ 372.56**), highest frequency (**2.18**), and highest satisfaction (**4.28**).

![Repeat Buyer LTV and Category Retention](../images/04_repeat_buyer_and_retention.png)

![RFM Customer Segmentation](../images/07_rfm_customer_segments.png)

### D. Credit Card Installments (EMI) Impact & Confounding Control
Delivered payment transactions (**R\$ 15,422,461.77**) are led by **Credit Card** (**78.46%** value share, **R\$ 12,101,094.88**, **74.03%** of transactions, average **3.50** installments), followed by **Boleto** (**17.96%**, **R\$ 2,769,932.58**), **Voucher** (**2.22%**, **R\$ 343,013.19**), and **Debit Card** (**1.35%**, **R\$ 208,421.12**).

- **Verified AOV Lift Under Heavy Skewness:** Within **72,825** credit card orders (**R\$ 12,099,335.87**, skewness **8.95**), installments (**49,467** orders, **67.93%**) drive **80.58%** of credit card revenue (**R\$ 9,749,120.92**). Mean AOV rises from **R\$ 100.62** (median **R\$ 71.53**) on single payments to **R\$ 197.08** (median **R\$ 134.28**) on installments — a **1.96x** mean lift (**R\$ 96.47**, 95% CI **R\$ 93.59** to **R\$ 99.34**, **95.87%** increase) and **1.88x** median lift (Welch's t = **65.7344**, ANOVA F = **2,645.48**, Kruskal-Wallis H = **15,736.82**, Spearman **0.46**, all `p < 0.0001`). The 7 to 10 installment tier alone accounts for **15.68%** of card orders yet **31.47%** of card revenue (**R\$ 3,807,328.28**, AOV **R\$ 333.33**; 10 or more installments reach **R\$ 410.62** AOV).
- **Confounding Control (HC3 Robust OLS):** Raw comparisons show slightly lower ratings on EMI orders (**4.12** vs. **4.22**, raw gap **-0.0969**). Controlling for late delivery, lead time, order value, and item quantity via HC3 robust OLS (R-squared **0.1807**) shrinks the independent EMI coefficient by over two-thirds to **-0.0317** (`p = 0.0011`), demonstrating that higher late-delivery rates (**8.69%** to **9.73%** in upper tiers) and multi-item complexity — not installment financing — drive dissatisfaction.

![Credit Card EMI Impact on AOV and Revenue](../images/05_emi_installments_impact.png)

### E. Regional Logistics Disparity & Non-Delivered Operational Losses
- **Geographic Divide:** **Southeast** accounts for **64.60%** of GMV (**R\$ 9,961,654.32**, **10.75** day lead time, **7.45%** late, **4.18** rating; **SP** alone generates **37.42%** GMV at **8.76** days, **5.89%** late, and **4.25** rating). Conversely, **RJ** (**13.33%** GMV) suffers **13.47%** late delivery (**3.97** rating), **Northeast** (**11.82%** GMV, **R\$ 201.52** AOV) waits **20.01** days with **14.33%** late delivery (**3.97** rating), and **North** endures **22.59** days lead time and **28.34%** freight share (**4.03** rating).
- **Non-Delivered Operational Loss Tracker:** Excluding **2,963** non-delivered orders (**2.98%** of **99,441** raw orders) isolates **R\$ 586,410.35** in non-delivered payment value: **1,234** directly lost orders (**1.24%**, **R\$ 269,735.11** across **625** canceled orders = **R\$ 143,255.60** and **609** unavailable orders = **R\$ 126,479.51**) plus **1,729** in-flight orders (**R\$ 316,675.24** across shipped **1,107**, invoiced **314**, processing **301**, created **5**, approved **2**).

![Regional Logistics Friction and Customer Satisfaction](../images/06_regional_logistics_and_review.png)

---

## 3. Data Limitations & Quality Notes

- **Cross-Grain Reconciliation:** Order-level and item-level GMV match exactly (**R\$ 15,419,773.75**, difference **R\$ 0.00**); raw payment transactions differ by **0.0174%** (**R\$ 2,688.02**) due to source voucher and rounding adjustments.
- **Absence of COGS:** Because product cost is absent from Olist data, Net Revenue represents Delivered GMV with item revenue and freight (**14.26%**) tracked separately.
- **Cleaning & Privacy Controls:** **547** multi-review orders were deduplicated to the latest review; **8** delivered orders missing delivery timestamps and **646** missing reviews were kept for revenue totals; **610** uncategorized products and **1** order missing payment records were imputed cleanly. All customer/seller IDs and zip prefixes are salted SHA-256 hashed, and **11** phone-like patterns in review comments were redacted. Full rules are documented in [DATA_QUALITY_NOTES.md](DATA_QUALITY_NOTES.md).

---

## 4. Concrete, Data-Backed Business Recommendations

1. **Re-Engineer Rio & Northeast Carrier Corridors and Recalibrate ETAs (Owner: Operations & Logistics Lead)**
   - **Action:** Replace underperforming regional carriers on **RJ** (**13.47%** late) and **Northeast** (**14.33%** late, **20.01** day lead time) lanes, enforce carrier capacity locks ahead of Black Friday peaks, and calibrate delivery estimates to prevent delays crossing the 4 day cliff (**53.02%** one-star rate).
   - **Expected Impact:** Directly reduces the **7.02x** one-star complaint multiplier, lifts overall ratings toward the **4.29** on-time benchmark, and recovers lost repeat conversion observed in matured **180** day cohorts (**3.19%** vs. **4.04%**).

2. **Launch Multi-Item Order Consolidation & Furniture/Home Seller Audits (Owner: Marketplace Quality & Fulfillment Lead)**
   - **Action:** Introduce consolidated packaging and unified tracking for multi-item orders (the #1 non-linear risk driver at **0.0729** AUC drop and **-0.3429** stars per extra item), audit poor sellers in **Office Furniture** (**3.52** overall, **3.62** even on-time), **Bed, Bath & Table** (**3.92**), and **Furniture Decor** (**3.95**), and enforce real-time stock sync to curb **R\$ 269,735.11** in canceled/unavailable losses.
   - **Expected Impact:** Eliminates non-logistics quality complaints across high-GMV home categories and protects fulfillment reliability.

3. **Deploy Post-Delivery Support Triage Using the Tuned Risk Classifier (Owner: Customer Experience & Trust Team)**
   - **Action:** Deploy the post-delivery diagnostic classifier at its PR-tuned threshold (**0.2298**) to trigger proactive support outreach and apology vouchers immediately upon delivery for the **top 20%** highest-risk orders (which capture **48.00%** of all low reviews, **2.40x** lift over random outreach).
   - **Expected Impact:** Intercepts preventable one-star reviews before customers submit ratings, prioritizing multi-item and delayed orders.

4. **Execute an RFM Win-Back & First-Order Retention Program (Owner: CRM & Growth Marketing Lead)**
   - **Action:** Target the **20,690** **At-Risk High-Value** buyers holding **40.04%** of GMV (**R\$ 6,173,445.30**) with tailored quality-guaranteed win-back offers, and automate second-order incentives around the **28.98** day median repurchase window — starting with high-repeat categories (**Home Appliances 8.74%**, **Fashion Bags & Accessories 5.67%**, **Furniture Decor 4.61%**, **Bed, Bath & Table 4.42%**).
   - **Expected Impact:** Expands high-margin LTV (**1.92x** multiplier: **R\$ 308.53** vs. **R\$ 160.73**) without inflating paid acquisition spend.

5. **Protect & Expand High-Ticket Credit Card EMI Merchandising (Owner: Payments & Commercial Lead)**
   - **Action:** Promote flexible installment options across high-ticket SKUs where credit card EMI drives **80.58%** of card revenue and a **1.96x** AOV lift (**R\$ 197.08** vs. **R\$ 100.62**; 7 to 10 installments alone generate **31.47%** of card revenue), paired with priority carrier routing to eliminate the elevated late rates (**8.69%** to **9.73%**) affecting upper installment tiers.
   - **Expected Impact:** Sustains Olist's primary AOV growth engine while protecting customer satisfaction on high-value orders.
