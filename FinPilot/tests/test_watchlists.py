import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app


class WatchlistTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db_path = Path(directory.name) / "data" / "watchlists.sqlite3"
        config = patch.dict(os.environ, {"FINPILOT_DB_PATH": str(db_path)})
        config.start()
        self.addCleanup(config.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.base = "/api/watchlists"

    def create(self, name):
        response = self.client.post(self.base, json={"name": name})
        self.assertEqual(response.status_code, 201)
        return f"{self.base}/{response.json()['id']}"

    def test_memberships_and_concurrent_retries(self):
        tech = self.create(" Tech ")
        other = self.create("Long Term")
        with ThreadPoolExecutor(max_workers=6) as pool:
            responses = list(pool.map(lambda s: self.client.put(f"{tech}/symbols/{s}"), ["AAPL", "aapl"] * 4))
        for response in responses:
            self.assertEqual(response.json()["symbols"], ["AAPL"])
        self.client.put(f"{other}/symbols/aapl")
        names = [item["name"] for item in self.client.get(self.base).json()]
        self.assertEqual(names, ["Tech", "Long Term"])
        self.assertEqual(self.client.delete(f"{tech}/symbols/AAPL").json()["symbols"], [])
        self.assertEqual(self.client.delete(tech).status_code, 204)
        self.assertEqual(self.client.get(tech).status_code, 404)
        self.assertEqual(self.client.get(other).json()["symbols"], ["AAPL"])

    def test_validation_and_unknown_id(self):
        self.assertEqual(self.client.post(self.base, json={"name": "  "}).status_code, 422)
        missing = self.base + "/123"
        self.assertEqual(self.client.get(missing + "/quotes").status_code, 404)
        self.assertEqual(self.client.put(missing + "/symbols/aapl").status_code, 404)
        tech = self.create("Tech")
        self.assertEqual(self.client.put(tech + "/symbols/bad%20symbol").status_code, 422)

    @patch("api.watchlists.stock_info")
    def test_empty_and_partial_quotes(self, info):
        tech = self.create("Tech")
        self.assertEqual(self.client.get(tech + "/quotes").json()["quotes"], [])
        for symbol in ["A", "B", "C"]:
            self.client.put(f"{tech}/symbols/{symbol}")
        info.side_effect = [HTTPException(504, "Timed out"), {"currency": "USD"},
                            {"regularMarketPrice": 95.5, "currency": "CAD"}]
        data = self.client.get(tech + "/quotes").json()["quotes"]
        self.assertEqual(data[0], {"symbol": "A", "error": {"status": 504, "detail": "Timed out"}})
        self.assertEqual(data[1]["error"]["status"], 502)
        self.assertEqual(data[2], {"symbol": "C", "price": 95.5, "currency": "CAD"})
