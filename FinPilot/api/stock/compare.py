from math import isfinite
from typing import Literal

import yfinance as yf
from fastapi import APIRouter, HTTPException, Query

router = APIRouter()

Period = Literal["5d", "1mo", "3mo", "6mo", "1y"]


@router.get("")
def compare_stocks(
    symbols: str = Query(..., description="2 to 5 symbols, for example AAPL,MSFT"),
    period: Period = Query("1mo", description="Comparison period"),
):
    # Normalize the input so "aapl, msft" works like "AAPL,MSFT".
    tickers = [value.strip().upper() for value in symbols.split(",")]

    if not 2 <= len(tickers) <= 5 or any(not ticker for ticker in tickers):
        raise HTTPException(422, "Provide 2 to 5 non-empty stock symbols.")

    if len(set(tickers)) != len(tickers):
        raise HTTPException(422, "Each stock symbol must be different.")

    prices_by_symbol = {}

    for ticker in tickers:
        try:
            history = yf.Ticker(ticker).history(
                period=period,
                interval="1d",
                auto_adjust=True,
                timeout=10,
            )
        except Exception:
            raise HTTPException(502, f"Could not fetch history for {ticker}.")

        if history.empty:
            raise HTTPException(404, f"No price history available for {ticker}.")

        prices_by_symbol[ticker] = {
            timestamp.date(): float(close)
            for timestamp, close in history["Close"].dropna().items()
            if isfinite(close) and close > 0
        }

    # Keep only trading dates that have a usable price for every stock.
    common_dates = set(prices_by_symbol[tickers[0]])
    for ticker in tickers[1:]:
        common_dates.intersection_update(prices_by_symbol[ticker])

    if len(common_dates) < 2:
        raise HTTPException(422, "Fewer than two shared trading dates are available.")

    start_date = min(common_dates)
    end_date = max(common_dates)
    comparison = []

    for ticker in tickers:
        prices = prices_by_symbol[ticker]
        start_price = prices[start_date]
        end_price = prices[end_date]

        comparison.append({
            "symbol": ticker,
            "start_adjusted_close": round(start_price, 4),
            "end_adjusted_close": round(end_price, 4),
            "return_pct": round((end_price / start_price - 1) * 100, 2),
        })

    return {
        "period": period,
        "start_date": start_date,
        "end_date": end_date,
        "shared_trading_days": len(common_dates),
        "comparison": comparison,
    }