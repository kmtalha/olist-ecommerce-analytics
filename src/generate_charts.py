"""
High-DPI Executive Charts Generator — Boardroom Dark Mode (300 DPI)

Reads strictly from `data/processed/state/03_eda_summary.json` and saves all 7 publication-grade
Executive Dark Mode charts into `images/` matching the Power BI `dark` theme.

Usage:
    python src/generate_charts.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# Prevent matplotlib font cache permission issues inside sandbox
MPL_CACHE = Path(".mplcache").resolve()
MPL_CACHE.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(MPL_CACHE)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np

SUMMARY_PATH = Path("data/processed/state/03_eda_summary.json")
CHARTS_DIR = Path("images")

# Boardroom Executive Dark Palette (100% aligned with Power BI `dark` theme)
CANVAS_BG = "#0B1220"     # Deep Midnight Slate figure canvas
CARD_BG = "#111827"       # Elevated Dark Panel axes background
BORDER_COL = "#1F2937"    # Subtle card border / spine
GRID_COL = "#1E293B"      # Crisp muted gridlines
TEXT_MAIN = "#F8FAFC"     # Primary crisp white text
TEXT_MUTED = "#94A3B8"    # Secondary slate labels
CYAN = "#22D3EE"          # Primary executive highlight
ORANGE = "#F97316"        # Warm high-contrast accent
AMBER = "#F59E0B"         # Caution / mid-tier highlight
EMERALD = "#10B981"       # Positive / on-time highlight
ROSE = "#FB7185"          # Risk / delay / low-review alert
VIOLET = "#A78BFA"        # Secondary comparison series
SLATE_BAR = "#475569"     # Baseline neutral bar

plt.rcParams.update({
    "figure.facecolor": CANVAS_BG,
    "axes.facecolor": CARD_BG,
    "axes.edgecolor": BORDER_COL,
    "axes.linewidth": 1.0,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": GRID_COL,
    "grid.linestyle": "--",
    "grid.linewidth": 0.8,
    "grid.alpha": 0.9,
    "text.color": TEXT_MAIN,
    "text.parse_math": False,
    "axes.labelcolor": TEXT_MAIN,
    "xtick.color": TEXT_MUTED,
    "ytick.color": TEXT_MUTED,
    "font.family": "DejaVu Sans",
    "font.size": 9.8,
    "axes.titlesize": 12.0,
    "axes.titleweight": "bold",
    "axes.labelsize": 10.0,
    "legend.facecolor": "#0F172A",
    "legend.edgecolor": "#334155",
    "legend.labelcolor": TEXT_MAIN,
})


def style_axes(ax, hide_top: bool = True, hide_right: bool = True) -> None:
    ax.set_facecolor(CARD_BG)
    if hide_top:
        ax.spines["top"].set_visible(False)
    if hide_right:
        ax.spines["right"].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#334155")
    ax.tick_params(colors=TEXT_MUTED, labelsize=9)


def fmt_brl_short(x: float, _pos: int = 0) -> str:
    if x >= 1e6:
        return f"R$ {x/1e6:.2f}M"
    if x >= 1e3:
        return f"R$ {x/1e3:.0f}K"
    return f"R$ {x:.0f}"


def chart_01_monthly_trend(data: dict) -> None:
    mt = data["segment_breakdowns"]["monthly_trend"]
    full = [m for m in mt if m["month_completeness"] == "Full Active (2017-01..2018-08)"]
    months = [m["order_month"] for m in full]
    revs = [m["net_revenue_brl"] for m in full]
    late_pcts = [m["late_delivery_pct"] for m in full]

    fig, ax1 = plt.subplots(figsize=(13.0, 6.0), dpi=300)
    style_axes(ax1, hide_top=True, hide_right=False)
    ax1.spines["right"].set_color("#334155")

    x = np.arange(len(months))
    bar_colors = [ORANGE if m == "2017-11" else CYAN for m in months]
    ax1.bar(x, revs, color=bar_colors, alpha=0.88, width=0.64, edgecolor="#020617", linewidth=0.5, label="Delivered GMV (BRL)")
    ax1.set_ylabel("Delivered GMV (BRL)", color=CYAN, fontweight="bold", labelpad=8)
    ax1.yaxis.set_major_formatter(mtick.FuncFormatter(fmt_brl_short))
    ax1.set_xticks(x)
    ax1.set_xticklabels(months, rotation=40, ha="right", fontsize=8.8, color=TEXT_MUTED)
    ax1.set_ylim(0, max(revs) * 1.24)

    # Annotate Nov 2017 Black Friday peak
    pk_idx = months.index("2017-11")
    ax1.annotate(
        f"Black Friday Peak\nR$ {revs[pk_idx]/1e6:.2f}M (7,289 orders)",
        xy=(pk_idx, revs[pk_idx]),
        xytext=(pk_idx - 4.4, revs[pk_idx] * 1.09),
        fontsize=8.8,
        fontweight="bold",
        color=ORANGE,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#0F172A", edgecolor=ORANGE, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=ORANGE, lw=1.4),
    )

    ax2 = ax1.twinx()
    ax2.grid(False)
    ax2.spines["top"].set_visible(False)
    ax2.spines["left"].set_visible(False)
    ax2.spines["right"].set_color("#334155")
    ax2.tick_params(colors=ROSE, labelsize=9)
    ax2.plot(x, late_pcts, color=ROSE, marker="o", linewidth=2.5, markersize=6, markerfacecolor="#0B1220", markeredgewidth=2, label="Late Delivery Rate (%)")
    ax2.set_ylabel("Late Delivery Rate (%)", color=ROSE, fontweight="bold", labelpad=8)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_ylim(0, max(late_pcts) * 1.30)

    # Annotate Mar 2018 logistics shock
    wk_idx = months.index("2018-03")
    ax2.annotate(
        f"Logistics Shock (2018-03)\n{late_pcts[wk_idx]:.2f}% Late | Avg 3.81★",
        xy=(wk_idx, late_pcts[wk_idx]),
        xytext=(wk_idx + 1.0, late_pcts[wk_idx] + 2.6),
        fontsize=8.8,
        fontweight="bold",
        color=ROSE,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#0F172A", edgecolor=ROSE, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=ROSE, lw=1.4),
    )

    fig.suptitle(
        "OLIST BRAZIL  |  Monthly Delivered GMV vs. Late Delivery Rate",
        fontsize=14, fontweight="bold", color=TEXT_MAIN, x=0.04, ha="left", y=0.96,
    )
    fig.text(
        0.04, 0.905,
        "Full Active Months (2017-01 to 2018-08: 96,211 orders / 99.72% of delivered volume; 3 partial edge months excluded from trend)",
        fontsize=9.2, color=TEXT_MUTED, ha="left",
    )
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True, fontsize=9)
    plt.tight_layout(rect=[0.01, 0.02, 0.99, 0.88])
    plt.savefig(CHARTS_DIR / "01_monthly_revenue_and_late_rate.png", dpi=300, facecolor=CANVAS_BG)
    plt.close()


def chart_02_delivery_vs_review(data: dict) -> None:
    buckets = data["delivery_vs_review"]["delay_buckets"]
    labels = [b["bucket"].replace(" (", "\n(") for b in buckets]
    avg_scores = [b["avg_review_score"] for b in buckets]
    one_star = [b["one_star_pct"] for b in buckets]
    orders_cnt = [b["orders"] for b in buckets]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.2, 6.0), dpi=300)
    style_axes(ax1)
    style_axes(ax2)

    x = np.arange(len(labels))
    bar_colors = [EMERALD if i < 3 else (AMBER if i == 3 else ROSE) for i in range(len(labels))]

    # Left: Avg Review Score
    bars1 = ax1.bar(x, avg_scores, color=bar_colors, alpha=0.92, width=0.60, edgecolor="#020617", linewidth=0.5)
    ax1.axhline(4.16, color=CYAN, linestyle="--", linewidth=1.4, label="Marketplace Avg (4.16★)")
    ax1.set_ylim(0, 5.45)
    ax1.set_ylabel("Average Review Score (1–5 Stars)", fontweight="bold")
    ax1.set_title("Review Score Cliff by Delivery Delay Bucket", color=TEXT_MAIN, pad=10)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.0, rotation=22, ha="right")
    for b, val, n in zip(bars1, avg_scores, orders_cnt):
        ax1.text(
            b.get_x() + b.get_width() / 2, val + 0.10,
            f"{val:.2f}★\n({n:,})", ha="center", va="bottom",
            fontsize=7.8, fontweight="bold", color=TEXT_MAIN,
            bbox=dict(boxstyle="round,pad=0.14", facecolor=CARD_BG, edgecolor="none", alpha=0.88),
        )
    ax1.legend(loc="lower left", fontsize=8.8)

    # Right: 1-Star Rate %
    bars2 = ax2.bar(x, one_star, color=bar_colors, alpha=0.92, width=0.60, edgecolor="#020617", linewidth=0.5)
    ax2.set_ylim(0, 84)
    ax2.set_ylabel("1-Star Review Rate (%)", fontweight="bold")
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_title("1-Star Complaint Explosion (7.02x Risk on Late Orders)", color=TEXT_MAIN, pad=10)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.0, rotation=22, ha="right")
    for b, val in zip(bars2, one_star):
        ax2.text(
            b.get_x() + b.get_width() / 2, val + 1.6,
            f"{val:.1f}%", ha="center", va="bottom",
            fontsize=8.5, fontweight="bold", color=TEXT_MAIN,
        )

    fig.suptitle(
        "DELIVERY SLA IMPACT  |  On-Time (4.29★) vs. Delayed (2.56★) Customer Satisfaction",
        fontsize=14, fontweight="bold", color=TEXT_MAIN, x=0.03, ha="left", y=0.96,
    )
    fig.text(
        0.03, 0.905,
        "Paired delivered orders (n = 95,824)  •  Welch's t = 89.46 (p < 0.0001, Cohen's d = 1.21)  •  Chi-Square = 12,572.02",
        fontsize=9.2, color=TEXT_MUTED, ha="left",
    )
    plt.tight_layout(rect=[0.01, 0.02, 0.99, 0.87])
    plt.savefig(CHARTS_DIR / "02_delivery_delay_vs_review_score.png", dpi=300, facecolor=CANVAS_BG)
    plt.close()


def chart_03_categories(data: dict) -> None:
    top10 = data["category_analysis"]["top10_by_revenue"][::-1]
    worst10 = data["category_analysis"]["worst10_by_review_min100_orders"][::-1]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.6, 6.2), dpi=300)
    style_axes(ax1)
    style_axes(ax2)

    # Left: Top 10 by GMV
    cats1 = [c["category"].replace("_", " ").title() for c in top10]
    gmv1 = [c["total_gmv_brl"] for c in top10]
    rev1 = [c["avg_review_score"] for c in top10]
    y1 = np.arange(len(cats1))
    colors1 = [ROSE if r < 4.0 else CYAN for r in rev1]
    bars1 = ax1.barh(y1, gmv1, color=colors1, alpha=0.9, height=0.66, edgecolor="#020617", linewidth=0.5)
    ax1.set_yticks(y1)
    ax1.set_yticklabels(cats1, fontsize=9.2, color=TEXT_MAIN)
    ax1.xaxis.set_major_formatter(mtick.FuncFormatter(fmt_brl_short))
    ax1.set_xlabel("Delivered GMV (BRL)", fontweight="bold")
    ax1.set_title("Top 10 Categories by GMV (62.38% Share)  •  Rose = Review < 4.00★", color=TEXT_MAIN, pad=10, fontsize=10.8)
    ax1.set_xlim(0, max(gmv1) * 1.33)
    for b, g, r in zip(bars1, gmv1, rev1):
        lbl_col = ROSE if r < 4.0 else TEXT_MAIN
        ax1.text(g + 24000, b.get_y() + b.get_height() / 2, f"R$ {g/1e6:.2f}M ({r:.2f}★)", va="center", fontsize=8.3, fontweight="bold", color=lbl_col)

    # Right: Worst 10 by Review Score (>=100 orders)
    cats2 = [c["category"].replace("_", " ").title() for c in worst10]
    sc2 = [c["avg_review_score"] for c in worst10]
    ords2 = [c["unique_orders"] for c in worst10]
    y2 = np.arange(len(cats2))
    colors2 = [ROSE if s < 3.85 else AMBER for s in sc2]
    bars2 = ax2.barh(y2, sc2, color=colors2, alpha=0.9, height=0.66, edgecolor="#020617", linewidth=0.5)
    ax2.axvline(4.16, color=CYAN, linestyle="--", linewidth=1.4, label="Marketplace Avg (4.16★)")
    ax2.set_yticks(y2)
    ax2.set_yticklabels(cats2, fontsize=9.2, color=TEXT_MAIN)
    ax2.set_xlabel("Average Review Score (1–5 Stars)", fontweight="bold")
    ax2.set_title("Bottom 10 Categories by Review Score (Min. 100 Orders)", color=TEXT_MAIN, pad=10, fontsize=10.8)
    ax2.set_xlim(3.0, 4.55)
    for b, s, o in zip(bars2, sc2, ords2):
        ax2.text(s + 0.025, b.get_y() + b.get_height() / 2, f"{s:.2f}★ (n={o:,})", va="center", fontsize=8.3, fontweight="bold", color=TEXT_MAIN)
    ax2.legend(loc="upper right", fontsize=8.8)

    fig.suptitle(
        "CATEGORY PORTFOLIO  |  Revenue Leaders vs. Customer Satisfaction Bottlenecks",
        fontsize=14, fontweight="bold", color=TEXT_MAIN, x=0.03, ha="left", y=0.96,
    )
    fig.text(
        0.03, 0.905,
        "High-volume Bed Bath Table (3.92★) & Furniture Decor (3.95★) appear in both Top 10 GMV and Bottom 10 Satisfaction",
        fontsize=9.2, color=TEXT_MUTED, ha="left",
    )
    plt.tight_layout(rect=[0.01, 0.02, 0.99, 0.87])
    plt.savefig(CHARTS_DIR / "03_top_and_worst_categories.png", dpi=300, facecolor=CANVAS_BG)
    plt.close()


def chart_04_repeat_buyers(data: dict) -> None:
    rep = data["repeat_buyer_analysis"]
    top_cats = rep["top_first_categories_by_repeat_min500"][::-1]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.0, 5.8), dpi=300)
    style_axes(ax1)
    style_axes(ax2)

    # Left: LTV Comparison & Diagnostics Box
    segs = ["One-Time Buyers\n(90,557 | 97.00%)", "Repeat Buyers (2+ Orders)\n(2,801 | 3.00%)"]
    ltvs = [rep["onetime_buyer_ltv_brl"], rep["repeat_buyer_ltv_brl"]]
    bars = ax1.bar(segs, ltvs, color=[SLATE_BAR, ORANGE], width=0.46, alpha=0.92, edgecolor="#020617", linewidth=0.6)
    ax1.set_ylabel("Average Lifetime Revenue per Buyer (BRL)", fontweight="bold")
    ax1.set_title("Customer Lifetime Value (LTV): 1.92x Multiplier", color=TEXT_MAIN, pad=10)
    ax1.set_ylim(0, max(ltvs) * 1.48)
    ax1.tick_params(axis="x", colors=TEXT_MAIN, labelsize=9.2)
    for b, v in zip(bars, ltvs):
        ax1.text(b.get_x() + b.get_width() / 2, v + 10, f"R$ {v:.2f}", ha="center", va="bottom", fontsize=11, fontweight="bold", color=TEXT_MAIN)

    callout = (
        f"RETENTION DIAGNOSTICS (customer_unique_id)\n"
        f"• Overall Repeat Rate: {rep['repeat_buyer_rate_pct']:.2f}% (2,801 / 93,358)\n"
        f"• Same-Day Split Orders: {rep['same_day_share_of_repeat_pct']:.2f}% (853 buyers)\n"
        f"• True Multi-Day Repeat: {rep['multiday_repeat_rate_pct']:.2f}% (2,015 buyers)\n"
        f"• 1st Order On-Time → Repeat: {rep['repeat_rate_after_ontime_1st_order_pct']:.2f}%\n"
        f"• 1st Order Delayed → Repeat: {rep['repeat_rate_after_late_1st_order_pct']:.2f}% (p = 0.0123)"
    )
    ax1.text(
        0.04, 0.95, callout, transform=ax1.transAxes, va="top", fontsize=8.4, color=TEXT_MAIN,
        bbox=dict(boxstyle="round,pad=0.55", facecolor="#0F172A", edgecolor=CYAN, alpha=0.96),
    )

    # Right: Top First-Purchase Categories by Repeat Rate
    cats = [c["category"].replace("_", " ").title() for c in top_cats]
    rates = [c["repeat_rate_pct"] for c in top_cats]
    y = np.arange(len(cats))
    bars2 = ax2.barh(y, rates, color=CYAN, alpha=0.9, height=0.64, edgecolor="#020617", linewidth=0.5)
    ax2.axvline(3.0, color=ORANGE, linestyle="--", linewidth=1.5, label="Overall Repeat Rate (3.00%)")
    ax2.set_yticks(y)
    ax2.set_yticklabels(cats, fontsize=9.2, color=TEXT_MAIN)
    ax2.xaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_xlabel("Repeat Buyer Conversion Rate (%)", fontweight="bold")
    ax2.set_title("Top First-Order Categories by Repeat Rate (Min. 500 Buyers)", color=TEXT_MAIN, pad=10)
    ax2.set_xlim(0, max(rates) * 1.22)
    for b, r in zip(bars2, rates):
        ax2.text(r + 0.16, b.get_y() + b.get_height() / 2, f"{r:.2f}%", va="center", fontsize=8.6, fontweight="bold", color=TEXT_MAIN)
    ax2.legend(loc="lower right", fontsize=8.8)

    fig.suptitle(
        "CUSTOMER RETENTION  |  3.00% Repeat Rate Leaves Massive LTV Expansion on the Table",
        fontsize=14, fontweight="bold", color=TEXT_MAIN, x=0.03, ha="left", y=0.96,
    )
    fig.text(
        0.03, 0.905,
        "Repeat buyers represent 3.00% of unique buyers yet generate 5.60% (R$ 864.19K) of delivered GMV  •  Median repurchase gap: 28.98 days",
        fontsize=9.2, color=TEXT_MUTED, ha="left",
    )
    plt.tight_layout(rect=[0.01, 0.02, 0.99, 0.87])
    plt.savefig(CHARTS_DIR / "04_repeat_buyer_and_retention.png", dpi=300, facecolor=CANVAS_BG)
    plt.close()


def chart_05_emi_impact(data: dict) -> None:
    emi = data["emi_analysis"]
    tiers = emi["by_installment_tier"]
    curve = emi["installment_1_to_10plus_curve"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.2, 5.9), dpi=300)
    style_axes(ax1)
    style_axes(ax2, hide_top=True, hide_right=False)
    ax2.spines["right"].set_color("#334155")

    # Left: Order Share vs Revenue Share by Installment Tier
    t_labels = [t["tier"] for t in tiers]
    ord_share = [t["order_share_pct"] for t in tiers]
    rev_share = [t["revenue_share_pct"] for t in tiers]
    x = np.arange(len(t_labels))
    w = 0.36
    b1 = ax1.bar(x - w / 2, ord_share, width=w, color=SLATE_BAR, alpha=0.92, edgecolor="#020617", linewidth=0.5, label="Order Share (%)")
    b2 = ax1.bar(x + w / 2, rev_share, width=w, color=ORANGE, alpha=0.94, edgecolor="#020617", linewidth=0.5, label="Revenue Share (%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(t_labels, fontsize=9.2, color=TEXT_MAIN)
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax1.set_ylabel("Share of Credit Card Volume (%)", fontweight="bold")
    ax1.set_title("Installment Tiers: Order Share vs. Revenue Share", color=TEXT_MAIN, pad=10)
    ax1.set_ylim(0, 41)
    for bars in (b1, b2):
        for b in bars:
            h = b.get_height()
            ax1.text(b.get_x() + b.get_width() / 2, h + 0.7, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=TEXT_MAIN)
    ax1.legend(loc="upper right", fontsize=8.8)

    # Right: Installment Count (1..10+) vs AOV & Review Score
    c_labels = [f"{c['installments']}x" for c in curve]
    c_aov = [c["aov_brl"] for c in curve]
    c_rev = [c["avg_review_score"] for c in curve]
    x2 = np.arange(len(c_labels))
    bars_aov = ax2.bar(x2, c_aov, color=CYAN, alpha=0.88, width=0.62, edgecolor="#020617", linewidth=0.5, label="Average Order Value (BRL)")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(c_labels, fontsize=9.0, color=TEXT_MAIN)
    ax2.set_ylabel("Average Order Value (BRL)", color=CYAN, fontweight="bold")
    ax2.set_ylim(0, max(c_aov) * 1.22)
    for b, val in zip(bars_aov, c_aov):
        ax2.text(b.get_x() + b.get_width() / 2, val + 7, f"R${val:.0f}", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=TEXT_MAIN)

    ax2_r = ax2.twinx()
    ax2_r.grid(False)
    ax2_r.spines["top"].set_visible(False)
    ax2_r.spines["left"].set_visible(False)
    ax2_r.spines["right"].set_color("#334155")
    ax2_r.tick_params(colors=ROSE, labelsize=9)
    ax2_r.plot(x2, c_rev, color=ROSE, marker="o", linewidth=2.4, markersize=5.5, markerfacecolor="#0B1220", markeredgewidth=2, label="Avg Review Score")
    ax2_r.set_ylabel("Average Review Score (1–5)", color=ROSE, fontweight="bold")
    ax2_r.set_ylim(3.75, 4.38)

    ax2.set_title("Installments (1x–10+x) vs. AOV & Review Score", color=TEXT_MAIN, pad=10)
    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper left", fontsize=8.6)

    fig.suptitle(
        "EMI FINANCING ENGINE  |  Credit Card Installments Drive 80.58% of Card Revenue & 1.96x AOV Lift",
        fontsize=14, fontweight="bold", color=TEXT_MAIN, x=0.03, ha="left", y=0.96,
    )
    fig.text(
        0.03, 0.905,
        "1x Full Payment AOV: R$ 100.62 vs. EMI (2+x) AOV: R$ 197.08 (+95.87%, Welch t = 65.73, ANOVA F = 2,645.48, p < 0.0001)",
        fontsize=9.2, color=TEXT_MUTED, ha="left",
    )
    plt.tight_layout(rect=[0.01, 0.02, 0.99, 0.87])
    plt.savefig(CHARTS_DIR / "05_emi_installments_impact.png", dpi=300, facecolor=CANVAS_BG)
    plt.close()


def chart_06_regional_logistics(data: dict) -> None:
    regs = data["segment_breakdowns"]["by_region"]
    names = [r["region"] for r in regs]
    rev_share = [r["revenue_share_pct"] for r in regs]
    lead_days = [r["avg_lead_time_days"] for r in regs]
    late_pct = [r["late_delivery_pct"] for r in regs]
    rev_score = [r["avg_review_score"] for r in regs]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.0, 5.8), dpi=300)
    style_axes(ax1)
    style_axes(ax2, hide_top=True, hide_right=False)
    ax2.spines["right"].set_color("#334155")

    x = np.arange(len(names))

    # Left: Lead time & Late delivery rate
    w = 0.36
    b1 = ax1.bar(x - w / 2, lead_days, width=w, color=VIOLET, alpha=0.92, edgecolor="#020617", linewidth=0.5, label="Avg Lead Time (Days)")
    b2 = ax1.bar(x + w / 2, late_pct, width=w, color=ROSE, alpha=0.92, edgecolor="#020617", linewidth=0.5, label="Late Delivery Rate (%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(names, fontsize=9.4, color=TEXT_MAIN)
    ax1.set_ylabel("Days / Percentage (%)", fontweight="bold")
    ax1.set_title("Regional Logistics Friction: Lead Time vs. Late Rate", color=TEXT_MAIN, pad=10)
    ax1.set_ylim(0, max(lead_days) * 1.24)
    for b in b1:
        h = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, h + 0.5, f"{h:.1f}d", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=TEXT_MAIN)
    for b in b2:
        h = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, h + 0.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=ROSE)
    ax1.legend(loc="upper left", fontsize=8.8)

    # Right: Revenue Share vs Review Score
    bars = ax2.bar(x, rev_share, color=ORANGE, alpha=0.9, width=0.52, edgecolor="#020617", linewidth=0.5, label="GMV Share (%)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names, fontsize=9.4, color=TEXT_MAIN)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_ylabel("Share of Total GMV (%)", color=ORANGE, fontweight="bold")
    ax2.set_ylim(0, max(rev_share) * 1.22)
    for b, val in zip(bars, rev_share):
        ax2.text(b.get_x() + b.get_width() / 2, val + 1.4, f"{val:.1f}%", ha="center", va="bottom", fontsize=8.6, fontweight="bold", color=TEXT_MAIN)

    ax2_r = ax2.twinx()
    ax2_r.grid(False)
    ax2_r.spines["top"].set_visible(False)
    ax2_r.spines["left"].set_visible(False)
    ax2_r.spines["right"].set_color("#334155")
    ax2_r.tick_params(colors=CYAN, labelsize=9)
    ax2_r.plot(x, rev_score, color=CYAN, marker="s", linewidth=2.5, markersize=6.5, markerfacecolor="#0B1220", markeredgewidth=2, label="Avg Review Score")
    ax2_r.set_ylabel("Average Review Score (1–5)", color=CYAN, fontweight="bold")
    ax2_r.set_ylim(3.72, 4.36)
    for xi, sc in zip(x, rev_score):
        if sc < 4.0:
            ax2_r.text(xi, sc - 0.032, f"{sc:.2f}★", ha="center", va="top", fontsize=8.8, fontweight="bold", color=CYAN)
        else:
            ax2_r.text(xi, sc + 0.025, f"{sc:.2f}★", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=CYAN)

    ax2.set_title("Regional GMV Share vs. Customer Satisfaction", color=TEXT_MAIN, pad=10)
    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper right", fontsize=8.6)

    fig.suptitle(
        "GEOGRAPHIC LOGISTICS  |  Northeast (14.33% Late) & North (22.59d Lead Time) Drag Satisfaction",
        fontsize=14, fontweight="bold", color=TEXT_MAIN, x=0.03, ha="left", y=0.96,
    )
    fig.text(
        0.03, 0.905,
        "Southeast drives 64.60% of GMV at 10.75d lead time (4.18★), while Northeast pays R$ 201.52 AOV yet waits 20.01d (3.97★)",
        fontsize=9.2, color=TEXT_MUTED, ha="left",
    )
    plt.tight_layout(rect=[0.01, 0.02, 0.99, 0.87])
    plt.savefig(CHARTS_DIR / "06_regional_logistics_and_review.png", dpi=300, facecolor=CANVAS_BG)
    plt.close()


def chart_07_rfm_segments(data: dict) -> None:
    segs = data["rfm_segmentation"]["segments"][::-1]
    names = [s["segment"] for s in segs]
    rev_sh = [s["revenue_share_pct"] for s in segs]
    cust_sh = [s["customer_share_pct"] for s in segs]
    ltvs = [s["avg_monetary_brl"] for s in segs]
    revs = [s["avg_review_score"] for s in segs]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.2, 5.8), dpi=300)
    style_axes(ax1)
    style_axes(ax2)
    ax1.grid(axis="y", visible=False)
    ax2.grid(axis="y", visible=False)
    ax1.grid(axis="x", color=GRID_COL, linestyle="--", linewidth=0.8)
    ax2.grid(axis="x", color=GRID_COL, linestyle="--", linewidth=0.8)

    y = np.arange(len(names))
    h = 0.36
    b1 = ax1.barh(y + h / 2, rev_sh, height=h, color=[ORANGE if n == "At-Risk High-Value" else CYAN for n in names], alpha=0.92, label="GMV Share (%)")
    b2 = ax1.barh(y - h / 2, cust_sh, height=h, color=SLATE_BAR, alpha=0.90, label="Customer Share (%)")
    ax1.set_yticks(y)
    ax1.set_yticklabels(names, fontsize=9.3, color=TEXT_MAIN)
    ax1.xaxis.set_major_formatter(mtick.PercentFormatter())
    ax1.set_xlim(0, 50)
    ax1.set_xlabel("Share of Total (%)", fontweight="bold")
    ax1.set_title("RFM Share: Revenue Concentration vs. Buyer Count", color=TEXT_MAIN, pad=10)
    for b in b1:
        w = b.get_width()
        ax1.text(w + 0.7, b.get_y() + b.get_height() / 2, f"{w:.1f}%", va="center", fontsize=8.2, fontweight="bold", color=TEXT_MAIN)
    for b in b2:
        w = b.get_width()
        ax1.text(w + 0.7, b.get_y() + b.get_height() / 2, f"{w:.1f}%", va="center", fontsize=8.0, color=TEXT_MUTED)
    ax1.legend(loc="lower right", fontsize=8.6)

    ltv_cols = [EMERALD if n == "Champions" else (ORANGE if n == "At-Risk High-Value" else CYAN) for n in names]
    bars2 = ax2.barh(y, ltvs, height=0.58, color=ltv_cols, alpha=0.92)
    ax2.set_yticks(y)
    ax2.set_yticklabels([""] * len(names))
    ax2.set_xlim(0, max(ltvs) * 1.36)
    ax2.set_xlabel("Average Customer Lifetime Value (BRL)", fontweight="bold")
    ax2.set_title("Average LTV & Satisfaction by RFM Segment", color=TEXT_MAIN, pad=10)
    for b, ltv, sc in zip(bars2, ltvs, revs):
        col = ROSE if sc <= 4.05 else TEXT_MAIN
        ax2.text(ltv + 7, b.get_y() + b.get_height() / 2, f"R$ {ltv:.2f}  ({sc:.2f}★)", va="center", fontsize=8.5, fontweight="bold", color=col)

    fig.suptitle(
        "RFM SEGMENTATION  |  At-Risk High-Value Buyers Hold 40.04% of GMV (R$ 6.17M) With Lowest Satisfaction",
        fontsize=13.5, fontweight="bold", color=TEXT_MAIN, x=0.03, ha="left", y=0.96,
    )
    fig.text(
        0.03, 0.905,
        "Snapshot: 2018-08-30 (n = 93,358 unique buyers)  •  Champions (1.06%) reach R$ 372.56 LTV & 4.28★ vs. At-Risk High-Value (22.16%) at 4.04★",
        fontsize=9.1, color=TEXT_MUTED, ha="left",
    )
    plt.tight_layout(rect=[0.01, 0.02, 0.99, 0.87])
    plt.savefig(CHARTS_DIR / "07_rfm_customer_segments.png", dpi=300, facecolor=CANVAS_BG)
    plt.close()


def main() -> None:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    chart_01_monthly_trend(data)
    chart_02_delivery_vs_review(data)
    chart_03_categories(data)
    chart_04_repeat_buyers(data)
    chart_05_emi_impact(data)
    chart_06_regional_logistics(data)
    chart_07_rfm_segments(data)
    created = sorted(p.name for p in CHARTS_DIR.glob("*.png"))
    print(json.dumps({"status": "success", "theme": "executive_dark", "charts_created": created}, indent=2))


if __name__ == "__main__":
    main()
