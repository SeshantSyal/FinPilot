"""Run from the folder containing main.py: python -m unittest discover -s tests -v"""
import os
import unittest
from unittest.mock import patch

import pandas as pd
import requests
from fastapi.testclient import TestClient
from yfinance.exceptions import YFRateLimitError

from main import app
from api import providers
from api.stock import vantage

NEWS = "/api/stock/vantage/news"
MOVERS = "/api/stock/vantage/market-movers"
SEARCH = "/api/search?query=markets"
HISTORY = "/api/stock/history?symbol=AAPL"
QUOTE = "/api/stock/price?symbol=AAPL"


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        for p in [
            patch.dict(os.environ, {"ALPHA_VANTAGE_API_KEY": "test", "SERPAPI_API_KEY": "test"}),
            patch.object(providers, "_blocked_until", {}),
            patch.object(vantage, "_cached_movers", None),
            patch.object(vantage, "_expires_at", 0),
        ]:
            p.start()
            self.addCleanup(p.stop)
        self.http = self.start_mock("api.providers.requests.get")
        self.ticker = self.start_mock("api.yahoo.yf.Ticker")
        self.clock = self.start_mock("api.providers.monotonic")
        self.clock.return_value = 100
        self.http.return_value.status_code = 200
        self.http.return_value.headers = {}

    def start_mock(self, target):
        p = patch(target)
        self.addCleanup(p.stop)
        return p.start()

    def test_disabled_credentials(self):
        for key, path in [("ALPHA_VANTAGE_API_KEY", NEWS), ("ALPHA_VANTAGE_API_KEY", MOVERS),
                          ("SERPAPI_API_KEY", SEARCH)]:
            with patch.dict(os.environ, {key: " "}):
                self.assertEqual(self.client.get(path).status_code, 503)
        self.http.assert_not_called()

    def test_quota_and_recovery_across_routes(self):
        self.http.return_value.json.return_value = {"Information": "API rate limit reached"}
        self.assertEqual(self.client.get(NEWS).status_code, 503)
        r = self.client.get(MOVERS)
        self.assertEqual((r.status_code, r.headers["Retry-After"]), (503, "60"))
        self.assertEqual(self.http.call_count, 1)
        self.clock.return_value += 60
        self.http.return_value.json.return_value = {"feed": []}
        self.assertEqual(self.client.get(NEWS).json(), {"feed": []})

    def test_cache_hit_during_quota_pause(self):
        self.http.return_value.json.return_value = {k: [] for k in vantage.GROUP_KEYS.values()}
        self.assertEqual(self.client.get(MOVERS).headers["X-Cache"], "MISS")
        self.http.return_value.status_code = 429
        self.http.return_value.headers = {"Retry-After": "120"}
        self.assertEqual(self.client.get(NEWS).headers["Retry-After"], "120")
        self.assertEqual(self.client.get(MOVERS + "?group=losers").headers["X-Cache"], "HIT")
        self.assertEqual(self.http.call_count, 2)

    def test_provider_access_error_is_not_quota(self):
        self.http.return_value.json.return_value = {"Information": "Premium subscription required"}
        r = self.client.get(NEWS)
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("Retry-After", r.headers)

    def test_http_timeouts_and_invalid_json(self):
        self.http.side_effect = requests.Timeout("secret")
        for path in [NEWS, MOVERS, SEARCH]:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 504)
            self.assertNotIn("secret", r.text)
        self.http.side_effect = None
        self.http.return_value.json.side_effect = ValueError("secret")
        for path in [NEWS, MOVERS, SEARCH]:
            self.assertEqual(self.client.get(path).status_code, 502)

    def test_malformed_news_movers_and_search(self):
        self.http.return_value.json.return_value = {}
        for path in [NEWS, MOVERS, SEARCH]:
            self.assertEqual(self.client.get(path).status_code, 502)
        self.http.return_value.json.return_value = {"organic_results": [None]}
        self.assertEqual(self.client.get(SEARCH).status_code, 502)

    def test_search_empty_and_success(self):
        self.http.return_value.json.return_value = {"search_metadata": {"status": "Success"}}
        self.assertEqual(self.client.get(SEARCH).json()["results"], [])
        self.http.return_value.json.return_value = {"organic_results": [{"title": "Markets"}]}
        self.assertEqual(self.client.get(SEARCH).json()["results"][0]["title"], "Markets")

    def test_yahoo_missing_and_malformed(self):
        self.ticker.return_value.history.return_value = pd.DataFrame()
        self.assertEqual(self.client.get(HISTORY).status_code, 404)
        self.ticker.return_value.history.return_value = {"error": "provider message"}
        self.assertEqual(self.client.get(HISTORY).status_code, 502)
        self.ticker.return_value.info = {"currentPrice": float("nan")}
        self.assertEqual(self.client.get(QUOTE).status_code, 502)
        self.ticker.return_value.info = {}
        self.assertEqual(self.client.get(QUOTE).status_code, 404)

    def test_yahoo_timeout_quota_and_shared_cooldown(self):
        self.ticker.side_effect = requests.Timeout()
        self.assertEqual(self.client.get(QUOTE).status_code, 504)
        self.ticker.side_effect = YFRateLimitError()
        self.assertEqual(self.client.get(HISTORY).status_code, 503)
        self.assertEqual(self.client.get(QUOTE).status_code, 503)
        self.assertEqual(self.ticker.call_count, 2)

    def test_yahoo_success_through_all_routes(self):
        self.ticker.return_value.info = {"longName": "Example", "currentPrice": 12.5,
                                         "regularMarketPrice": 12.5}
        frame = pd.DataFrame({field: [10, 12] for field in ("Open", "High", "Low", "Close", "Volume")},
                             index=pd.to_datetime(["2026-01-05", "2026-01-06"]))
        self.ticker.return_value.history.return_value = frame
        for path, key, expected in [
            (QUOTE, "price", 12.5), (HISTORY, "close", 12),
            ("/api/stock/history/full?symbol=AAPL", "records", 2),
            ("/api/stock/history/stats?symbol=AAPL", "average_close", 11),
            ("/api/stock/fundamentals?symbol=AAPL", "company_name", "Example"),
        ]:
            self.assertEqual(self.client.get(path).json()[key], expected)
        self.assertEqual(len(self.client.get("/api/stock/market-summary").json()), 3)
        rows = self.client.get("/api/stock/compare?symbols=AAPL,MSFT").json()["comparison"]
        self.assertEqual([row["return_pct"] for row in rows], [20, 20])
