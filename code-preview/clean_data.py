"""
Modular data cleaning & validation pipeline.

Each cleaning concern (missing values, duplicates, outliers, invalid dates,
category normalization, feature engineering) is implemented as an isolated,
testable function operating on a DataFrame. `run_pipeline()` chains them in
order and writes validated, analysis-ready tables to data/processed/.

Run:
    python -m src.etl.clean_data
"""
from __future__ import annotations

import pandas as pd
import numpy as np

from src.config import PROCESSED_DATA_DIR, RAW_DATA_DIR
from src.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Individual cleaning steps (pure functions -> easy to unit test)
# ---------------------------------------------------------------------------

def drop_duplicates(df: pd.DataFrame, subset: list[str] | None = None, name: str = "") -> pd.DataFrame:
    before = len(df)
    df = df.drop_duplicates(subset=subset)
    removed = before - len(df)
    if removed:
        logger.info("[%s] Removed %s duplicate rows", name, f"{removed:,}")
    return df


def handle_missing_values(df: pd.DataFrame, name: str = "") -> pd.DataFrame:
    """Impute or flag missing values using column-appropriate strategies."""
    df = df.copy()
    missing_before = df.isna().sum().sum()

    if "discount" in df.columns:
        df["discount"] = df["discount"].fillna(0.0)

    if "shipping_cost" in df.columns:
        median_ship = df["shipping_cost"].median()
        df["shipping_cost"] = df["shipping_cost"].fillna(median_ship)

    if "payment_method" in df.columns:
        df["payment_method"] = df["payment_method"].fillna("Unknown")

    if "customer_type" in df.columns:
        df["customer_type"] = df["customer_type"].fillna("Consumer")

    if "email" in df.columns:
        df["email"] = df["email"].fillna("not_provided@unknown.com")

    missing_after = df.isna().sum().sum()
    logger.info("[%s] Missing values: %s -> %s", name, f"{missing_before:,}", f"{missing_after:,}")
    return df


def remove_invalid_dates(df: pd.DataFrame, date_col: str = "order_date", name: str = "") -> pd.DataFrame:
    """Drop rows with dates outside a sane historical/future window."""
    if date_col not in df.columns:
        return df
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    today = pd.Timestamp.today()
    valid_mask = (df[date_col] >= "2015-01-01") & (df[date_col] <= today)
    invalid_count = (~valid_mask).sum()
    if invalid_count:
        logger.info("[%s] Dropping %s rows with invalid/future dates", name, f"{invalid_count:,}")
    return df.loc[valid_mask].copy()


def cap_outliers_iqr(df: pd.DataFrame, columns: list[str], name: str = "", factor: float = 3.0) -> pd.DataFrame:
    """Cap extreme outliers using the IQR method (winsorization) rather than dropping,
    to preserve row-level referential integrity across fact/dim tables."""
    df = df.copy()
    for col in columns:
        if col not in df.columns:
            continue
        q1, q3 = df[col].quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - factor * iqr, q3 + factor * iqr
        n_capped = ((df[col] < lower) | (df[col] > upper)).sum()
        df[col] = df[col].clip(lower=lower, upper=upper)
        if n_capped:
            logger.info("[%s] Capped %s outliers in '%s' to [%.2f, %.2f]", name, f"{n_capped:,}", col, lower, upper)
    return df


def fix_invalid_discounts(df: pd.DataFrame, name: str = "") -> pd.DataFrame:
    """Discounts must be within [0, 0.9]. Anything outside is a data-entry error."""
    if "discount" not in df.columns:
        return df
    df = df.copy()
    bad_mask = (df["discount"] < 0) | (df["discount"] > 0.9)
    n_bad = bad_mask.sum()
    if n_bad:
        logger.info("[%s] Fixing %s invalid discount values (>90%% or negative)", name, f"{n_bad:,}")
    valid = df.loc[~bad_mask, "discount"].dropna()
    df.loc[bad_mask, "discount"] = valid.median() if not valid.empty else 0.0
    return df


def normalize_categories(df: pd.DataFrame, col: str, name: str = "") -> pd.DataFrame:
    """Standardize inconsistent casing/whitespace in categorical text columns."""
    if col not in df.columns:
        return df
    df = df.copy()
    before_unique = df[col].nunique()
    df[col] = df[col].astype(str).str.strip().str.title()
    after_unique = df[col].nunique()
    if before_unique != after_unique:
        logger.info("[%s] Normalized '%s': %s -> %s unique values", name, col, before_unique, after_unique)
    return df


def recompute_financials(df: pd.DataFrame) -> pd.DataFrame:
    """Recompute derived financial fields after cleaning to guarantee consistency
    (e.g. after outlier-capping quantity, gross/net sales & profit must be recalculated)."""
    df = df.copy()
    df["gross_sales"] = (df["quantity"] * df["unit_price"]).round(2)
    df["discount_amount"] = (df["gross_sales"] * df["discount"]).round(2)
    df["net_sales"] = (df["gross_sales"] - df["discount_amount"]).round(2)
    df["total_cost"] = (df["quantity"] * df["unit_cost"]).round(2)
    df["profit"] = (df["net_sales"] - df["total_cost"]).round(2)
    df["profit_margin_pct"] = np.where(
        df["net_sales"] > 0, (df["profit"] / df["net_sales"] * 100).round(2), 0.0
    )
    return df


