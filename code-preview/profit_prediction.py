"""
Profit prediction at the order-line grain: given order characteristics
(product, discount, quantity, customer type, region, etc.), predict profit.

Compares Linear Regression, Random Forest, and XGBoost using k-fold cross
validation, tunes the winning model with RandomizedSearchCV, and explains
its predictions with SHAP.

Run:
    python -m src.models.profit_prediction
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import KFold, RandomizedSearchCV, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from src.config import FIGURES_DIR, MODELS_DIR, PROCESSED_DATA_DIR
from src.logger import get_logger

logger = get_logger(__name__)

import joblib

NUMERIC_FEATURES = ["quantity", "unit_price", "unit_cost", "discount", "shipping_cost"]
CATEGORICAL_FEATURES = ["category", "customer_type", "region", "ship_mode", "payment_method"]
TARGET = "profit"


def load_training_data() -> pd.DataFrame:
    orders = pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv")
    products = pd.read_csv(PROCESSED_DATA_DIR / "products_clean.csv")
    customers = pd.read_csv(PROCESSED_DATA_DIR / "customers_clean.csv")

    df = orders.merge(products[["product_id", "category"]], on="product_id")
    df = df.merge(customers[["customer_id", "customer_type", "region"]], on="customer_id")
    df = df.dropna(subset=NUMERIC_FEATURES + CATEGORICAL_FEATURES + [TARGET])

    # Sample down for tractable cross-validation / hyperparameter search time while
    # keeping a statistically solid sample size for this feature set.
    if len(df) > 20_000:
        df = df.sample(20_000, random_state=42).reset_index(drop=True)

    return df


def build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer([
        ("num", StandardScaler(), NUMERIC_FEATURES),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
    ])


def compare_models(X_train, y_train) -> pd.DataFrame:
    """3-fold cross-validated comparison of three regression algorithms."""
    preprocessor = build_preprocessor()
    candidates = {
        "LinearRegression": LinearRegression(),
        "RandomForest": RandomForestRegressor(n_estimators=80, max_depth=8, random_state=42, n_jobs=-1),
        "XGBoost": XGBRegressor(n_estimators=120, max_depth=6, learning_rate=0.05, random_state=42, n_jobs=-1),
    }

    from sklearn.model_selection import cross_validate

    kfold = KFold(n_splits=3, shuffle=True, random_state=42)
    results = []
    for name, model in candidates.items():
        pipe = Pipeline([("preprocessor", preprocessor), ("model", model)])
        cv_results = cross_validate(
            pipe, X_train, y_train, cv=kfold,
            scoring=["r2", "neg_mean_absolute_error"], n_jobs=-1,
        )
        r2_scores = cv_results["test_r2"]
        mae_scores = -cv_results["test_neg_mean_absolute_error"]
        results.append({
            "model": name,
            "mean_r2": round(float(r2_scores.mean()), 4),
            "std_r2": round(float(r2_scores.std()), 4),
            "mean_mae": round(float(mae_scores.mean()), 2),
        })
        logger.info("%-16s R2=%.4f (+/-%.4f)  MAE=$%.2f", name, r2_scores.mean(), r2_scores.std(), mae_scores.mean())

    return pd.DataFrame(results).sort_values("mean_r2", ascending=False)


def tune_best_model(X_train, y_train) -> Pipeline:
    """RandomizedSearchCV hyperparameter tuning on the XGBoost model (typically the winner)."""
    preprocessor = build_preprocessor()
    pipe = Pipeline([("preprocessor", preprocessor), ("model", XGBRegressor(random_state=42))])

    param_distributions = {
        "model__n_estimators": [150, 250, 350],
        "model__max_depth": [4, 5, 6, 7],
        "model__learning_rate": [0.03, 0.05, 0.1],
        "model__subsample": [0.7, 0.8, 0.9],
        "model__colsample_bytree": [0.7, 0.8, 0.9],
    }

    search = RandomizedSearchCV(
        pipe, param_distributions, n_iter=5, cv=3, scoring="r2",
        random_state=42, n_jobs=-1, verbose=0,
    )
    search.fit(X_train, y_train)

    logger.info("Best hyperparameters: %s", search.best_params_)
    logger.info("Best CV R2: %.4f", search.best_score_)

    return search.best_estimator_


def evaluate_and_explain(model: Pipeline, X_test, y_test) -> dict:
    preds = model.predict(X_test)
    metrics = {
        "r2_score": round(float(r2_score(y_test, preds)), 4),
        "mae": round(float(mean_absolute_error(y_test, preds)), 2),
    }
    logger.info("Test set performance: R2=%.4f, MAE=$%.2f", metrics["r2_score"], metrics["mae"])

    # Actual vs predicted scatter
    plt.figure(figsize=(8, 8))
    sample_idx = np.random.choice(len(y_test), min(3000, len(y_test)), replace=False)
    plt.scatter(y_test.values[sample_idx], preds[sample_idx], alpha=0.3, s=12, color="#2E5EAA")
    lims = [min(y_test.min(), preds.min()), max(y_test.max(), preds.max())]
    plt.plot(lims, lims, "r--", linewidth=1.5, label="Perfect prediction")
    plt.xlabel("Actual Profit ($)")
    plt.ylabel("Predicted Profit ($)")
    plt.title(f"Profit Prediction: Actual vs. Predicted (R²={metrics['r2_score']})", fontweight="bold")
    plt.legend()
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "12_profit_prediction_actual_vs_predicted.png")
    plt.close()
    logger.info("Saved 12_profit_prediction_actual_vs_predicted.png")

    return metrics


def explain_with_shap(model: Pipeline, X_sample: pd.DataFrame) -> None:
    """SHAP summary plot to explain what drives the model's profit predictions."""
    preprocessor = model.named_steps["preprocessor"]
    xgb_model = model.named_steps["model"]

    X_transformed = preprocessor.transform(X_sample)
    if hasattr(X_transformed, "toarray"):
        X_transformed = X_transformed.toarray()

    feature_names = (
        NUMERIC_FEATURES +
        list(preprocessor.named_transformers_["cat"].get_feature_names_out(CATEGORICAL_FEATURES))
    )

    explainer = shap.TreeExplainer(xgb_model)
    shap_values = explainer.shap_values(X_transformed)

    plt.figure()
    shap.summary_plot(shap_values, X_transformed, feature_names=feature_names, show=False, max_display=12)
    plt.title("SHAP Feature Importance — Profit Prediction Model", fontweight="bold")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "13_shap_summary.png")
    plt.close()
    logger.info("Saved 13_shap_summary.png")


def main() -> None:
    df = load_training_data()
    X = df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y = df[TARGET]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    logger.info("Comparing candidate models via 3-fold cross-validation...")
    comparison = compare_models(X_train, y_train)
    logger.info("Model comparison results:\n%s", comparison.to_string(index=False))

    logger.info("Tuning best model (XGBoost) via RandomizedSearchCV...")
    best_model = tune_best_model(X_train, y_train)

    metrics = evaluate_and_explain(best_model, X_test, y_test)

    logger.info("Generating SHAP explainability plot on a sample of test data...")
    sample = X_test.sample(min(1000, len(X_test)), random_state=42)
    explain_with_shap(best_model, sample)

    joblib.dump(best_model, MODELS_DIR / "xgboost_profit_prediction.joblib")

    with open(FIGURES_DIR.parent / "profit_model_summary.json", "w") as f:
        json.dump({
            "model_comparison": comparison.to_dict(orient="records"),
            "final_test_metrics": metrics,
        }, f, indent=2)

    logger.info("Profit prediction pipeline complete.")


if __name__ == "__main__":
    main()
