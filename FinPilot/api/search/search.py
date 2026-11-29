from fastapi import APIRouter, Query, HTTPException
from api.providers import SEARCH, provider_json, rate_limited, require_key

router = APIRouter()


@router.get("")
def search_news(
    query: str = Query(..., description="The search query"),
    num_results: int = Query(5, description="Number of results to return", ge=1, le=10)
):
    """Search for news and information."""
    key = require_key(SEARCH, "SERPAPI_API_KEY", "your_serpapi_api_key")
    data = provider_json(SEARCH, "https://serpapi.com/search.json", {
        "engine": "google", "q": query, "num": num_results, "api_key": key,
    })
    if "error" in data:
        message = str(data["error"]).lower()
        if any(term in message for term in ("rate limit", "run out of searches", "quota")):
            raise rate_limited(SEARCH)
        if "api key" in message or "api_key" in message:
            raise HTTPException(503, "SerpAPI rejected the configured credentials.")
        if "hasn't returned any results" in message:
            return {"results": [], "message": "No results found"}
        raise HTTPException(502, "SerpAPI could not fulfill the request.")

    items = data.get("organic_results")
    metadata = data.get("search_metadata")
    if items is None and isinstance(metadata, dict) and metadata.get("status") == "Success":
        items = []
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise HTTPException(502, "SerpAPI returned invalid search data.")
    if not items:
        return {"results": [], "message": "No results found"}
    return {"results": [
        {field: item.get(field, "") for field in ("title", "link", "snippet", "source")}
        for item in items[:num_results]
    ]}
