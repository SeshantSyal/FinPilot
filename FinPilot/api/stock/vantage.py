from typing import Literal
from fastapi import APIRouter, Query, HTTPException
import requests
import os

router = APIRouter()
ALPHA_VANTAGE_API_KEY = os.getenv("ALPHA_VANTAGE_API_KEY")

@router.get("/news")
async def get_stock_news(
    tickers: str = Query(None, description="Comma-separated stock symbols"),
    topics: str = Query(None, description="Comma-separated news topics"),
    limit: int = Query(5, description="Number of news items to return")
):
    """Get news sentiment for stocks"""
    try:
        params = {
            "function": "NEWS_SENTIMENT",
            "apikey": ALPHA_VANTAGE_API_KEY,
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

@router.get("/market-movers")
async def get_market_movers(
    group: Literal["gainers", "losers", "active"] | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=20),
):
    """Get market movers, optionally filtered by group and number of stocks."""
    params = {
        "function": "TOP_GAINERS_LOSERS",
        "apikey": ALPHA_VANTAGE_API_KEY,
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

    if not isinstance(data, dict) or "top_gainers" not in data or "top_losers" not in data:
        raise HTTPException(
            status_code=502,
            detail="Alpha Vantage did not return the expected market movers data.",
        )

    if group is None and limit is None:
        return data

    group_keys = {
        "gainers": "top_gainers",
        "losers": "top_losers",
        "active": "most_actively_traded",
    }

    selected_keys = [group_keys[group]] if group else group_keys.values()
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