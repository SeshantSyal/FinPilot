import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd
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

    @patch("api.watchlists.stock_history")
    def test_performance_common_window_adjusted_returns_and_intraday_extremes(self, fetch):
        tech = self.create("Tech")
        for symbol in ("A", "B", "C"):
            self.client.put(f"{tech}/symbols/{symbol}")
        frames = {
            "A": pd.DataFrame({"Adj Close": [40, 100, 91, 90], "High": [300, 110, 121, 99],
                               "Low": [10, 80, 70, 88]}, index=pd.date_range("2026-01-05", periods=4)),
            "B": pd.DataFrame({"Adj Close": [50, 49], "High": [53, 52], "Low": [48, 46]},
                              index=pd.to_datetime(["2026-01-06", "2026-01-08"])),
        }
        def history(symbol, period, columns, **options):
            if symbol == "C":
                raise HTTPException(504, "Timed out")
            return frames[symbol]
        fetch.side_effect = history
        for period in ("5d", "1mo", "6mo", "1y"):
            with self.subTest(period=period):
                result = self.client.get(tech + "/performance", params={"period": period}).json()
                self.assertEqual(result["period"], period)
                fetch.assert_any_call("A", period, ("Adj Close", "High", "Low"), interval="1d", auto_adjust=False)
                self.assertEqual((result["start_date"], result["end_date"]), ("2026-01-06", "2026-01-08"))
                self.assertEqual(result["best_performers"], ["B"])
                self.assertEqual([s["return_pct"] for s in result["stocks"]], [-2, -10])
                stock = result["stocks"][1]
                self.assertEqual((stock["high"], stock["low"]), (121, 70))
                self.assertEqual((stock["high_date"], stock["low_date"]), ("2026-01-07", "2026-01-07"))
                self.assertEqual(result["errors"], [{"symbol": "C", "status": 504, "detail": "Timed out"}])
        frames["B"] = frames["A"].copy()
        self.assertEqual(self.client.get(tech + "/performance").json()["best_performers"], ["A", "B"])

    @patch("api.watchlists.stock_history")
    def test_performance_insufficient_data(self, fetch):
        tech = self.create("Tech")
        endpoint = tech + "/performance"
        self.assertEqual(self.client.get(endpoint).status_code, 422)
        self.assertEqual(self.client.get(self.base + "/999/performance").status_code, 404)
        for symbol in ("A", "B"):
            self.client.put(f"{tech}/symbols/{symbol}")
        self.assertEqual(self.client.get(endpoint + "?period=10y").status_code, 422)
        fetch.assert_not_called()
        frame = pd.DataFrame({"Adj Close": [2, 3], "High": [3, 4], "Low": [1, 2]},
                             index=pd.date_range("2026-01-05", periods=2))
        fetch.side_effect = [frame, frame.iloc[:1]]
        result = self.client.get(endpoint).json()
        self.assertEqual(result["best_performers"], [])
        self.assertEqual([s["symbol"] for s in result["stocks"]], ["A"])
        fetch.side_effect = [frame, frame.shift(periods=3, freq="D")]
        self.assertEqual(self.client.get(endpoint).status_code, 422)
        fetch.side_effect = HTTPException(503, "Provider unavailable")
        result = self.client.get(endpoint).json()
        self.assertEqual(result["stocks"], [])
        self.assertEqual(len(result["errors"]), 2)
