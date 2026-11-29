from threading import Lock
from time import monotonic
from typing import Literal
from fastapi import APIRouter, Query, HTTPException, Response
from api.providers import alpha_data

router = APIRouter()


@router.get("/news")
def get_stock_news(
    tickers: str = Query(None, description="Comma-separated stock symbols"),
    topics: str = Query(None, description="Comma-separated news topics"),
    limit: int = Query(5, description="Number of news items to return")
):
    """Get news sentiment for stocks"""
    params = {"limit": limit}
    if tickers:
        params["tickers"] = tickers
    if topics:
        params["topics"] = topics
    data = alpha_data("NEWS_SENTIMENT", **params)
    feed = data.get("feed")
    if not isinstance(feed, list) or not all(isinstance(item, dict) for item in feed):
        raise HTTPException(502, "Alpha Vantage returned invalid news data.")
    return data


MARKET_MOVERS_TTL_SECONDS = 300
GROUP_KEYS = {
    "gainers": "top_gainers",
    "losers": "top_losers",
    "active": "most_actively_traded",
}
_cached_movers = None
_expires_at = 0.0
_cache_lock = Lock()


def _fetch_market_movers():
    data = alpha_data("TOP_GAINERS_LOSERS")
    if not all(
        isinstance(data.get(key), list) and all(isinstance(row, dict) for row in data[key])
        for key in GROUP_KEYS.values()
    ):
        raise HTTPException(
            status_code=502,
            detail="Alpha Vantage did not return the expected market movers data.",
        )

    return data


def _read_market_movers():
    global _cached_movers, _expires_at

    with _cache_lock:
        if _cached_movers is not None and monotonic() < _expires_at:
            return _cached_movers, "HIT"

        data = _fetch_market_movers()
        _cached_movers = data
        _expires_at = monotonic() + MARKET_MOVERS_TTL_SECONDS
        return data, "MISS"


@router.get("/market-movers")
def get_market_movers(
    response: Response,
    group: Literal["gainers", "losers", "active"] | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=20),
):
    """Get market movers, optionally filtered by group and number of stocks."""
    data, cache_status = _read_market_movers()
    response.headers["X-Cache"] = cache_status

    if group is None and limit is None:
        return data

    selected_keys = [GROUP_KEYS[group]] if group else GROUP_KEYS.values()
    result = {}

    if "last_updated" in data:
        result["last_updated"] = data["last_updated"]

    for key in selected_keys:
        stocks = data.get(key)
        if not isinstance(stocks, list):
            raise HTTPException(
                status_code=502,
                detail=f"Alpha Vantage did not return the expected list: {key}",
            )
        result[key] = stocks[:limit]

    return result
