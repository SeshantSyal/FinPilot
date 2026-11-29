from threading import Lock
from time import monotonic
from typing import Literal
from fastapi import APIRouter, Query, HTTPException, Response
import requests
import os

router = APIRouter()


def _require_alpha_vantage_key() -> str:
    key = os.getenv("ALPHA_VANTAGE_API_KEY", "").strip()
    if not key or key == "your_alphavantage_api_key":
        raise HTTPException(status_code=503, detail="Alpha Vantage is not configured.")
    return key


@router.get("/news")
async def get_stock_news(
    tickers: str = Query(None, description="Comma-separated stock symbols"),
    topics: str = Query(None, description="Comma-separated news topics"),
    limit: int = Query(5, description="Number of news items to return")
):
    """Get news sentiment for stocks"""
    key = _require_alpha_vantage_key()
    try:
        params = {
            "function": "NEWS_SENTIMENT",
            "apikey": key,
            "limit": limit
        }
        if tickers:
            params["tickers"] = tickers
        if topics:
            params["topics"] = topics

        response = requests.get(
            "https://www.alphavantage.co/query",
            params=params,
            timeout=(3, 10),
        )
        data = response.json()
        
        if "feed" not in data:
            raise HTTPException(status_code=500, detail="Invalid response from Alpha Vantage API")
            
        return data
    except requests.Timeout:
        raise HTTPException(
            status_code=504,
            detail="Alpha Vantage took too long to respond. Please try again.",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch news data: {str(e)}")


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
    key = _require_alpha_vantage_key()
    params = {
        "function": "TOP_GAINERS_LOSERS",
        "apikey": key,
    }

    try:
        response = requests.get(
            "https://www.alphavantage.co/query",
            params=params,
            timeout=(3, 10),
        )
        response.raise_for_status()
        data = response.json()
    except requests.Timeout:
        raise HTTPException(
            status_code=504,
            detail="Alpha Vantage took too long to respond. Please try again.",
        )
    except (requests.RequestException, ValueError):
        raise HTTPException(
            status_code=502,
            detail="Could not read the market movers response from Alpha Vantage.",
        )

    if not isinstance(data, dict) or not all(
        isinstance(data.get(key), list) for key in GROUP_KEYS.values()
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
