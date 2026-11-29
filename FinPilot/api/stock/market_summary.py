from fastapi import APIRouter
from api.yahoo import stock_info

router = APIRouter()

@router.get("")
def get_market_summary():
    """Get summary of major market indices"""
    indices = ['^GSPC', '^DJI', '^IXIC']  # S&P 500, Dow Jones, NASDAQ
    summary = {}
    
    for index in indices:
        info = stock_info(index, ('shortName', 'regularMarketPrice', 'regularMarketChangePercent', 'regularMarketPreviousClose'))
        summary[index] = {
            "name": info.get("shortName", "N/A"),
            "price": info.get("regularMarketPrice", "N/A"),
            "change": info.get("regularMarketChangePercent", "N/A"),
            "previous_close": info.get("regularMarketPreviousClose", "N/A")
        }
    return summary
