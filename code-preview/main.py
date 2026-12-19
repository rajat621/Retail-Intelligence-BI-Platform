"""
FastAPI backend for the AI-Powered BI & Sales Analytics Platform.

Exposes REST endpoints for KPIs, product/customer/region analytics, sales
forecasting, and the AI business assistant — so the analytics layer can be
consumed by the Streamlit app, a future web frontend, or third-party tools.

Run:
    uvicorn src.api.main:app --reload --port 8000

Docs:
    http://localhost:8000/docs  (auto-generated Swagger UI)
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from functools import lru_cache

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from src.config import PROCESSED_DATA_DIR
from src.logger import get_logger

logger = get_logger(__name__)


@lru_cache(maxsize=1)
def get_merged_data() -> pd.DataFrame:
    """Load and cache the merged orders/products/customers dataset once per process."""
    orders = pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv", parse_dates=["order_date"])
    products = pd.read_csv(PROCESSED_DATA_DIR / "products_clean.csv")
    customers = pd.read_csv(PROCESSED_DATA_DIR / "customers_clean.csv")
    merged = (
        orders
        .merge(products[["product_id", "product_name", "category", "sub_category"]], on="product_id")
        .merge(customers[["customer_id", "customer_type", "region", "country"]], on="customer_id")
    )
    return merged


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Warming data cache on startup...")
    get_merged_data()
    yield
    logger.info("Shutting down API.")


app = FastAPI(
    title="BI & Sales Analytics Platform API",
    description="REST API for sales, customer, product, and forecasting analytics.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "service": "BI & Sales Analytics Platform API"}


@app.get("/health", tags=["Health"])
def health():
    return {"status": "healthy"}


@app.get("/kpis", tags=["Analytics"])
def get_kpis():
    """Executive KPI summary."""
    df = get_merged_data()
    return {
        "total_orders": int(df["order_id"].nunique()),
        "total_customers": int(df["customer_id"].nunique()),
        "total_net_sales": round(float(df["net_sales"].sum()), 2),
        "total_profit": round(float(df["profit"].sum()), 2),
        "avg_order_value": round(float(df["net_sales"].mean()), 2),
        "avg_margin_pct": round(float(df["profit_margin_pct"].mean()), 2),
    }


@app.get("/products/top", tags=["Analytics"])
def top_products(limit: int = Query(10, ge=1, le=100), by: str = Query("profit", pattern="^(profit|net_sales|quantity)$")):
    """Top N products ranked by profit, net sales, or units sold."""
    df = get_merged_data()
    agg_col = "quantity" if by == "quantity" else by
    result = (
        df.groupby(["product_id", "product_name", "category"])[agg_col]
        .sum()
        .sort_values(ascending=False)
        .head(limit)
        .reset_index()
    )
    return result.to_dict(orient="records")


@app.get("/products/underperforming", tags=["Analytics"])
def underperforming_products(limit: int = Query(10, ge=1, le=100)):
    """Products with the lowest profit margins (candidates for review/discontinuation)."""
    df = get_merged_data()
    grouped = df.groupby(["product_id", "product_name", "category"]).agg(
        net_sales=("net_sales", "sum"), profit=("profit", "sum")
    ).reset_index()
    grouped["margin_pct"] = (grouped["profit"] / grouped["net_sales"].replace(0, pd.NA) * 100)
    result = grouped.dropna().sort_values("margin_pct").head(limit)
    return result.to_dict(orient="records")


@app.get("/customers/top", tags=["Analytics"])
def top_customers(limit: int = Query(10, ge=1, le=100)):
    """Top N customers by lifetime value."""
    df = get_merged_data()
    result = (
        df.groupby("customer_id")["net_sales"]
        .sum()
        .sort_values(ascending=False)
        .head(limit)
        .reset_index()
        .rename(columns={"net_sales": "lifetime_value"})
    )
    return result.to_dict(orient="records")


@app.get("/regions/performance", tags=["Analytics"])
def region_performance():
    """Net sales & profit rollup by region."""
    df = get_merged_data()
    result = df.groupby("region").agg(
        net_sales=("net_sales", "sum"), profit=("profit", "sum"), orders=("order_id", "nunique")
    ).reset_index().sort_values("net_sales", ascending=False)
    return result.to_dict(orient="records")


@app.get("/sales/monthly", tags=["Analytics"])
def monthly_sales():
    """Monthly net sales and profit trend."""
    df = get_merged_data()
    result = df.groupby("year_month").agg(
        net_sales=("net_sales", "sum"), profit=("profit", "sum")
    ).reset_index().sort_values("year_month")
    return result.to_dict(orient="records")


@app.get("/forecast", tags=["Forecast"])
def get_forecast():
    """Return the pre-computed 30-day forward sales forecast."""
    path = PROCESSED_DATA_DIR / "sales_forecast_next_30_days.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Forecast not found. Run src/forecast/sales_forecast.py first.")
    forecast = pd.read_csv(path)
    return forecast.to_dict(orient="records")


@app.get("/customers/segments", tags=["Machine Learning"])
def customer_segments():
    """Return K-Means customer segment summary."""
    path = PROCESSED_DATA_DIR / "customer_segments_kmeans.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Segments not found. Run src/models/customer_segmentation.py first.")
    segments = pd.read_csv(path)
    summary = segments.groupby("segment_label").agg(
        customers=("customer_id", "count"),
        avg_recency_days=("recency", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
    ).round(2).reset_index()
    return summary.to_dict(orient="records")


@app.post("/assistant/ask", tags=["AI Assistant"])
def ask_assistant(question: str = Query(..., description="Natural language business question")):
    """Route a natural-language question to the AI business assistant."""
    from src.ai_assistant.assistant import answer_business_question

    df = get_merged_data()
    try:
        answer = answer_business_question(question, orders_df=df, merged_df=df)
    except Exception as e:
        logger.warning("AI assistant unavailable (%s)", type(e).__name__)
        raise HTTPException(status_code=502, detail="AI provider unavailable or not configured.") from e
    return {"question": question, "answer": answer}
