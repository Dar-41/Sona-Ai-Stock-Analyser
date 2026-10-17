"""Test Suite for Sona AI Metal Monitor & Macro Terminal Integration."""

import os
import unittest
from fastapi.testclient import TestClient

from app.main import app
from app.metal_monitor.data_engine import (
    FINANCE_SYMBOLS,
    METALS_COMMODITIES_SYMBOLS,
    ENERGY_SYMBOLS,
    STRATEGIC_CHOKEPOINTS,
    ENERGY_STORAGE_METRICS,
)


class TestMetalMonitorIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_static_files_exist(self):
        """Verify all static assets for metal monitor are present."""
        static_dir = os.path.join(os.path.dirname(__file__), "..", "app", "static")
        files = ["metal_monitor.html", "metal_monitor.css", "metal_monitor.js"]
        for f in files:
            p = os.path.join(static_dir, f)
            self.assertTrue(os.path.exists(p), f"Missing {f} at {p}")

    def test_symbol_registry_count(self):
        """Verify comprehensive universe across finance, metals, and energy."""
        self.assertGreaterEqual(len(FINANCE_SYMBOLS), 30)
        self.assertGreaterEqual(len(METALS_COMMODITIES_SYMBOLS), 30)
        self.assertGreaterEqual(len(ENERGY_SYMBOLS), 20)
        total = len(FINANCE_SYMBOLS) + len(METALS_COMMODITIES_SYMBOLS) + len(ENERGY_SYMBOLS)
        self.assertGreaterEqual(total, 85)

    def test_strategic_chokepoints(self):
        """Verify geopolitical maritime chokepoints definitions."""
        names = [cp["name"] for cp in STRATEGIC_CHOKEPOINTS]
        self.assertIn("Strait of Hormuz", names)
        self.assertIn("Strait of Malacca", names)
        self.assertIn("Bab el-Mandeb & Suez", names)
        self.assertEqual(len(STRATEGIC_CHOKEPOINTS), 6)

    def test_page_route(self):
        """Test GET /metal-monitor renders HTML."""
        res = self.client.get("/metal-monitor")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Metal Monitor", res.text)
        self.assertIn("metal_monitor.css", res.text)
        self.assertIn("metal_monitor.js", res.text)

    def test_overview_endpoint(self):
        """Test /api/metal-monitor/overview returns macro strip."""
        res = self.client.get("/api/metal-monitor/overview")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("strip", data)
        self.assertGreaterEqual(len(data["strip"]), 5)

    def test_metals_commodities_endpoint(self):
        """Test /api/metal-monitor/metals-commodities returns quotes and ratios."""
        res = self.client.get("/api/metal-monitor/metals-commodities")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["category"], "metals-commodities")
        self.assertIn("quotes", data)
        self.assertIn("ratios", data)

    def test_energy_endpoint(self):
        """Test /api/metal-monitor/energy returns chokepoints and storage."""
        res = self.client.get("/api/metal-monitor/energy")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["category"], "energy")
        self.assertIn("chokepoints", data)
        self.assertIn("storage", data)

    def test_news_endpoint(self):
        """Test /api/metal-monitor/news returns real headlines."""
        res = self.client.get("/api/metal-monitor/news?category=metals")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["category"], "metals")
        self.assertIn("articles", data)


if __name__ == "__main__":
    unittest.main()
