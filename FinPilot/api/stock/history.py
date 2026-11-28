from fastapi import APIRouter, Query, HTTPException
import yfinance as yf

router = APIRouter()


@router.get("")
async def get_stock_history(
    symbol: str = Query(..., description="The stock symbol to look up"),
    period: str = Query("1d", description="Time period for historical data")
):
    """Get the latest historical data point for a stock."""
    try:
        stock = yf.Ticker(symbol)
        history = stock.history(period=period)

        if history.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No historical data found for {symbol}"
            )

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

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch historical data for {symbol}: {str(e)}"
        )


@router.get("/full")
async def get_full_stock_history(
    symbol: str = Query(..., description="The stock symbol to look up"),
    period: str = Query("1mo", description="Time period for historical data")
):
    """Get every historical data point in the requested period."""
    try:
        stock = yf.Ticker(symbol)
        history = stock.history(period=period)

        if history.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No historical data found for {symbol}"
            )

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

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch historical data for {symbol}: {str(e)}"
        )


@router.get("/stats")
async def get_stock_stats(
    symbol: str = Query(..., description="The stock symbol to analyze"),
    period: str = Query("1mo", description="Time period")
):
    """Calculate closing-price statistics for the requested period."""
    try:
        stock = yf.Ticker(symbol)
        history = stock.history(period=period)

        if history.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No historical data found for {symbol}"
            )

        return {
            "symbol": symbol,
            "period": period,
            "days_analyzed": len(history),
            "highest_close": round(float(history["Close"].max()), 2),
            "lowest_close": round(float(history["Close"].min()), 2),
            "average_close": round(float(history["Close"].mean()), 2)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to calculate statistics for {symbol}: {str(e)}"
        )