from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from api.watchlists import router as watchlist_router
from api.stock import router as stock_router
from api.search import router as search_router   

app = FastAPI(title="Stock Market API", docs_url=None)


@app.get("/docs", include_in_schema=False)
def swagger_docs():
    return FileResponse(Path(__file__).with_name("swagger.html"), media_type="text/html")


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers with single prefix definition
app.include_router(watchlist_router)
app.include_router(stock_router, prefix="/api/stock")
app.include_router(search_router, prefix="/api")

@app.get("/")
async def root():
    return {
        "message": "Stock Market API is running",
        "docs_url": "/docs",
        "endpoints": {
            "watchlists": "/api/watchlists",
            "price": "/api/stock/price",
            "history": "/api/stock/history",
            "market_summary": "/api/stock/market-summary",
            "news": "/api/stock/vantage/news",
            "market_movers": "/api/stock/vantage/market-movers",
            "search": "/api/search"
        }
    }