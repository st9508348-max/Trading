from datetime import datetime, timezone

from database import fetch_all, fetch_one, get_db


def save_price(asset_id, simulated_price, real_price=None, source="simulation", timestamp=None):
    stamp = timestamp or datetime.now(timezone.utc).isoformat()
    with get_db() as db:
        db.execute(
            """INSERT INTO prices(asset_id, timestamp, real_price, simulated_price, source)
               VALUES(?, ?, ?, ?, ?)
               ON CONFLICT(asset_id, timestamp) DO UPDATE SET
               real_price=excluded.real_price, simulated_price=excluded.simulated_price,
               source=excluded.source""",
            (asset_id, stamp, real_price, simulated_price, source),
        )


def latest_price(asset_id):
    return fetch_one(
        """SELECT asset_id, timestamp, real_price, simulated_price, source
           FROM prices WHERE asset_id=? ORDER BY timestamp DESC, id DESC LIMIT 1""",
        (asset_id,),
    )


def get_history(symbol, limit=500):
    return fetch_all(
        """SELECT p.timestamp, p.real_price, p.simulated_price, p.source
           FROM prices p JOIN assets a ON a.id=p.asset_id
           WHERE a.symbol=? ORDER BY p.timestamp DESC LIMIT ?""",
        (symbol, limit),
    )[::-1]


def performance_since(player_id, asset_id, purchase_time):
    current = latest_price(asset_id)
    purchase = fetch_one(
        """SELECT price FROM transactions WHERE player_id=? AND asset_id=?
           AND side='buy' AND timestamp>=? ORDER BY timestamp LIMIT 1""",
        (player_id, asset_id, purchase_time),
    )
    if not purchase or not current or purchase["price"] <= 0:
        return None
    value = current["simulated_price"]
    return {
        "purchase_price": purchase["price"],
        "current_price": value,
        "profit_loss": value - purchase["price"],
        "percentage_return": (value / purchase["price"] - 1) * 100,
    }