"""Common failure handling for FinPilot's external data providers."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import ceil
import os
from threading import Lock
from time import monotonic

import requests
from fastapi import HTTPException

ALPHA = "Alpha Vantage"
SEARCH = "SerpAPI"
YAHOO = "Yahoo Finance"

# Shared across routes in this worker. Entries exist only for the three providers.
_blocked_until = {}
_quota_lock = Lock()


def require_key(provider, variable, placeholder):
    key = os.getenv(variable, "").strip()
    if not key or key == placeholder:
        raise HTTPException(503, f"{provider} is not configured.")
    return key


def check_quota(provider):
    with _quota_lock:
        seconds = ceil(_blocked_until.get(provider, 0) - monotonic())
    if seconds > 0:
        raise HTTPException(503, f"{provider} rate limit reached.",
                            headers={"Retry-After": str(seconds)})


def rate_limited(provider, retry_after=None):
    # Without a provider reset time, wait one minute before trying again.
    seconds = 60
    if retry_after:
        try:
            seconds = max(1, int(retry_after))
        except (TypeError, ValueError):
            try:
                reset = parsedate_to_datetime(retry_after)
                seconds = max(1, ceil((reset - datetime.now(timezone.utc)).total_seconds()))
            except (ValueError, TypeError, OverflowError):
                pass
    with _quota_lock:
        _blocked_until[provider] = max(_blocked_until.get(provider, 0), monotonic() + seconds)
    return HTTPException(503, f"{provider} rate limit reached.",
                         headers={"Retry-After": str(seconds)})


def provider_json(provider, url, params):
    check_quota(provider)
    try:
        response = requests.get(url, params=params, timeout=(3, 10))
        if response.status_code == 429:
            raise rate_limited(provider, response.headers.get("Retry-After"))
        if response.status_code in (401, 403):
            raise HTTPException(503, f"{provider} rejected the configured credentials or access level.")
        response.raise_for_status()
        data = response.json()
    except requests.Timeout:
        raise HTTPException(504, f"{provider} took too long to respond. Please try again.") from None
    except (requests.RequestException, ValueError):
        raise HTTPException(502, f"Could not read the response from {provider}.") from None
    if not isinstance(data, dict):
        raise HTTPException(502, f"{provider} returned unexpected data.")
    return data


def alpha_data(function, **params):
    key = require_key(ALPHA, "ALPHA_VANTAGE_API_KEY", "your_alphavantage_api_key")
    data = provider_json(ALPHA, "https://www.alphavantage.co/query",
                         {"function": function, "apikey": key, **params})
    for field in ("Note", "Information", "Error Message"):
        if field not in data:
            continue
        message = str(data[field]).lower()
        if any(term in message for term in ("rate limit", "call frequency", "requests per", "quota")):
            raise rate_limited(ALPHA)
        if any(term in message for term in ("api key", "apikey", "premium", "subscription")):
            raise HTTPException(503, "Alpha Vantage rejected the configured key or access level.")
        raise HTTPException(502, "Alpha Vantage could not fulfill the request.")
    return data
