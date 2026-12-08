"""Real-market data adapter. Prices are returned only when a provider supplies them."""
from datetime import datetime, timezone
import threading
import time

import yfinance as yf

from config import MARKET_DATA_CACHE_SECONDS, MARKET_DATA_TIMEOUT_SECONDS

_lock = threading.Lock()
_cache = {}


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _latest_close(frame):
    if frame is None or frame.empty:
        return None
    if "Close" not in frame.columns:
        return None
    values = frame["Close"].dropna()
    if values.empty:
        return None
    return float(values.iloc[-1])


def get_market_data(symbol, period="5d", interval="1m"):
    """Fetch a provider quote and recent bars; cache successful results briefly."""
    cache_key = (symbol, period, interval)
    now = time.monotonic()
    with _lock:
        cached = _cache.get(cache_key)
        if cached and now - cached["cached_at"] < MARKET_DATA_CACHE_SECONDS:
            return dict(cached["data"])
    try:
        history = yf.Ticker(symbol).history(
            period=period,
            interval=interval,
            auto_adjust=False,
            timeout=MARKET_DATA_TIMEOUT_SECONDS,
        )
        price = _latest_close(history)
        if price is None or price <= 0:
            return {"symbol": symbol, "price": None, "bars": [], "as_of": None,
                    "error": "The market data provider returned no recent quote."}
        bars = []
        for timestamp, row in history.tail(120).iterrows():
            try:
                close_value = float(row.get("Close"))
                if close_value > 0:
                    bars.append({"timestamp": timestamp.isoformat(), "close": close_value})
            except (TypeError, ValueError):
                continue
        result = {"symbol": symbol, "price": price, "bars": bars,
                  "as_of": _utc_now(), "error": None}
        with _lock:
            _cache[cache_key] = {"cached_at": now, "data": result}
        return result
    except Exception as exc:
        return {"symbol": symbol, "price": None, "bars": [], "as_of": None,
                "error": f"Market data unavailable: {exc}"}


def search_investments(query, assets):
    needle = query.strip().casefold()
    if not needle:
        return assets
    return [
        asset for asset in assets
        if needle in asset["symbol"].casefold()
        or needle in asset["name"].casefold()
        or needle in asset["category"].casefold()
        or needle in asset["industry"].casefold()
    ]


def get_historical_data(symbol, period="1mo", interval="1d"):
    try:
        frame = yf.Ticker(symbol).history(
            period=period,
            interval=interval,
            auto_adjust=False,
            timeout=MARKET_DATA_TIMEOUT_SECONDS,
        )
        result = []
        for timestamp, row in frame.iterrows():
            try:
                value = float(row.get("Close"))
                if value > 0:
                    result.append({"timestamp": timestamp.isoformat(), "close": value})
            except (TypeError, ValueError):
                continue
        if not result:
            return {"bars": [], "error": "The market data provider returned no historical prices."}
        return {"bars": result, "error": None}
    except Exception as exc:
        return {"bars": [], "error": f"Historical market data unavailable: {exc}"}