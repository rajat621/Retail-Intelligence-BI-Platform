"""Unit tests for src/etl/clean_data.py cleaning functions.

Run:
    pytest tests/ -v
"""
import numpy as np
import pandas as pd
import pytest

from src.etl.clean_data import (
    cap_outliers_iqr,
    drop_duplicates,
    fix_invalid_discounts,
    handle_missing_values,
    normalize_categories,
    recompute_financials,
    remove_invalid_dates,
)


@pytest.fixture
def sample_orders():
    return pd.DataFrame({
        "order_id": [1, 2, 3, 4, 4],  # duplicate row 4
        "order_date": ["2023-01-01", "2023-02-15", "2099-01-01", "2023-03-01", "2023-03-01"],
        "quantity": [2, 3, 1, 500, 500],  # outlier at index 3/4
        "unit_price": [10.0, 20.0, 15.0, 5.0, 5.0],
        "unit_cost": [5.0, 10.0, 8.0, 2.0, 2.0],
        "discount": [0.1, np.nan, 0.2, 1.5, 1.5],  # missing + invalid (>0.9)
        "shipping_cost": [5.0, np.nan, 3.0, 4.0, 4.0],
        "payment_method": ["Credit Card", np.nan, "PayPal", "UPI", "UPI"],
    })


def test_drop_duplicates_removes_exact_dupes(sample_orders):
    result = drop_duplicates(sample_orders, name="test")
    assert len(result) == 4  # one exact duplicate row removed


def test_handle_missing_values_fills_expected_columns(sample_orders):
    result = handle_missing_values(sample_orders, name="test")
    assert result["discount"].isna().sum() == 0
    assert result["shipping_cost"].isna().sum() == 0
    assert result["payment_method"].isna().sum() == 0
    assert result.loc[1, "discount"] == 0.0  # missing discount filled with 0


def test_remove_invalid_dates_drops_future_dates(sample_orders):
    result = remove_invalid_dates(sample_orders, name="test")
    assert "2099-01-01" not in result["order_date"].astype(str).values
    assert len(result) == 4


def test_fix_invalid_discounts_caps_out_of_range_values(sample_orders):
    filled = handle_missing_values(sample_orders, name="test")
    result = fix_invalid_discounts(filled, name="test")
    assert (result["discount"] <= 0.9).all()
    assert (result["discount"] >= 0).all()


def test_cap_outliers_iqr_reduces_extreme_values():
    # IQR capping needs enough points for quartiles to be meaningful; a handful of
    # normal values plus one clear outlier is the realistic case this guards against.
    df = pd.DataFrame({"quantity": [2, 3, 2, 3, 4, 2, 3, 2, 3, 500]})
    result = cap_outliers_iqr(df, ["quantity"], name="test")
    assert result["quantity"].max() < 500
    assert result["quantity"].iloc[:-1].tolist() == df["quantity"].iloc[:-1].tolist()  # normal values untouched


def test_normalize_categories_standardizes_casing():
    df = pd.DataFrame({"category": ["ELECTRONICS", "electronics", "Electronics "]})
    result = normalize_categories(df, "category", name="test")
    assert result["category"].nunique() == 1


def test_recompute_financials_produces_consistent_totals():
    df = pd.DataFrame({
        "quantity": [2, 3],
        "unit_price": [10.0, 20.0],
        "unit_cost": [5.0, 10.0],
        "discount": [0.1, 0.0],
    })
    result = recompute_financials(df)
    assert result.loc[0, "gross_sales"] == 20.0
    assert result.loc[0, "net_sales"] == pytest.approx(18.0)
    assert result.loc[0, "profit"] == pytest.approx(8.0)
    assert result.loc[1, "profit_margin_pct"] == pytest.approx(50.0)


def test_recompute_financials_guards_against_divide_by_zero():
    df = pd.DataFrame({
        "quantity": [1], "unit_price": [0.0], "unit_cost": [0.0], "discount": [0.0],
    })
    result = recompute_financials(df)
    assert result.loc[0, "profit_margin_pct"] == 0.0  # no division error
