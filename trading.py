from datetime import datetime, timezone
import math

from database import get_db
from portfolio import get_cash


def trade(player_id, symbol, side, quantity):
    side = str(side).lower()
    symbol = str(symbol).strip().upper()
    if not symbol:
        raise ValueError("An investment symbol is required.")
    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValueError("Quantity must be a positive number.")
    if side not in ("buy", "sell"):
        raise ValueError("Side must be buy or sell.")
    if not math.isfinite(quantity) or quantity <= 0 or quantity > 1_000_000_000:
        raise ValueError("Quantity must be a positive, finite number.")

    with get_db() as db:
        asset = db.execute("SELECT * FROM assets WHERE symbol=? AND active=1", (symbol.upper(),)).fetchone()
        if not asset:
            raise ValueError("Investment was not found.")
        price_row = db.execute(
            "SELECT simulated_price FROM prices WHERE asset_id=? ORDER BY timestamp DESC, id DESC LIMIT 1",
            (asset["id"],),
        ).fetchone()
        if not price_row:
            raise ValueError("A verified market price is not available for this investment yet.")
        price = float(price_row["simulated_price"])
        position = db.execute(
            "SELECT quantity, average_cost FROM portfolios WHERE player_id=? AND asset_id=?",
            (player_id, asset["id"]),
        ).fetchone()
        old_quantity = float(position["quantity"]) if position else 0.0
        old_cost = float(position["average_cost"]) if position else 0.0
        realized_pnl = 0.0

        if side == "buy":
            cash = get_cash(player_id)
            if quantity * price > cash + 1e-8:
                raise ValueError("Not enough available cash for this purchase.")
            average_cost = ((old_quantity * old_cost) + (quantity * price)) / (old_quantity + quantity)
            new_quantity = old_quantity + quantity
        else:
            if quantity > old_quantity + 1e-10:
                raise ValueError("You cannot sell more than the quantity you own.")
            new_quantity = max(0.0, old_quantity - quantity)
            realized_pnl = (price - old_cost) * quantity
            average_cost = old_cost if new_quantity > 0 else 0.0

        stamp = datetime.now(timezone.utc).isoformat()
        db.execute(
            """INSERT INTO portfolios(player_id, asset_id, quantity, average_cost)
               VALUES(?, ?, ?, ?)
               ON CONFLICT(player_id, asset_id) DO UPDATE SET
               quantity=excluded.quantity, average_cost=excluded.average_cost""",
            (player_id, asset["id"], new_quantity, average_cost),
        )
        cursor = db.execute(
            """INSERT INTO transactions(player_id, asset_id, side, quantity, price, realized_pnl, timestamp)
               VALUES(?, ?, ?, ?, ?, ?, ?)""",
            (player_id, asset["id"], side, quantity, price, realized_pnl, stamp),
        )
        return {
            "transaction_id": cursor.lastrowid,
            "symbol": asset["symbol"],
            "side": side,
            "quantity": quantity,
            "price": price,
            "total": quantity * price,
            "realized_pnl": realized_pnl,
            "timestamp": stamp,
        }