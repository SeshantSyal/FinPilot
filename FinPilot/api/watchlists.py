"""Persistent watchlists and per-symbol quotes for a shared FinPilot instance."""
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, StringConstraints

from api.yahoo import stock_history, stock_info

router = APIRouter(prefix="/api/watchlists", tags=["Watchlists"])
DEFAULT_DB = Path(__file__).resolve().parents[1] / "var" / "watchlists.sqlite3"


class WatchlistCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class WatchlistSummary(BaseModel):
    id: int
    name: str


class Watchlist(WatchlistSummary):
    symbols: list[str]


Symbol = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32,
                                          pattern=r"^[A-Za-z0-9^.=_:-]+$")]


@contextmanager
def database(*, write=False):
    path = Path(os.environ.get("FINPILOT_DB_PATH", DEFAULT_DB))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("CREATE TABLE IF NOT EXISTS watchlists "
                       "(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS watchlist_symbols "
                       "(watchlist_id INTEGER NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE, "
                       "symbol TEXT NOT NULL, PRIMARY KEY (watchlist_id, symbol))")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    except (OSError, sqlite3.OperationalError) as exc:
        raise HTTPException(503, "Watchlist storage is unavailable.") from exc


def read_watchlist(db, watchlist_id):
    row = db.execute("SELECT id, name FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Watchlist not found.")
    rows = db.execute("SELECT symbol FROM watchlist_symbols WHERE watchlist_id = ? ORDER BY symbol",
                      (watchlist_id,))
    return Watchlist(**dict(row), symbols=[item["symbol"] for item in rows])


@router.post("", status_code=201)
def create_watchlist(body: WatchlistCreate) -> Watchlist:
    with database(write=True) as db:
        item = db.execute("INSERT INTO watchlists(name) VALUES (?)", (body.name,))
        return read_watchlist(db, item.lastrowid)


@router.get("")
def list_watchlists() -> list[WatchlistSummary]:
    with database() as db:
        return [WatchlistSummary(**dict(row)) for row in db.execute("SELECT id, name FROM watchlists ORDER BY id")]


@router.get("/{watchlist_id}")
def get_watchlist(watchlist_id: int) -> Watchlist:
    with database() as db:
        return read_watchlist(db, watchlist_id)


@router.put("/{watchlist_id}/symbols/{symbol}")
def add_symbol(watchlist_id: int, symbol: Symbol) -> Watchlist:
    """Save a ticker. Adding the same ticker again returns the existing membership."""
    with database(write=True) as db:
        if db.execute("SELECT 1 FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone() is None:
            raise HTTPException(404, "Watchlist not found.")
        db.execute("INSERT INTO watchlist_symbols VALUES (?, ?) ON CONFLICT DO NOTHING",
                   (watchlist_id, symbol.upper()))
        return read_watchlist(db, watchlist_id)


@router.delete("/{watchlist_id}/symbols/{symbol}")
def remove_symbol(watchlist_id: int, symbol: Symbol) -> Watchlist:
    with database(write=True) as db:
        db.execute("DELETE FROM watchlist_symbols WHERE watchlist_id = ? AND symbol = ?",
                   (watchlist_id, symbol.upper()))
        return read_watchlist(db, watchlist_id)


@router.delete("/{watchlist_id}", status_code=204)
def delete_watchlist(watchlist_id: int) -> Response:
    with database(write=True) as db:
        if db.execute("DELETE FROM watchlists WHERE id = ?", (watchlist_id,)).rowcount == 0:
            raise HTTPException(404, "Watchlist not found.")
    return Response(status_code=204)


@router.get("/{watchlist_id}/quotes")
def watchlist_quotes(watchlist_id: int):
    """Look up each saved ticker. A provider failure is reported alongside that ticker."""
    with database() as db:
        watchlist = read_watchlist(db, watchlist_id)
    quotes = []
    for symbol in watchlist.symbols:
        try:
            info = stock_info(symbol, ("currentPrice", "regularMarketPrice", "currency"))
            price = info.get("currentPrice")
            if price is None:
                price = info.get("regularMarketPrice")
            if price is None:
                raise HTTPException(502, "Yahoo Finance omitted the quote price.")
            quotes.append({"symbol": symbol, "price": price, "currency": info.get("currency")})
        except HTTPException as exc:
            quotes.append({"symbol": symbol, "error": {"status": exc.status_code, "detail": exc.detail}})
    return {"id": watchlist.id, "name": watchlist.name, "quotes": quotes}


@router.get("/{watchlist_id}/performance")
def watchlist_performance(watchlist_id: int, period: Literal["5d", "1mo", "6mo", "1y"] = "1mo"):
    """Rank adjusted close-to-close returns. Highs and lows use Yahoo's daily High and Low."""
    watchlist = get_watchlist(watchlist_id)
    if len(watchlist.symbols) < 2:
        raise HTTPException(422, "Add at least two symbols to compare performance.")

    histories = {}
    errors = []
    for symbol in watchlist.symbols:
        try:
            frame = stock_history(symbol, period, ("Adj Close", "High", "Low"),
                                  interval="1d", auto_adjust=False)
            daily = frame.loc[frame["Adj Close"] > 0].copy()
            daily.index = daily.index.date
            if daily.index.has_duplicates:
                raise HTTPException(502, "Yahoo Finance returned duplicate trading dates.")
            if len(daily) < 2:
                raise HTTPException(422, "Fewer than two usable trading dates.")
            histories[symbol] = daily.sort_index()
        except HTTPException as exc:
            errors.append({"symbol": symbol, "status": exc.status_code, "detail": exc.detail})

    result = {"id": watchlist.id, "name": watchlist.name, "period": period,
              "start_date": None, "end_date": None, "best_performers": [], "stocks": [], "errors": errors}
    if not histories:
        return result

    dates = set.intersection(*(set(frame.index) for frame in histories.values()))
    if len(dates) < 2:
        raise HTTPException(422, "The available stocks have fewer than two shared trading dates.")
    start, end = min(dates), max(dates)
    result.update(start_date=start, end_date=end)
    stocks = result["stocks"]
    for symbol, history in histories.items():
        window = history.loc[start:end]
        first, last = float(window["Adj Close"].iloc[0]), float(window["Adj Close"].iloc[-1])
        stocks.append({
            "symbol": symbol,
            "start_adjusted_close": round(first, 4),
            "end_adjusted_close": round(last, 4),
            "return_pct": round((last / first - 1) * 100, 2),
            "high": float(window["High"].max()),
            "high_date": window["High"].idxmax(),
            "low": float(window["Low"].min()),
            "low_date": window["Low"].idxmin(),
        })
    stocks.sort(key=lambda stock: (-stock["return_pct"], stock["symbol"]))
    if len(stocks) >= 2:
        result["best_performers"] = [s["symbol"] for s in stocks if s["return_pct"] == stocks[0]["return_pct"]]
    return result
