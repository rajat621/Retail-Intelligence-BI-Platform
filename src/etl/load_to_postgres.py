"""
Load cleaned CSV tables from data/processed/ into PostgreSQL.

Assumes 01_schema.sql has already been applied. Uses SQLAlchemy + pandas
to_sql for portability (works the same on any machine with a reachable
Postgres instance, no CLI dependency).

Run:
    python -m src.etl.load_to_postgres
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import create_engine, text

from src.config import DATABASE_URL, PROCESSED_DATA_DIR
from src.logger import get_logger

logger = get_logger(__name__)

# Load order matters due to FK constraints: dimensions before facts.
LOAD_ORDER = [
    ("regions", "regions_clean.csv"),
    ("warehouses", "warehouses_clean.csv"),
    ("suppliers", "suppliers_clean.csv"),
    ("sales_reps", "sales_reps_clean.csv"),
    ("products", "products_clean.csv"),
    ("customers", "customers_clean.csv"),
    ("orders", "orders_clean.csv"),
    ("returns", "returns_clean.csv"),
    ("shipping", "shipping_clean.csv"),
]

ORDERS_COLUMNS = [
    "order_id", "order_date", "customer_id", "product_id", "rep_id", "warehouse_id",
    "quantity", "unit_price", "unit_cost", "discount", "gross_sales", "discount_amount",
    "net_sales", "total_cost", "profit", "profit_margin_pct", "shipping_cost",
    "payment_method", "ship_mode", "order_status", "order_year", "order_month",
    "order_quarter", "order_day_of_week", "order_week", "is_weekend",
    "is_holiday_season", "year_month",
]


def main() -> None:
    engine = create_engine(DATABASE_URL)

    with engine.begin() as conn:
        # Truncate in reverse dependency order for idempotent re-runs
        for table, _ in reversed(LOAD_ORDER):
            conn.execute(text(f"TRUNCATE TABLE {table} RESTART IDENTITY CASCADE"))
        logger.info("Truncated all tables for a clean load.")

    for table, filename in LOAD_ORDER:
        path = PROCESSED_DATA_DIR / filename
        df = pd.read_csv(path)

        if table == "orders":
            df = df[ORDERS_COLUMNS]
            for bool_col in ("is_weekend", "is_holiday_season"):
                df[bool_col] = df[bool_col].astype(bool)

        if table == "products":
            df["discontinued"] = df["discontinued"].astype(bool)

        df.to_sql(table, engine, if_exists="append", index=False, method="multi", chunksize=5000)
        logger.info("Loaded %-12s -> %s rows", table, f"{len(df):,}")

    logger.info("All tables loaded into PostgreSQL successfully.")


if __name__ == "__main__":
    main()