def engineer_order_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add calendar and business features used throughout analytics/ML."""
    df = df.copy()
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["order_year"] = df["order_date"].dt.year
    df["order_month"] = df["order_date"].dt.month
    df["order_quarter"] = df["order_date"].dt.quarter
    df["order_day_of_week"] = df["order_date"].dt.day_name()
    df["order_week"] = df["order_date"].dt.isocalendar().week.astype(int)
    df["is_weekend"] = df["order_date"].dt.dayofweek.isin([5, 6])
    df["is_holiday_season"] = df["order_month"].isin([11, 12])
    df["year_month"] = df["order_date"].dt.to_period("M").astype(str)
    return df


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_referential_integrity(orders: pd.DataFrame, customers: pd.DataFrame, products: pd.DataFrame) -> None:
    orphan_customers = ~orders["customer_id"].isin(customers["customer_id"])
    orphan_products = ~orders["product_id"].isin(products["product_id"])
    if orphan_customers.any():
        logger.warning("Found %s orders with unknown customer_id - dropping.", orphan_customers.sum())
    if orphan_products.any():
        logger.warning("Found %s orders with unknown product_id - dropping.", orphan_products.sum())


# ---------------------------------------------------------------------------
# Pipeline orchestration
# ---------------------------------------------------------------------------

def run_pipeline() -> dict[str, pd.DataFrame]:
    logger.info("Loading raw tables...")
    customers = pd.read_csv(RAW_DATA_DIR / "customers.csv")
    products = pd.read_csv(RAW_DATA_DIR / "products.csv")
    orders = pd.read_csv(RAW_DATA_DIR / "orders.csv")
    regions = pd.read_csv(RAW_DATA_DIR / "regions.csv")
    warehouses = pd.read_csv(RAW_DATA_DIR / "warehouses.csv")
    suppliers = pd.read_csv(RAW_DATA_DIR / "suppliers.csv")
    sales_reps = pd.read_csv(RAW_DATA_DIR / "sales_reps.csv")
    returns = pd.read_csv(RAW_DATA_DIR / "returns.csv")
    shipping = pd.read_csv(RAW_DATA_DIR / "shipping.csv")

    # --- Products -----------------------------------------------------------
    products = drop_duplicates(products, subset=["product_id"], name="products")
    products = normalize_categories(products, "category", name="products")

    # --- Customers ------------------------------------------------------------
    customers = drop_duplicates(customers, subset=["customer_id"], name="customers")
    customers = handle_missing_values(customers, name="customers")

    # --- Orders (the core fact table) ---------------------------------------
    orders = drop_duplicates(orders, subset=["order_id"], name="orders")  # synthetic generator uses one line per order ID
    orders = handle_missing_values(orders, name="orders")
    orders = remove_invalid_dates(orders, name="orders")
    orders = fix_invalid_discounts(orders, name="orders")
    # Cap raw inputs (quantity, shipping_cost) BEFORE recomputing financials so
    # derived fields (gross_sales, profit, etc.) are always internally consistent.
    orders = cap_outliers_iqr(orders, ["quantity", "shipping_cost"], name="orders")
    orders["quantity"] = orders["quantity"].clip(lower=1).round().astype(int)
    orders = recompute_financials(orders)
    # Keep derived totals consistent: never cap gross_sales, net_sales or profit independently.
    orders = engineer_order_features(orders)

    validate_referential_integrity(orders, customers, products)
    orders = orders[orders["customer_id"].isin(customers["customer_id"])]
    orders = orders[orders["product_id"].isin(products["product_id"])]

    # --- Returns / Shipping --------------------------------------------------
    returns = drop_duplicates(returns, subset=["return_id"], name="returns")
    shipping = drop_duplicates(shipping, subset=["shipping_id"], name="shipping")
    returns = returns[returns["order_id"].isin(orders["order_id"])].copy()
    shipping = shipping[shipping["order_id"].isin(orders["order_id"])].copy()
    returns = remove_invalid_dates(returns, date_col="return_date", name="returns")
    # Keep the simulated refund amount aligned with cleaned order net sales.
    returns["refund_amount"] = returns["order_id"].map(orders.set_index("order_id")["net_sales"])

    tables = {
        "customers": customers,
        "products": products,
        "orders": orders,
        "regions": regions,
        "warehouses": warehouses,
        "suppliers": suppliers,
        "sales_reps": sales_reps,
        "returns": returns,
        "shipping": shipping,
    }

    for name, df in tables.items():
        out_path = PROCESSED_DATA_DIR / f"{name}_clean.csv"
        df.to_csv(out_path, index=False)
        logger.info("Saved cleaned %-12s -> %s (%s rows)", name, out_path, f"{len(df):,}")

    logger.info("Cleaning pipeline complete.")
    return tables


if __name__ == "__main__":
    run_pipeline()
