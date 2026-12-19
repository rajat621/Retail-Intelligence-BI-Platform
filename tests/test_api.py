"""Offline API integration tests: generated temporary CSVs, no provider calls."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from src.api import main


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name)
        pd.DataFrame({
            "order_id": [1, 2, 3], "order_date": ["2025-01-01", "2025-02-01", "2025-02-02"],
            "year_month": ["2025-01", "2025-02", "2025-02"], "product_id": [1, 2, 1],
            "customer_id": [1, 2, 1], "net_sales": [100., 80., 60.], "profit": [20., -10., 30.],
            "profit_margin_pct": [20., -12.5, 50.], "quantity": [2, 1, 1],
        }).to_csv(path/"orders_clean.csv", index=False)
        pd.DataFrame({
            "product_id": [1, 2], "product_name": ["Widget", "Gadget"],
            "category": ["Home", "Office"], "sub_category": ["Tools", "Paper"],
        }).to_csv(path/"products_clean.csv", index=False)
        pd.DataFrame({
            "customer_id": [1, 2], "customer_type": ["Consumer", "Corporate"],
            "region": ["Asia Pacific", "Europe"], "country": ["India", "France"],
        }).to_csv(path/"customers_clean.csv", index=False)
        data_patch = patch.object(main, "PROCESSED_DATA_DIR", path)
        data_patch.start()
        self.addCleanup(data_patch.stop)
        main.get_merged_data.cache_clear()
        self.addCleanup(main.get_merged_data.cache_clear)
        self.client = self.enterContext(TestClient(main.app))

    def test_health(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "healthy"})

    def test_kpi_values(self):
        d = self.client.get("/kpis").json()
        self.assertEqual(d["total_orders"], 3)
        self.assertEqual(d["total_customers"], 2)
        self.assertAlmostEqual(d["total_net_sales"], 240)
        self.assertAlmostEqual(d["total_profit"], 40)

    def test_top_products(self):
        r = self.client.get("/products/top?limit=1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()[0]["product_id"], 1)
        self.assertEqual(len(r.json()), 1)

    def test_invalid_sort(self):
        self.assertEqual(self.client.get("/products/top?by=wrong").status_code, 422)

    def test_underperforming(self):
        self.assertEqual(self.client.get("/products/underperforming").json()[0]["product_id"], 2)

    def test_regions(self):
        r = self.client.get("/regions/performance")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 2)

    def test_monthly(self):
        self.assertEqual([row["year_month"] for row in self.client.get("/sales/monthly").json()], ["2025-01", "2025-02"])

    def test_assistant_error_is_safe(self):
        with patch("src.ai_assistant.assistant.answer_business_question", side_effect=RuntimeError("simulated provider failure")):
            r = self.client.post("/assistant/ask?question=Explain+profit")
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("simulated provider failure", r.text)

    def test_missing_forecast(self):
        self.assertEqual(self.client.get("/forecast").status_code, 404)


if __name__ == "__main__":
    unittest.main()
