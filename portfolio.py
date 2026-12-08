from config import STARTING_BALANCE
from database import fetch_all, fetch_one, get_db

PLAYER_NAME = "Player"


def ensure_player():
    from datetime import datetime, timezone

    with get_db() as db:
        db.execute(
            "INSERT OR IGNORE INTO players(username, starting_balance, created_at) VALUES(?, ?, ?)",
            (PLAYER_NAME, STARTING_BALANCE, datetime.now(timezone.utc).isoformat()),
        )
        return dict(db.execute("SELECT * FROM players WHERE username=?", (PLAYER_NAME,)).fetchone())


def get_player():
    return fetch_one("SELECT * FROM players WHERE username=?", (PLAYER_NAME,))


def get_cash(player_id):
    starting = fetch_one("SELECT starting_balance FROM players WHERE id=?", (player_id,))
    if not starting:
        raise ValueError("Player does not exist.")
    buys = fetch_one(
        """SELECT COALESCE(SUM(quantity * price), 0) AS total FROM transactions
           WHERE player_id=? AND side='buy'""", (player_id,)
    )["total"]
    sells = fetch_one(
        """SELECT COALESCE(SUM(quantity * price), 0) AS total FROM transactions
           WHERE player_id=? AND side='sell'""", (player_id,)
    )["total"]
    return float(starting["starting_balance"] - buys + sells)


def get_positions(player_id):
    return fetch_all(
        """SELECT p.asset_id, p.quantity, p.average_cost, a.symbol, a.name,
                  a.category, a.industry,
                  (SELECT simulated_price FROM prices WHERE asset_id=a.id
                   ORDER BY timestamp DESC, id DESC LIMIT 1) AS current_price
           FROM portfolios p JOIN assets a ON a.id=p.asset_id
           WHERE p.player_id=? AND p.quantity > 0 ORDER BY a.symbol""",
        (player_id,),
    )


def get_portfolio_summary(player_id):
    cash = get_cash(player_id)
    positions = get_positions(player_id)
    invested = 0.0
    market_value = 0.0
    unpriced_positions = []
    for position in positions:
        current = position["current_price"]
        invested += position["quantity"] * position["average_cost"]
        if current is None:
            unpriced_positions.append(position["symbol"])
            position["market_value"] = None
            position["profit_loss"] = None
            position["percentage_return"] = None
            continue
        market_value += position["quantity"] * current
        position["market_value"] = position["quantity"] * current
        position["profit_loss"] = position["market_value"] - position["quantity"] * position["average_cost"]
        position["percentage_return"] = (
            position["profit_loss"] / (position["quantity"] * position["average_cost"]) * 100
            if position["average_cost"] > 0 else 0
        )
    player = fetch_one("SELECT starting_balance FROM players WHERE id=?", (player_id,))
    valuation_complete = not unpriced_positions
    total = cash + market_value if valuation_complete else None
    return {
        "cash": cash,
        "invested": invested,
        "market_value": market_value if valuation_complete else None,
        "total_value": total,
        "profit_loss": total - player["starting_balance"] if total is not None else None,
        "percentage_return": (total / player["starting_balance"] - 1) * 100 if total is not None else None,
        "valuation_complete": valuation_complete,
        "unpriced_positions": unpriced_positions,
        "positions": positions,
    }


def portfolio_value_at(player_id, timestamp=None):
    cash = get_cash(player_id)
    if timestamp is not None:
        player = fetch_one("SELECT starting_balance FROM players WHERE id=?", (player_id,))
        totals = fetch_one(
            """SELECT
                 COALESCE(SUM(CASE WHEN side='buy' THEN quantity * price ELSE 0 END), 0) AS buys,
                 COALESCE(SUM(CASE WHEN side='sell' THEN quantity * price ELSE 0 END), 0) AS sells
               FROM transactions WHERE player_id=? AND timestamp<=?""",
            (player_id, timestamp),
        )
        cash = player["starting_balance"] - totals["buys"] + totals["sells"]
        positions = fetch_all(
            """SELECT t.asset_id,
                  SUM(CASE WHEN t.side='buy' THEN t.quantity ELSE -t.quantity END) AS quantity,
                  (SELECT simulated_price FROM prices WHERE asset_id=t.asset_id AND timestamp<=?
                   ORDER BY timestamp DESC, id DESC LIMIT 1) AS price
               FROM transactions t WHERE t.player_id=? AND t.timestamp<=?
               GROUP BY t.asset_id HAVING quantity>0""",
            (timestamp, player_id, timestamp),
        )
    else:
        positions = fetch_all(
            """SELECT p.quantity, a.id AS asset_id,
                      (SELECT simulated_price FROM prices WHERE asset_id=a.id
                       ORDER BY timestamp DESC, id DESC LIMIT 1) AS price
               FROM portfolios p JOIN assets a ON a.id=p.asset_id
               WHERE p.player_id=? AND p.quantity > 0""",
            (player_id,),
        )
    if any(row["price"] is None for row in positions):
        return None
    return cash + sum(row["quantity"] * row["price"] for row in positions)