"""
Statistical analysis for the AI-Powered BI & Sales Analytics Platform.

Covers:
    - Confidence intervals for average order value
    - Hypothesis testing: weekend vs. weekday sales (independent t-test)
    - ANOVA: profit margin differences across categories
    - Correlation analysis: discount vs. quantity
    - OLS regression: profit ~ discount + quantity + shipping_cost

Each test prints a plain-English business interpretation alongside the
statistical output, since a p-value alone doesn't answer a business question.

Run:
    python -m src.analytics.statistics_analysis
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from src.config import PROCESSED_DATA_DIR, REPORTS_DIR
from src.logger import get_logger

logger = get_logger(__name__)


def load_orders() -> pd.DataFrame:
    return pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv", parse_dates=["order_date"])


def confidence_interval_aov(orders: pd.DataFrame, confidence: float = 0.95) -> dict:
    """95% confidence interval for the true mean order net_sales value."""
    sample = orders["net_sales"]
    mean = sample.mean()
    sem = stats.sem(sample)
    interval = stats.t.interval(confidence, len(sample) - 1, loc=mean, scale=sem)

    result = {
        "mean_net_sales": round(float(mean), 2),
        "confidence_level": confidence,
        "ci_lower": round(float(interval[0]), 2),
        "ci_upper": round(float(interval[1]), 2),
        "interpretation": (
            f"We are {int(confidence * 100)}% confident the true average order value "
            f"lies between ${interval[0]:.2f} and ${interval[1]:.2f}."
        ),
    }
    return result


def test_weekend_vs_weekday(orders: pd.DataFrame) -> dict:
    """Independent two-sample t-test: does net_sales differ between weekend and weekday orders?"""
    weekend = orders.loc[orders["is_weekend"] == True, "net_sales"]
    weekday = orders.loc[orders["is_weekend"] == False, "net_sales"]

    t_stat, p_value = stats.ttest_ind(weekend, weekday, equal_var=False)

    result = {
        "weekend_mean": round(float(weekend.mean()), 2),
        "weekday_mean": round(float(weekday.mean()), 2),
        "t_statistic": round(float(t_stat), 4),
        "p_value": round(float(p_value), 6),
        "significant_at_0.05": bool(p_value < 0.05),
        "interpretation": (
            "Statistically significant difference between weekend and weekday order values "
            "(p < 0.05) — worth investigating for targeted weekend promotions."
            if p_value < 0.05 else
            "No statistically significant difference between weekend and weekday order values "
            "(p >= 0.05) — day-of-week is not, on its own, a meaningful driver of order size."
        ),
    }
    return result


def anova_category_margin(orders: pd.DataFrame, products: pd.DataFrame) -> dict:
    """One-way ANOVA: does profit margin % differ significantly across product categories?"""
    merged = orders.merge(products[["product_id", "category"]], on="product_id")
    groups = [g["profit_margin_pct"].dropna().values for _, g in merged.groupby("category")]

    f_stat, p_value = stats.f_oneway(*groups)

    result = {
        "f_statistic": round(float(f_stat), 4),
        "p_value": round(float(p_value), 6),
        "significant_at_0.05": bool(p_value < 0.05),
        "interpretation": (
            "Profit margins differ significantly across product categories (p < 0.05) — "
            "category-specific pricing/discount strategy is justified."
            if p_value < 0.05 else
            "No statistically significant difference in profit margins across categories."
        ),
    }
    return result


def correlation_discount_quantity(orders: pd.DataFrame) -> dict:
    """Pearson correlation between discount rate and quantity purchased."""
    r, p_value = stats.pearsonr(orders["discount"], orders["quantity"])

    result = {
        "pearson_r": round(float(r), 4),
        "p_value": round(float(p_value), 6),
        "interpretation": (
            f"Correlation of {r:.3f} between discount and quantity purchased — "
            + ("a positive relationship, suggesting discounts do drive incremental volume."
               if r > 0.05 else
               "a negligible relationship, suggesting discounts are not meaningfully driving volume "
               "and may just be eroding margin.")
        ),
    }
    return result


def regression_profit_drivers(orders: pd.DataFrame) -> dict:
    """OLS regression: profit ~ discount + quantity + shipping_cost + unit_price."""
    df = orders[["profit", "discount", "quantity", "shipping_cost", "unit_price"]].dropna()
    X = df[["discount", "quantity", "shipping_cost", "unit_price"]]
    X = sm.add_constant(X)
    y = df["profit"]

    model = sm.OLS(y, X).fit()

    coefficients = {name: round(float(coef), 4) for name, coef in model.params.items()}
    p_values = {name: round(float(p), 6) for name, p in model.pvalues.items()}

    result = {
        "r_squared": round(float(model.rsquared), 4),
        "adj_r_squared": round(float(model.rsquared_adj), 4),
        "coefficients": coefficients,
        "p_values": p_values,
        "interpretation": (
            f"The model explains {model.rsquared * 100:.1f}% of variance in per-order profit. "
            f"Each 1-unit increase in discount rate is associated with a "
            f"${coefficients.get('discount', 0):.2f} change in profit, holding other factors constant. "
            f"Unit price has the strongest positive relationship with profit "
            f"(coef={coefficients.get('unit_price', 0):.2f})."
        ),
    }
    return result


def main() -> None:
    orders = load_orders()
    products = pd.read_csv(PROCESSED_DATA_DIR / "products_clean.csv")

    logger.info("Running statistical analysis suite...")

    results = {
        "confidence_interval_aov": confidence_interval_aov(orders),
        "weekend_vs_weekday_ttest": test_weekend_vs_weekday(orders),
        "category_margin_anova": anova_category_margin(orders, products),
        "discount_quantity_correlation": correlation_discount_quantity(orders),
        "profit_drivers_regression": regression_profit_drivers(orders),
    }

    out_path = REPORTS_DIR / "statistical_analysis_summary.json"
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)

    for name, res in results.items():
        logger.info("--- %s ---", name)
        logger.info(res.get("interpretation", ""))

    logger.info("Statistical analysis complete. Summary saved to %s", out_path)


if __name__ == "__main__":
    main()
