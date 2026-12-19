"""
Customer segmentation via K-Means clustering on RFM (Recency, Frequency,
Monetary) features, with elbow-method + silhouette-score model selection.

Complements the rule-based SQL segmentation in database/sql/03_procedures_functions.sql
with a statistically-driven clustering approach — useful to cross-validate
business rules against what the data actually shows.

Run:
    python -m src.models.customer_segmentation
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from src.config import FIGURES_DIR, MODELS_DIR, PROCESSED_DATA_DIR
from src.logger import get_logger

logger = get_logger(__name__)

import joblib


def build_rfm_features(orders: pd.DataFrame) -> pd.DataFrame:
    """Build Recency / Frequency / Monetary features at the customer grain."""
    orders = orders.copy()
    orders["order_date"] = pd.to_datetime(orders["order_date"])
    snapshot_date = orders["order_date"].max() + pd.Timedelta(days=1)

    rfm = orders.groupby("customer_id").agg(
        recency=("order_date", lambda x: (snapshot_date - x.max()).days),
        frequency=("order_id", "nunique"),
        monetary=("net_sales", "sum"),
    ).reset_index()

    return rfm


def find_optimal_k(X_scaled, k_range=range(2, 9)) -> tuple[int, dict]:
    """Elbow method (inertia) + silhouette score to select K."""
    inertias, silhouettes = [], []

    for k in k_range:
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = km.fit_predict(X_scaled)
        inertias.append(km.inertia_)
        silhouettes.append(silhouette_score(X_scaled, labels))

    best_k = list(k_range)[int(pd.Series(silhouettes).idxmax())]

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(list(k_range), inertias, marker="o", color="#2E5EAA")
    axes[0].set_title("Elbow Method — Inertia vs. K", fontweight="bold")
    axes[0].set_xlabel("Number of clusters (K)")
    axes[0].set_ylabel("Inertia")

    axes[1].plot(list(k_range), silhouettes, marker="o", color="#D65F5F")
    axes[1].axvline(best_k, color="green", linestyle="--", label=f"Best K={best_k}")
    axes[1].set_title("Silhouette Score vs. K", fontweight="bold")
    axes[1].set_xlabel("Number of clusters (K)")
    axes[1].set_ylabel("Silhouette Score")
    axes[1].legend()

    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "08_kmeans_model_selection.png")
    plt.close()

    return best_k, {"inertias": inertias, "silhouettes": silhouettes, "k_range": list(k_range)}


def label_segments(rfm: pd.DataFrame) -> pd.DataFrame:
    """Assign human-readable labels to clusters based on their RFM centroid profile."""
    cluster_profile = rfm.groupby("cluster")[["recency", "frequency", "monetary"]].mean()
    cluster_profile["monetary_rank"] = cluster_profile["monetary"].rank(ascending=False)
    cluster_profile["recency_rank"] = cluster_profile["recency"].rank(ascending=True)  # lower recency = better

    labels = {}
    for cluster_id, row in cluster_profile.iterrows():
        if row["monetary_rank"] <= 1 and row["recency_rank"] <= 2:
            labels[cluster_id] = "Champions"
        elif row["recency_rank"] <= 2:
            labels[cluster_id] = "Loyal / Active"
        elif row["monetary_rank"] <= 2:
            labels[cluster_id] = "Big Spenders (Lapsing)"
        elif row["recency_rank"] >= cluster_profile["recency_rank"].max() - 1:
            labels[cluster_id] = "At Risk / Churned"
        else:
            labels[cluster_id] = "Regular"

    rfm["segment_label"] = rfm["cluster"].map(labels)
    return rfm


def plot_segments(rfm: pd.DataFrame) -> None:
    plt.figure(figsize=(10, 7))
    scatter = plt.scatter(rfm["frequency"], rfm["monetary"], c=rfm["cluster"], cmap="tab10", alpha=0.5, s=15)
    plt.xlabel("Frequency (number of orders)")
    plt.ylabel("Monetary (lifetime net sales, $)")
    plt.title("Customer Segments — K-Means Clustering (Frequency vs. Monetary)", fontweight="bold")
    plt.legend(*scatter.legend_elements(), title="Cluster")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "09_customer_segments.png")
    plt.close()
    logger.info("Saved 09_customer_segments.png")


def main() -> None:
    orders = pd.read_csv(PROCESSED_DATA_DIR / "orders_clean.csv")
    rfm = build_rfm_features(orders)

    features = rfm[["recency", "frequency", "monetary"]].copy()
    # Frequency and monetary are heavily right-skewed (a small number of high-volume
    # customers otherwise dominate distance calculations and collapse K-Means to a
    # trivial "outliers vs. everyone else" split). Log-transform first, per standard
    # RFM preprocessing practice.
    features["frequency"] = np.log1p(features["frequency"])
    features["monetary"] = np.log1p(features["monetary"].clip(lower=0))

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(features)

    logger.info("Selecting optimal K via elbow method + silhouette score...")
    best_k, selection_metrics = find_optimal_k(X_scaled, k_range=range(3, 8))
    logger.info("Optimal K selected: %s", best_k)

    final_model = KMeans(n_clusters=best_k, random_state=42, n_init=10)
    rfm["cluster"] = final_model.fit_predict(X_scaled)
    final_silhouette = silhouette_score(X_scaled, rfm["cluster"])

    rfm = label_segments(rfm)
    plot_segments(rfm)

    segment_summary = rfm.groupby("segment_label").agg(
        customers=("customer_id", "count"),
        avg_recency_days=("recency", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
    ).round(2).reset_index()

    logger.info("Segment summary:\n%s", segment_summary.to_string(index=False))

    # Persist model artifacts for reuse in the Streamlit dashboard / API
    joblib.dump(final_model, MODELS_DIR / "kmeans_customer_segments.joblib")
    joblib.dump(scaler, MODELS_DIR / "rfm_scaler.joblib")
    rfm.to_csv(PROCESSED_DATA_DIR / "customer_segments_kmeans.csv", index=False)

    with open(FIGURES_DIR.parent / "customer_segmentation_summary.json", "w") as f:
        json.dump({
            "optimal_k": best_k,
            "silhouette_score": round(float(final_silhouette), 4),
            "model_selection_metrics": selection_metrics,
            "segment_summary": segment_summary.to_dict(orient="records"),
        }, f, indent=2)

    logger.info("Customer segmentation complete. Silhouette score: %.4f", final_silhouette)


if __name__ == "__main__":
    main()
