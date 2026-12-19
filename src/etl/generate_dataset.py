"""
Synthetic dataset generator for the AI-Powered BI & Sales Analytics Platform.

Generates a realistic, relational retail/e-commerce dataset:
    customers, products, sales_reps, suppliers, warehouses, regions,
    orders (fact table, ~300k rows), returns, shipping

Data is intentionally seeded with real-world messiness (missing values,
duplicates, outliers, invalid dates, inconsistent category casing) so the
cleaning pipeline in src/etl/clean_data.py has genuine work to do.

Run:
    python -m src.etl.generate_dataset
"""
from __future__ import annotations

import random
import string
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from faker import Faker

from src.config import (
    DATE_END,
    DATE_START,
    N_CUSTOMERS,
    N_ORDERS,
    N_PRODUCTS,
    N_SALES_REPS,
    N_SUPPLIERS,
    N_WAREHOUSES,
    RANDOM_SEED,
    RAW_DATA_DIR,
)
from src.logger import get_logger

logger = get_logger(__name__)

fake = Faker()
Faker.seed(RANDOM_SEED)
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
REGIONS = {
    "North America": ["United States", "Canada", "Mexico"],
    "Europe": ["Germany", "United Kingdom", "France", "Italy", "Spain", "Netherlands"],
    "Asia Pacific": ["India", "China", "Japan", "Australia", "Singapore", "South Korea"],
    "Latin America": ["Brazil", "Argentina", "Chile", "Colombia"],
    "Middle East & Africa": ["UAE", "Saudi Arabia", "South Africa", "Egypt"],
}

CATEGORIES = {
    "Electronics": ["Smartphones", "Laptops", "Audio", "Cameras", "Wearables", "Accessories"],
    "Furniture": ["Chairs", "Desks", "Sofas", "Storage", "Tables", "Bookcases"],
    "Office Supplies": ["Paper", "Binders", "Art Supplies", "Labels", "Envelopes", "Fasteners"],
    "Apparel": ["Men", "Women", "Kids", "Footwear", "Accessories"],
    "Home & Kitchen": ["Cookware", "Appliances", "Decor", "Bedding", "Storage"],
    "Sports & Outdoors": ["Fitness", "Camping", "Cycling", "Team Sports"],
}

CUSTOMER_TYPES = ["Consumer", "Corporate", "Home Office", "Small Business"]
PAYMENT_METHODS = ["Credit Card", "Debit Card", "PayPal", "Net Banking", "UPI", "Wire Transfer", "Cash on Delivery"]
SHIP_MODES = ["Standard", "Express", "Same Day", "Economy"]
ORDER_STATUSES = ["Delivered", "Delivered", "Delivered", "Delivered", "Shipped", "Cancelled", "Returned"]
RETURN_REASONS = [
    "Defective Product", "Wrong Item Shipped", "Changed Mind", "Better Price Found",
    "Late Delivery", "Item Damaged in Transit", "Not as Described", "Size/Fit Issue",
]

# Category-inconsistency variants used to simulate dirty data
CASE_VARIANTS = lambda s: random.choice([s, s.upper(), s.lower(), s.title() + " "])  # noqa: E731


def _random_date(start: str, end: str) -> datetime:
    start_dt = datetime.strptime(start, "%Y-%m-%d")
    end_dt = datetime.strptime(end, "%Y-%m-%d")
    delta = (end_dt - start_dt).days
    return start_dt + timedelta(days=random.randint(0, delta))


def generate_regions_table() -> pd.DataFrame:
    rows = []
    region_id = 1
    for region, countries in REGIONS.items():
        for country in countries:
            rows.append({"region_id": region_id, "region": region, "country": country})
            region_id += 1
    return pd.DataFrame(rows)


