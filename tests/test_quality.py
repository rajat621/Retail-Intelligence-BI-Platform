"""Financial and data-quality regression tests using non-personal data."""
import unittest

import numpy as np
import pandas as pd

from src.etl.clean_data import (
    drop_duplicates, handle_missing_values, remove_invalid_dates, fix_invalid_discounts,
    cap_outliers_iqr, normalize_categories, recompute_financials, engineer_order_features,
)


class QualityTests(unittest.TestCase):
    def test_duplicate_ids(self):
        self.assertEqual(len(drop_duplicates(pd.DataFrame({"order_id": [1, 1, 2], "value": [2, 3, 4]}), subset=["order_id"])), 2)

    def test_invalid_discounts_all_invalid(self):
        result = fix_invalid_discounts(pd.DataFrame({"discount": [-1., 2.]}))
        self.assertTrue(result.discount.between(0, .9).all())

    def test_imputation_and_invalid_dates(self):
        df = pd.DataFrame({"discount": [np.nan, .1], "shipping_cost": [1., np.nan], "order_date": ["2025-01-01", "2099-01-01"]})
        cleaned = remove_invalid_dates(handle_missing_values(df))
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned.discount.iloc[0], 0.)

    def test_financial_identities(self):
        df = pd.DataFrame({"quantity": [2, 1, 4], "unit_price": [10., 0., 9999.], "unit_cost": [5., 0., 63.], "discount": [.1, 0., .25]})
        result = recompute_financials(df)
        np.testing.assert_allclose(result.net_sales, result.gross_sales - result.discount_amount)
        np.testing.assert_allclose(result.profit, result.net_sales - result.total_cost)
        self.assertEqual(result.profit_margin_pct.iloc[1], 0)

    def test_capping_and_categories(self):
        df = pd.DataFrame({"quantity": [1,2,2,3,3,4,4,5,5,1000]})
        self.assertLess(cap_outliers_iqr(df, ["quantity"]).quantity.max(), 1000)
        self.assertEqual(normalize_categories(pd.DataFrame({"category": [" Home ","HOME"]}), "category").category.nunique(), 1)

    def test_time_features(self):
        result = engineer_order_features(pd.DataFrame({"order_date": ["2025-01-01", "2025-12-01"]}))
        self.assertEqual(result.year_month.tolist(), ["2025-01", "2025-12"])
        self.assertEqual(result.is_holiday_season.tolist(), [False, True])


if __name__ == "__main__":
    unittest.main()
