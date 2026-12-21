# Power BI Mobile Layout Guide — Olist Executive Dashboard

Follow these layout standards inside **Power BI Desktop → View → Mobile layout** so executives reviewing on iOS/Android see crisp, zero-scroll-clutter KPIs:

## 1. Page 1: Executive Overview (Mobile Vertical Stack)
1. **Top KPI Strip (2 × 2 Grid — Max 4 KPI Cards):**
   - Card 1 (Top-Left): **Total Delivered GMV** (`R$ 15.42M`)
   - Card 2 (Top-Right): **Total Delivered Orders** (`96,478`)
   - Card 3 (Mid-Left): **Avg Review Score** (`4.16★`)
   - Card 4 (Mid-Right): **Late Delivery Rate %** (`8.11%`)
2. **Global Slicer (Full Width, Compact Dropdown):**
   - `Customer Region` (`Southeast`, `South`, `Northeast`, `Central-West`, `North`)
3. **Visual 1 (Full-Width Single-Column Trend):**
   - **Monthly Delivered GMV Area Chart** (`DimDate[YearMonth]` sorted by `YearMonthSort`)
4. **Visual 2 (Full-Width Single-Column Bar Chart):**
   - **Top Categories by GMV** (`product_category_group`, sorted descending, max 8 visible bars)

## 2. Page 2: Logistics, Retention & EMI (Mobile Vertical Stack)
1. **Top KPI Strip (3 Cards):**
   - **Repeat Buyer Rate %** (`3.00%`)
   - **EMI Revenue Share %** (`80.58%`)
   - **Delayed Avg Review** (`2.56★`)
2. **Visual 1 (Full Width):**
   - **Avg Review Score by Delivery Status** (`On-Time / Early` vs `Delayed`)
3. **Visual 2 (Full Width):**
   - **AOV by Installment Tier** (`1x (Full)` through `11+x`)

## 3. Mobile Design Rules Enforced
- **No wide multi-column tables** on mobile canvas (keep detailed tables desktop-only).
- Keep card callout fonts ≥ 20pt and disable visual backgrounds/shadows that clip on narrow 375px screens.
- Use high-contrast `dark` executive boardroom palette (`#0B1220` deep slate canvas, `#111827` elevated cards, `#22D3EE` cyan & `#F97316` orange accents).
