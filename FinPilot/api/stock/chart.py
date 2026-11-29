from typing import Literal
from xml.etree import ElementTree as ET

from fastapi import APIRouter, HTTPException, Query, Response

from api.yahoo import stock_history

router = APIRouter()


class SVGImage(Response):
    media_type = "image/svg+xml"


@router.get("", response_class=SVGImage, summary="Chart daily closing prices")
def chart_stock(
    symbol: str = Query(..., min_length=1, max_length=32),
    period: Literal["5d", "1mo", "3mo", "6mo", "1y"] = "1mo",
):
    symbol = symbol.strip().upper()
    if not symbol or not symbol.isprintable():
        raise HTTPException(422, "Enter a stock symbol.")

    prices = stock_history(symbol, period, ("Close",), interval="1d", auto_adjust=False)["Close"].sort_index()
    low, high = float(prices.min()), float(prices.max())
    pad = (high - low) * 0.08 if high > low else max(abs(low) * 0.01, 0.01)
    bottom, top = low - pad, high + pad
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 800 360",
                      role="img", attrib={"aria-labelledby": "title", "font-family": "sans-serif"})
    ET.SubElement(root, "title", id="title").text = f"{symbol} daily closing prices"
    ET.SubElement(root, "rect", width="800", height="360", fill="#f8fafc")

    def label(x, y, value, size=14, anchor="start"):
        ET.SubElement(root, "text", x=str(x), y=str(y), fill="#172b42",
                      attrib={"font-size": str(size), "text-anchor": anchor}).text = value

    label(20, 34, f"{symbol}  /  Daily close", 23)
    label(20, 58, f"{period}  ·  Yahoo Finance  ·  {len(prices)} trading sessions")
    for tick in range(5):
        fraction = tick / 4
        y = 85 + 210 * fraction
        label(91, y + 5, f"{top - fraction * (top - bottom):,.5g}", anchor="end")
        ET.SubElement(root, "line", x1="100", x2="775", y1=str(y), y2=str(y), stroke="#d4dfe7")

    points = []
    for index, price in enumerate(prices):
        x = 437.5 if len(prices) == 1 else 100 + 675 * index / (len(prices) - 1)
        y = 85 + 210 * (top - price) / (top - bottom)
        points.append(f"{x:.2f},{y:.2f}")
    ET.SubElement(root, "polyline", points=" ".join(points), fill="none", stroke="#006e75",
                  attrib={"stroke-width": "3", "stroke-linejoin": "round"})
    ET.SubElement(root, "circle", cx=f"{x:.2f}", cy=f"{y:.2f}", r="4", fill="#006e75")
    if len(prices) == 1:
        label(x, 324, prices.index[0].date().isoformat(), anchor="middle")
    else:
        label(100, 324, prices.index[0].date().isoformat())
        label(775, 324, prices.index[-1].date().isoformat(), anchor="end")
    return SVGImage(ET.tostring(root, encoding="utf-8"))
