"""
Exploratory Data Analysis for the AI-Powered BI & Sales Analytics Platform.

Produces:
    - Distribution plots for key numeric fields
    - Correlation heatmap
    - Outlier detection summary
    - Business KPI snapshot (printed + saved as JSON)
    - Category / region / seasonality visualizations

All figures are saved as high-resolution PNGs to reports/figures/ for direct
inclusion in the analytics report.

Run:
    python -m src.analytics.eda
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from src.config import FIGURES_DIR, PROCESSED_DATA_DIR
from src.logger import get_logger

logger = get_logger(__name__)

sns.set_theme(style="whitegrid", palette="deep")
plt.rcParams["figure.dpi"] = 120
plt.rcParams["savefig.bbox"] = "tight"


def load_data() -> dict[str, pd.DataFrame]:
    orders = pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv", parse_dates=["order_date"])
    products = pd.read_csv(PROCESSED_DATA_DIR / "products_clean.csv")
    customers = pd.read_csv(PROCESSED_DATA_DIR / "customers_clean.csv")
    merged = orders.merge(products, on="product_id", suffixes=("", "_prod")).merge(
        customers, on="customer_id", suffixes=("", "_cust")
    )
    return {"orders": orders, "products": products, "customers": customers, "merged": merged}


def plot_distributions(orders: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    fields = ["net_sales", "profit", "quantity", "discount"]
    titles = ["Net Sales Distribution", "Profit Distribution", "Quantity Distribution", "Discount Distribution"]

    for ax, field, title in zip(axes.flat, fields, titles):
        sns.histplot(orders[field], bins=50, kde=True, ax=ax, color="#2E5EAA")
        ax.set_title(title, fontsize=12, fontweight="bold")
        ax.set_xlabel(field.replace("_", " ").title())

    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "01_distributions.png")
    plt.close()
    logger.info("Saved 01_distributions.png")


def plot_correlation_heatmap(orders: pd.DataFrame) -> None:
    numeric_cols = ["quantity", "unit_price", "unit_cost", "discount", "gross_sales",
                     "net_sales", "profit", "profit_margin_pct", "shipping_cost"]
    corr = orders[numeric_cols].corr()

    plt.figure(figsize=(10, 8))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="RdBu_r", center=0, square=True,
                cbar_kws={"shrink": 0.8})
    plt.title("Correlation Matrix — Order Financial Metrics", fontsize=13, fontweight="bold")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "02_correlation_heatmap.png")
    plt.close()
    logger.info("Saved 02_correlation_heatmap.png")


def detect_outliers_summary(orders: pd.DataFrame) -> dict:
    summary = {}
    for col in ["net_sales", "profit", "quantity", "shipping_cost"]:
        q1, q3 = orders[col].quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        n_outliers = int(((orders[col] < lower) | (orders[col] > upper)).sum())
        summary[col] = {
            "q1": round(float(q1), 2), "q3": round(float(q3), 2),
            "iqr_lower_bound": round(float(lower), 2), "iqr_upper_bound": round(float(upper), 2),
            "outlier_count": n_outliers,
            "outlier_pct": round(100 * n_outliers / len(orders), 2),
        }
    return summary


def plot_category_profit(merged: pd.DataFrame) -> None:
    cat_profit = merged.groupby("category")["profit"].sum().sort_values(ascending=False)

    plt.figure(figsize=(10, 6))
    colors = sns.color_palette("viridis", len(cat_profit))
    bars = plt.bar(cat_profit.index, cat_profit.values, color=colors)
    plt.title("Total Profit by Category", fontsize=13, fontweight="bold")
    plt.ylabel("Total Profit ($)")
    plt.xticks(rotation=30, ha="right")
    for bar in bars:
        h = bar.get_height()
        plt.text(bar.get_x() + bar.get_width() / 2, h, f"${h:,.0f}", ha="center", va="bottom", fontsize=9)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "03_category_profit.png")
    plt.close()
    logger.info("Saved 03_category_profit.png")


def plot_monthly_trend(orders: pd.DataFrame) -> None:
    monthly = orders.groupby("year_month").agg(net_sales=("net_sales", "sum"), profit=("profit", "sum")).reset_index()
    monthly = monthly.sort_values("year_month")

    fig, ax1 = plt.subplots(figsize=(14, 6))
    ax1.plot(monthly["year_month"], monthly["net_sales"], marker="o", color="#2E5EAA", label="Net Sales")
    ax1.set_ylabel("Net Sales ($)", color="#2E5EAA")
    ax1.tick_params(axis="x", rotation=90)

    ax2 = ax1.twinx()
    ax2.plot(monthly["year_month"], monthly["profit"], marker="s", color="#D65F5F", label="Profit")
    ax2.set_ylabel("Profit ($)", color="#D65F5F")

    plt.title("Monthly Net Sales & Profit Trend", fontsize=13, fontweight="bold")
    fig.tight_layout()
    plt.savefig(FIGURES_DIR / "04_monthly_trend.png")
    plt.close()
    logger.info("Saved 04_monthly_trend.png")


def plot_seasonality(orders: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    month_sales = orders.groupby("order_month")["net_sales"].mean()
    axes[0].bar(month_sales.index, month_sales.values, color="#4C72B0")
    axes[0].set_title("Average Net Sales by Month", fontweight="bold")
    axes[0].set_xlabel("Month")
    axes[0].set_xticks(range(1, 13))

    dow_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    dow_sales = orders.groupby("order_day_of_week")["net_sales"].sum().reindex(dow_order)
    axes[1].bar(dow_sales.index, dow_sales.values, color="#55A868")
    axes[1].set_title("Total Net Sales by Day of Week", fontweight="bold")
    axes[1].tick_params(axis="x", rotation=45)

    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "05_seasonality.png")
    plt.close()
    logger.info("Saved 05_seasonality.png")


def plot_region_performance(merged: pd.DataFrame) -> None:
    region_stats = merged.groupby("region")["net_sales"].sum().sort_values(ascending=False)

    plt.figure(figsize=(10, 6))
    sns.barplot(x=region_stats.values, y=region_stats.index, hue=region_stats.index,
                palette="mako", legend=False)
    plt.title("Net Sales by Region", fontsize=13, fontweight="bold")
    plt.xlabel("Net Sales ($)")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "06_region_performance.png")
    plt.close()
    logger.info("Saved 06_region_performance.png")


def plot_discount_vs_profit(orders: pd.DataFrame) -> None:
    sample = orders.sample(min(5000, len(orders)), random_state=42)

    plt.figure(figsize=(9, 6))
    plt.scatter(sample["discount"], sample["profit"], alpha=0.3, s=15, c=sample["profit"], cmap="coolwarm")
    plt.axhline(0, color="black", linewidth=0.8, linestyle="--")
    plt.title("Discount Level vs. Profit (sampled)", fontsize=13, fontweight="bold")
    plt.xlabel("Discount Rate")
    plt.ylabel("Profit ($)")
    plt.colorbar(label="Profit ($)")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "07_discount_vs_profit.png")
    plt.close()
    logger.info("Saved 07_discount_vs_profit.png")


def compute_business_kpis(orders: pd.DataFrame, customers: pd.DataFrame) -> dict:
    total_orders = orders["order_id"].nunique()
    kpis = {
        "total_orders": int(total_orders),
        "total_customers": int(customers["customer_id"].nunique()),
        "total_net_sales": round(float(orders["net_sales"].sum()), 2),
        "total_profit": round(float(orders["profit"].sum()), 2),
        "avg_order_value": round(float(orders["net_sales"].mean()), 2),
        "avg_profit_margin_pct": round(float(orders["profit_margin_pct"].mean()), 2),
        "total_units_sold": int(orders["quantity"].sum()),
        "avg_discount_pct": round(float(orders["discount"].mean() * 100), 2),
    }
    return kpis


def main() -> None:
    data = load_data()
    orders, products, customers, merged = data["orders"], data["products"], data["customers"], data["merged"]

    logger.info("Generating EDA visualizations...")
    plot_distributions(orders)
    plot_correlation_heatmap(orders)
    plot_category_profit(merged)
    plot_monthly_trend(orders)
    plot_seasonality(orders)
    plot_region_performance(merged)
    plot_discount_vs_profit(orders)

    outliers = detect_outliers_summary(orders)
    kpis = compute_business_kpis(orders, customers)

    report = {"kpis": kpis, "outlier_analysis": outliers}
    with open(FIGURES_DIR.parent / "eda_summary.json", "w") as f:
        json.dump(report, f, indent=2)

    logger.info("Business KPIs: %s", json.dumps(kpis, indent=2))
    logger.info("EDA complete. Figures saved to %s", FIGURES_DIR)


if __name__ == "__main__":
    main()
