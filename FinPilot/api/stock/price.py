from fastapi import APIRouter, Query
from api.yahoo import stock_info

router = APIRouter()

@router.get("")
def get_stock_price(symbol: str = Query(..., description="The stock symbol to look up")):
    """Get current stock price and basic information"""
    info = stock_info(symbol, ('currentPrice', 'currency', 'longName', 'marketCap', 'exchange'))

    return {
        "symbol": symbol,
        "price": info.get("currentPrice", "N/A"),
        "currency": info.get("currency", "USD"),
        "company_name": info.get("longName", "N/A"),
        "market_cap": info.get("marketCap", "N/A"),
        "exchange": info.get("exchange", "N/A")
    }
