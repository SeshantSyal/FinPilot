from fastapi import APIRouter, Query
from api.yahoo import stock_history

router = APIRouter()


@router.get("")
def get_stock_history(
    symbol: str = Query(..., description="The stock symbol to look up"),
    period: str = Query("1d", description="Time period for historical data")
):
    """Get the latest historical data point for a stock."""
    history = stock_history(symbol, period, ("Open", "High", "Low", "Close", "Volume"))

    latest = history.iloc[-1]
    return {
        "symbol": symbol,
        "period": period,
        "open": float(latest["Open"]),
        "high": float(latest["High"]),
        "low": float(latest["Low"]),
        "close": float(latest["Close"]),
        "volume": int(latest["Volume"])
    }


@router.get("/full")
def get_full_stock_history(
    symbol: str = Query(..., description="The stock symbol to look up"),
    period: str = Query("1mo", description="Time period for historical data")
):
    """Get every historical data point in the requested period."""
    history = stock_history(symbol, period, ("Open", "High", "Low", "Close", "Volume"))

    data = []
    for index, row in history.iterrows():
        data.append({
            "date": str(index.date()),
            "open": float(row["Open"]),
            "high": float(row["High"]),
            "low": float(row["Low"]),
            "close": float(row["Close"]),
            "volume": int(row["Volume"])
        })

    return {
        "symbol": symbol,
        "period": period,
        "records": len(data),
        "data": data
    }


@router.get("/stats")
def get_stock_stats(
    symbol: str = Query(..., description="The stock symbol to analyze"),
    period: str = Query("1mo", description="Time period")
):
    """Calculate closing-price statistics for the requested period."""
    history = stock_history(symbol, period, ("Close",))

    return {
        "symbol": symbol,
        "period": period,
        "days_analyzed": len(history),
        "highest_close": round(float(history["Close"].max()), 2),
        "lowest_close": round(float(history["Close"].min()), 2),
        "average_close": round(float(history["Close"].mean()), 2)
    }
