"""Replays empirical historical returns and applies fictional-news effects."""
import math
import time
from datetime import datetime, timezone

from config import SUPPORTED_ASSETS
from database import fetch_all, fetch_one, get_db
from market_data import get_market_data
from news_engine import ensure_daily_news
from price_history import save_price

_IMPACT_BPS = {"low": 5, "medium": 20, "high": 60}


def seed_assets():
    with get_db() as db:
        for symbol, name, category, industry in SUPPORTED_ASSETS:
            db.execute(
                """INSERT OR IGNORE INTO assets(symbol, name, category, industry)
                   VALUES(?, ?, ?, ?)""",
                (symbol, name, category, industry),
            )


def _historical_step_return(bars, step_index):
    if len(bars) < 3:
        return 0.0
    closes = [bar["close"] for bar in bars if bar.get("close") and bar["close"] > 0]
    if len(closes) < 3:
        return 0.0
    # Each real minute advances roughly 72 simulated market minutes.
    stride = 72
    returns = [
        math.log(closes[index] / closes[index - stride])
        for index in range(stride, len(closes))
    ]
    if not returns:
        return 0.0
    return returns[step_index % len(returns)]


def update_market(force=False):
    seed_assets()
    assets = fetch_all("SELECT * FROM assets WHERE active=1 ORDER BY symbol")
    state = fetch_one("SELECT started_at, simulated_day, paused FROM game_state WHERE id=1")
    if state and state["paused"]:
        return {"updated": [], "unavailable": [], "timestamp": datetime.now(timezone.utc).isoformat(), "paused": True}
    day = state["simulated_day"] if state else 1
    ensure_daily_news(day)
    now = time.time()
    now_iso = datetime.fromtimestamp(now, timezone.utc).isoformat()
    elapsed_minutes = int((now - state["started_at"]) // 60) if state else int(now // 60)
    updated = []
    unavailable = []
    for asset in assets:
        data = get_market_data(asset["symbol"])
        if data["price"] is None:
            unavailable.append({"symbol": asset["symbol"], "error": data["error"]})
            continue
        latest = fetch_one(
            """SELECT simulated_price, real_price FROM prices WHERE asset_id=?
               ORDER BY timestamp DESC, id DESC LIMIT 1""",
            (asset["id"],),
        )
        if latest is None:
            simulated = data["price"]
        else:
            # Keep each simulated series tied to its own provider quote and realized history.
            market_return = 0.0
            if latest["real_price"] and data["price"] > 0:
                market_return = math.log(data["price"] / latest["real_price"])
            historical_return = _historical_step_return(data["bars"], elapsed_minutes)
            movement = market_return if abs(market_return) > 1e-10 else historical_return
            simulated = latest["simulated_price"] * math.exp(movement)

            news_rows = fetch_all(
                """SELECT sentiment, impact_level FROM news
                   WHERE affected_symbols LIKE ? AND timestamp>=?""",
                (f'%"{asset["symbol"]}"%', datetime.fromtimestamp(now - 1200, timezone.utc).isoformat()),
            )
            news_return = 0.0
            for item in news_rows:
                direction = 1 if item["sentiment"] == "positive" else -1 if item["sentiment"] == "negative" else 0
                news_return += direction * (_IMPACT_BPS[item["impact_level"]] / 10_000) / 20
            simulated *= math.exp(news_return)
        if math.isfinite(simulated) and simulated > 0:
            save_price(asset["id"], simulated, data["price"], "simulated", now_iso)
            updated.append({"symbol": asset["symbol"], "real_price": data["price"],
                            "simulated_price": simulated, "as_of": data["as_of"]})
    return {"updated": updated, "unavailable": unavailable, "timestamp": now_iso}
