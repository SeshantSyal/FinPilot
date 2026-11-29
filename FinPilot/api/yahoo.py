"""Read Yahoo data and translate provider failures before formatting API responses."""
from contextlib import contextmanager
from math import isfinite
from numbers import Real

import pandas as pd
import requests
import yfinance as yf
from curl_cffi.requests import exceptions as curl_errors
from fastapi import HTTPException
from yfinance.exceptions import YFInvalidPeriodError, YFRateLimitError, YFTickerMissingError

from api.providers import YAHOO, check_quota, rate_limited

# Ask yfinance to propagate errors instead of silently returning an empty frame.
yf.config.debug.hide_exceptions = False


@contextmanager
def yahoo_request(symbol):
    check_quota(YAHOO)
    try:
        yield
    except YFRateLimitError:
        raise rate_limited(YAHOO) from None
    except YFTickerMissingError:
        raise HTTPException(404, f"No data found for {symbol}.") from None
    except YFInvalidPeriodError:
        raise HTTPException(422, "Invalid history period.") from None
    except (TimeoutError, requests.Timeout, curl_errors.Timeout):
        raise HTTPException(504, "Yahoo Finance took too long to respond.") from None
    except Exception as exc:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        if status == 429:
            raise rate_limited(YAHOO, response.headers.get("Retry-After")) from None
        if status == 404:
            raise HTTPException(404, f"No data found for {symbol}.") from None
        raise HTTPException(502, "Could not read data from Yahoo Finance.") from None


TEXT_FIELDS = {"longName", "shortName", "currency", "exchange", "sector", "industry"}


def stock_info(symbol, fields):
    with yahoo_request(symbol):
        info = yf.Ticker(symbol).info
    if not isinstance(info, dict):
        raise HTTPException(502, "Yahoo Finance returned invalid stock information.")
    if not info:
        raise HTTPException(404, f"No data found for {symbol}.")
    if not any(info.get(key) is not None for key in fields):
        raise HTTPException(502, "Yahoo Finance omitted the requested stock fields.")
    for key in fields:
        value = info.get(key)
        if value is None:
            continue
        if key in TEXT_FIELDS:
            valid = isinstance(value, str)
        else:
            valid = isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
        if not valid:
            raise HTTPException(502, "Yahoo Finance returned an invalid stock field.")
    return info


def stock_history(symbol, period, columns, **options):
    with yahoo_request(symbol):
        frame = yf.Ticker(symbol).history(period=period, timeout=10, **options)
    if not isinstance(frame, pd.DataFrame):
        raise HTTPException(502, "Yahoo Finance returned invalid history data.")
    if frame.empty:
        raise HTTPException(404, f"No historical data found for {symbol}")
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.hasnans:
        raise HTTPException(502, "Yahoo Finance returned invalid trading dates.")
    if not set(columns).issubset(frame.columns) or not frame.columns.is_unique:
        raise HTTPException(502, "Yahoo Finance omitted expected historical price columns.")
    # Some trading days lack observations. Only use complete rows for the fields requested.
    frame = frame.dropna(subset=list(columns))
    if frame.empty:
        raise HTTPException(502, "Yahoo Finance returned no usable historical prices.")
    for column in columns:
        if not all(isinstance(v, Real) and not isinstance(v, bool) and isfinite(v) for v in frame[column]):
            raise HTTPException(502, "Yahoo Finance returned invalid historical prices.")
    return frame