def generate_warehouses(regions_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i in range(1, N_WAREHOUSES + 1):
        region_row = regions_df.sample(1, random_state=RANDOM_SEED + i).iloc[0]
        rows.append({
            "warehouse_id": i,
            "warehouse_name": f"{region_row['country']} Distribution Center {i}",
            "region": region_row["region"],
            "country": region_row["country"],
            "capacity_units": random.randint(20_000, 200_000),
        })
    return pd.DataFrame(rows)


def generate_suppliers() -> pd.DataFrame:
    rows = []
    for i in range(1, N_SUPPLIERS + 1):
        rows.append({
            "supplier_id": i,
            "supplier_name": fake.company(),
            "supplier_country": fake.country(),
            "reliability_score": round(np.random.beta(8, 2), 2),  # skewed toward reliable
            "lead_time_days": random.randint(2, 45),
        })
    return pd.DataFrame(rows)


def generate_sales_reps(regions_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i in range(1, N_SALES_REPS + 1):
        region = random.choice(list(REGIONS.keys()))
        rows.append({
            "rep_id": i,
            "rep_name": fake.name(),
            "region": region,
            "hire_date": _random_date("2015-01-01", DATE_START).date().isoformat(),
            "target_monthly_sales": random.choice([20_000, 30_000, 50_000, 75_000, 100_000]),
        })
    return pd.DataFrame(rows)


def generate_products() -> pd.DataFrame:
    rows = []
    for i in range(1, N_PRODUCTS + 1):
        category = random.choice(list(CATEGORIES.keys()))
        sub_category = random.choice(CATEGORIES[category])
        base_cost = round(np.random.lognormal(mean=3.2, sigma=1.1), 2)
        margin_pct = np.random.uniform(0.08, 0.55)
        list_price = round(base_cost * (1 + margin_pct), 2)

        # inject a small % of dirty category casing to simulate messy source systems
        cat_display = CASE_VARIANTS(category) if random.random() < 0.05 else category

        rows.append({
            "product_id": i,
            "product_name": f"{sub_category} {fake.word().capitalize()} {random.choice(['Pro', 'Plus', 'Lite', 'Max', 'Standard', ''])}".strip(),
            "category": cat_display,
            "sub_category": sub_category,
            "unit_cost": base_cost,
            "list_price": list_price,
            "supplier_id": random.randint(1, N_SUPPLIERS),
            "reorder_level": random.randint(10, 200),
            "discontinued": np.random.choice([0, 1], p=[0.93, 0.07]),
        })
    return pd.DataFrame(rows)


def generate_customers(regions_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i in range(1, N_CUSTOMERS + 1):
        region_row = regions_df.sample(1, random_state=i).iloc[0]
        signup_date = _random_date("2018-01-01", DATE_END)
        # ~2% missing email, ~1% missing customer_type to simulate real CRM gaps
        email = fake.email() if random.random() > 0.02 else None
        cust_type = random.choice(CUSTOMER_TYPES) if random.random() > 0.01 else None

        rows.append({
            "customer_id": i,
            "customer_name": fake.name(),
            "email": email,
            "customer_type": cust_type,
            "region": region_row["region"],
            "country": region_row["country"],
            "city": fake.city(),
            "signup_date": signup_date.date().isoformat(),
        })
    return pd.DataFrame(rows)


def generate_orders(
    customers_df: pd.DataFrame,
    products_df: pd.DataFrame,
    reps_df: pd.DataFrame,
    warehouses_df: pd.DataFrame,
) -> pd.DataFrame:
    logger.info("Generating %s order line items...", f"{N_ORDERS:,}")

    customer_ids = customers_df["customer_id"].to_numpy()
    product_records = products_df.set_index("product_id")
    product_ids = product_records.index.to_numpy()
    rep_ids = reps_df["rep_id"].to_numpy()
    warehouse_ids = warehouses_df["warehouse_id"].to_numpy()

    # Give some customers much higher purchase frequency (Pareto-like distribution)
    customer_weights = np.random.pareto(a=1.5, size=len(customer_ids)) + 0.1
    customer_weights /= customer_weights.sum()

    # Some products sell far more than others (best-sellers)
    product_weights = np.random.pareto(a=1.2, size=len(product_ids)) + 0.05
    product_weights /= product_weights.sum()

    order_ids = np.arange(1, N_ORDERS + 1)
    sampled_customers = np.random.choice(customer_ids, size=N_ORDERS, p=customer_weights)
    sampled_products = np.random.choice(product_ids, size=N_ORDERS, p=product_weights)
    sampled_reps = np.random.choice(rep_ids, size=N_ORDERS)
    sampled_warehouses = np.random.choice(warehouse_ids, size=N_ORDERS)

    quantities = np.random.choice([1, 1, 1, 2, 2, 3, 4, 5, 6, 10], size=N_ORDERS)
    discounts = np.round(np.random.choice(
        [0, 0, 0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4],
        size=N_ORDERS,
    ), 2)

    unit_prices = product_records.loc[sampled_products, "list_price"].to_numpy()
    unit_costs = product_records.loc[sampled_products, "unit_cost"].to_numpy()

    # Seasonality: bias order dates toward Nov-Dec (holiday season) and mid-year sales
    order_dates = []
    start_dt = datetime.strptime(DATE_START, "%Y-%m-%d")
    end_dt = datetime.strptime(DATE_END, "%Y-%m-%d")
    total_days = (end_dt - start_dt).days
    for _ in range(N_ORDERS):
        day_offset = int(np.clip(np.random.normal(loc=total_days * 0.55, scale=total_days * 0.28), 0, total_days))
        d = start_dt + timedelta(days=day_offset)
        # push extra weight into Nov/Dec via occasional resampling
        if random.random() < 0.15:
            year = d.year
            d = min(end_dt, datetime(year, random.choice([11, 12]), random.randint(1, 28)))
        order_dates.append(d)

    df = pd.DataFrame({
        "order_id": order_ids,
        "order_date": order_dates,
        "customer_id": sampled_customers,
        "product_id": sampled_products,
        "rep_id": sampled_reps,
        "warehouse_id": sampled_warehouses,
        "quantity": quantities,
        "unit_price": unit_prices,
        "unit_cost": unit_costs,
        "discount": discounts,
    })

    df["gross_sales"] = (df["quantity"] * df["unit_price"]).round(2)
    df["discount_amount"] = (df["gross_sales"] * df["discount"]).round(2)
    df["net_sales"] = (df["gross_sales"] - df["discount_amount"]).round(2)
    df["total_cost"] = (df["quantity"] * df["unit_cost"]).round(2)
    df["profit"] = (df["net_sales"] - df["total_cost"]).round(2)
    df["shipping_cost"] = np.round(np.random.gamma(shape=2.0, scale=4.5, size=N_ORDERS), 2)
    df["payment_method"] = np.random.choice(PAYMENT_METHODS, size=N_ORDERS)
    df["ship_mode"] = np.random.choice(SHIP_MODES, size=N_ORDERS, p=[0.55, 0.25, 0.08, 0.12])
    df["order_status"] = np.random.choice(ORDER_STATUSES, size=N_ORDERS)

    # --- Inject realistic data-quality issues -------------------------------
    n = len(df)

    # 1. Missing values (~1.5% in a few columns)
    for col in ["shipping_cost", "payment_method", "discount"]:
        miss_idx = np.random.choice(n, size=int(n * 0.015), replace=False)
        df.loc[miss_idx, col] = np.nan

    # 2. Duplicate rows (~0.4%) - simulate double-submitted orders
    dup_idx = np.random.choice(n, size=int(n * 0.004), replace=False)
    dup_rows = df.loc[dup_idx].copy()
    df = pd.concat([df, dup_rows], ignore_index=True)

    # 3. Outliers in quantity / profit (~0.2%) - fat-finger data entry
    outlier_idx = np.random.choice(len(df), size=int(len(df) * 0.002), replace=False)
    df.loc[outlier_idx, "quantity"] = df.loc[outlier_idx, "quantity"] * random.randint(50, 200)
    df.loc[outlier_idx, "gross_sales"] = df.loc[outlier_idx, "quantity"] * df.loc[outlier_idx, "unit_price"]

    # 4. Invalid / future dates (~0.1%)
    bad_date_idx = np.random.choice(len(df), size=int(len(df) * 0.001), replace=False)
    df.loc[bad_date_idx, "order_date"] = datetime(2099, 1, 1)

    # 5. Negative net_sales from bad discount entry (~0.05%)
    bad_discount_idx = np.random.choice(len(df), size=int(len(df) * 0.0005), replace=False)
    df.loc[bad_discount_idx, "discount"] = 1.4  # >100% discount, invalid

    df["order_date"] = pd.to_datetime(df["order_date"]).dt.date.astype(str)
    df["order_id"] = range(1, len(df) + 1)  # re-sequence after adding duplicates on purpose (dup order_ids kept below)
    # Keep some duplicate order_ids intentionally to represent the "double submit" bug realistically
    df.loc[df.index >= N_ORDERS, "order_id"] = dup_rows["order_id"].to_numpy()

    logger.info("Generated %s order line items (including injected data-quality issues).", f"{len(df):,}")
    return df


def generate_returns(orders_df: pd.DataFrame) -> pd.DataFrame:
    returned = orders_df[orders_df["order_status"] == "Returned"].copy()
    returned = returned.sample(frac=1.0, random_state=RANDOM_SEED)
    rows = []
    for i, (_, order) in enumerate(returned.iterrows(), start=1):
        rows.append({
            "return_id": i,
            "order_id": order["order_id"],
            "product_id": order["product_id"],
            "return_date": order["order_date"],
            "return_reason": random.choice(RETURN_REASONS),
            "refund_amount": order["net_sales"],
        })
    return pd.DataFrame(rows)


def generate_shipping(orders_df: pd.DataFrame, warehouses_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i, (_, order) in enumerate(orders_df.iterrows(), start=1):
        ship_delay = {
            "Same Day": 0, "Express": random.randint(1, 2),
            "Standard": random.randint(3, 6), "Economy": random.randint(5, 12),
        }.get(order["ship_mode"], 5)
        rows.append({
            "shipping_id": i,
            "order_id": order["order_id"],
            "warehouse_id": order["warehouse_id"],
            "ship_mode": order["ship_mode"],
            "transit_days": ship_delay,
            "carrier": random.choice(["FedEx", "UPS", "DHL", "USPS", "BlueDart", "Local Courier"]),
        })
        if i >= 60_000:  # cap shipping detail table size (mirrors real partial tracking coverage)
            break
    return pd.DataFrame(rows)


def main() -> None:
    logger.info("Starting synthetic dataset generation...")

    regions_df = generate_regions_table()
    warehouses_df = generate_warehouses(regions_df)
    suppliers_df = generate_suppliers()
    reps_df = generate_sales_reps(regions_df)
    products_df = generate_products()
    customers_df = generate_customers(regions_df)
    orders_df = generate_orders(customers_df, products_df, reps_df, warehouses_df)
    returns_df = generate_returns(orders_df)
    shipping_df = generate_shipping(orders_df, warehouses_df)

    tables = {
        "regions": regions_df,
        "warehouses": warehouses_df,
        "suppliers": suppliers_df,
        "sales_reps": reps_df,
        "products": products_df,
        "customers": customers_df,
        "orders": orders_df,
        "returns": returns_df,
        "shipping": shipping_df,
    }

    for name, df in tables.items():
        out_path = RAW_DATA_DIR / f"{name}.csv"
        df.to_csv(out_path, index=False)
        logger.info("Saved %-12s -> %s (%s rows, %s cols)", name, out_path, f"{len(df):,}", df.shape[1])

    logger.info("Dataset generation complete. Files written to %s", RAW_DATA_DIR)


if __name__ == "__main__":
    main()
