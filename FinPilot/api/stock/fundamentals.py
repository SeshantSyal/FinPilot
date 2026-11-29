from fastapi import APIRouter, Query
from api.yahoo import stock_info

router = APIRouter()

@router.get("")
def get_fundamentals(
    symbol: str = Query(..., description="The stock symbol to analyze")
):
    info = stock_info(symbol, ('longName', 'sector', 'industry', 'marketCap', 'trailingPE', 'dividendYield', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow'))

    return {
        "symbol": symbol,
        "company_name": info.get("longName", "N/A"),
        "sector": info.get("sector", "N/A"),
        "industry": info.get("industry", "N/A"),
        "market_cap": info.get("marketCap", "N/A"),
        "pe_ratio": info.get("trailingPE", "N/A"),
        "dividend_yield": info.get("dividendYield", "N/A"),
        "52_week_high": info.get("fiftyTwoWeekHigh", "N/A"),
        "52_week_low": info.get("fiftyTwoWeekLow", "N/A")
    }
