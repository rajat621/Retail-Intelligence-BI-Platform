"""
Sales forecasting: predicts future daily net sales using engineered
time-series features + XGBoost, with train/test split respecting temporal
order (no shuffling — this is a time series, not i.i.d. data).

The holdout provides a one-step evaluation using observed lag values; the
30-day forecast is recursive, using its own predictions after the final observation.

Run:
    python -m src.forecast.sales_forecast
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, mean_squared_error
from xgboost import XGBRegressor

from src.config import FIGURES_DIR, MODELS_DIR, PROCESSED_DATA_DIR
from src.logger import get_logger

logger = get_logger(__name__)

import joblib


def build_daily_series(orders: pd.DataFrame) -> pd.DataFrame:
    orders = orders.copy()
    orders["order_date"] = pd.to_datetime(orders["order_date"])
    daily = orders.groupby("order_date").agg(net_sales=("net_sales", "sum")).reset_index()

    # Fill missing calendar days with 0 sales so lag/rolling features are well-defined
    full_range = pd.date_range(daily["order_date"].min(), daily["order_date"].max(), freq="D")
    daily = daily.set_index("order_date").reindex(full_range, fill_value=0).rename_axis("order_date").reset_index()
    return daily


def engineer_time_features(daily: pd.DataFrame) -> pd.DataFrame:
    df = daily.copy()
    df["day_of_week"] = df["order_date"].dt.dayofweek
    df["day_of_month"] = df["order_date"].dt.day
    df["month"] = df["order_date"].dt.month
    df["quarter"] = df["order_date"].dt.quarter
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["is_holiday_season"] = df["month"].isin([11, 12]).astype(int)

    for lag in (1, 7, 14, 30):
        df[f"lag_{lag}"] = df["net_sales"].shift(lag)

    for window in (7, 30):
        df[f"rolling_mean_{window}"] = df["net_sales"].shift(1).rolling(window).mean()
        df[f"rolling_std_{window}"] = df["net_sales"].shift(1).rolling(window).std()

    df = df.dropna().reset_index(drop=True)
    return df


def train_xgboost_forecast(df: pd.DataFrame, test_days: int = 60):
    feature_cols = [c for c in df.columns if c not in ("order_date", "net_sales")]

    train = df.iloc[:-test_days]
    test = df.iloc[-test_days:]

    X_train, y_train = train[feature_cols], train["net_sales"]
    X_test, y_test = test[feature_cols], test["net_sales"]

    model = XGBRegressor(
        n_estimators=400, max_depth=5, learning_rate=0.03,
        subsample=0.8, colsample_bytree=0.8, random_state=42,
    )
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    preds = np.clip(preds, a_min=0, a_max=None)  # sales can't be negative

    metrics = {
        "mae": round(float(mean_absolute_error(y_test, preds)), 2),
        "rmse": round(float(np.sqrt(mean_squared_error(y_test, preds))), 2),
        "mape": round(float(mean_absolute_percentage_error(y_test.clip(lower=1), preds.clip(min=1)) * 100), 2),
    }

    return model, feature_cols, test, preds, metrics


def plot_forecast(test: pd.DataFrame, preds: np.ndarray, metrics: dict) -> None:
    plt.figure(figsize=(14, 6))
    plt.plot(test["order_date"], test["net_sales"], label="Actual", color="#2E5EAA", marker="o", markersize=3)
    plt.plot(test["order_date"], preds, label="Forecast (XGBoost)", color="#D65F5F", marker="s", markersize=3)
    plt.title(f"Sales Forecast vs. Actual — Last {len(test)} Days "
              f"(MAPE: {metrics['mape']}%)", fontweight="bold")
    plt.xlabel("Date")
    plt.ylabel("Net Sales ($)")
    plt.xticks(rotation=45)
    plt.legend()
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "10_sales_forecast.png")
    plt.close()
    logger.info("Saved 10_sales_forecast.png")


def plot_feature_importance(model, feature_cols: list[str]) -> None:
    importance = pd.Series(model.feature_importances_, index=feature_cols).sort_values(ascending=True)

    plt.figure(figsize=(9, 8))
    importance.plot(kind="barh", color="#4C72B0")
    plt.title("XGBoost Feature Importance — Sales Forecast Model", fontweight="bold")
    plt.xlabel("Importance")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "11_forecast_feature_importance.png")
    plt.close()
    logger.info("Saved 11_forecast_feature_importance.png")


def forecast_future(model, df: pd.DataFrame, feature_cols: list[str], horizon_days: int = 30) -> pd.DataFrame:
    """Iteratively forecast `horizon_days` beyond the end of the historical series,
    recomputing lag/rolling features at each step (walk-forward forecasting)."""
    history = df[["order_date", "net_sales"]].copy()
    future_rows = []

    for _ in range(horizon_days):
        next_date = history["order_date"].max() + pd.Timedelta(days=1)
        row = {"order_date": next_date}
        row["day_of_week"] = next_date.dayofweek
        row["day_of_month"] = next_date.day
        row["month"] = next_date.month
        row["quarter"] = next_date.quarter
        row["is_weekend"] = int(next_date.dayofweek >= 5)
        row["is_holiday_season"] = int(next_date.month in (11, 12))

        for lag in (1, 7, 14, 30):
            row[f"lag_{lag}"] = history["net_sales"].iloc[-lag] if len(history) >= lag else history["net_sales"].mean()

        for window in (7, 30):
            recent = history["net_sales"].iloc[-window:]
            row[f"rolling_mean_{window}"] = recent.mean()
            row[f"rolling_std_{window}"] = recent.std() if len(recent) > 1 else 0.0

        X_next = pd.DataFrame([row])[feature_cols]
        pred = max(0.0, float(model.predict(X_next)[0]))
        row["net_sales"] = pred

        future_rows.append(row)
        history = pd.concat([history, pd.DataFrame([{"order_date": next_date, "net_sales": pred}])], ignore_index=True)

    return pd.DataFrame(future_rows)[["order_date", "net_sales"]]


def main() -> None:
    orders = pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv")
    daily = build_daily_series(orders)
    featured = engineer_time_features(daily)

    logger.info("Training XGBoost sales forecasting model on %s days of history...", len(featured))
    model, feature_cols, test, preds, metrics = train_xgboost_forecast(featured)
    logger.info("Forecast accuracy: MAE=$%.2f, RMSE=$%.2f, MAPE=%.2f%%",
                metrics["mae"], metrics["rmse"], metrics["mape"])

    plot_forecast(test, preds, metrics)
    plot_feature_importance(model, feature_cols)

    future = forecast_future(model, featured, feature_cols, horizon_days=30)
    future.to_csv(PROCESSED_DATA_DIR / "sales_forecast_next_30_days.csv", index=False)

    joblib.dump(model, MODELS_DIR / "xgboost_sales_forecast.joblib")

    with open(FIGURES_DIR.parent / "forecast_metrics.json", "w") as f:
        json.dump({"metrics": metrics, "next_30_day_total_forecast": round(float(future["net_sales"].sum()), 2)}, f, indent=2)

    logger.info("30-day forward forecast total: $%.2f", future["net_sales"].sum())
    logger.info("Sales forecasting complete.")


if __name__ == "__main__":
    main()
