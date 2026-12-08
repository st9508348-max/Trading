import json
from datetime import datetime, timezone

from database import fetch_all, get_db
from portfolio import portfolio_value_at


def create_daily_report(player_id, day, starting_value, start_timestamp, end_timestamp):
    ending_value = portfolio_value_at(player_id, end_timestamp)
    if ending_value is None:
        raise ValueError("Cannot create a daily report while an owned position has no verified price mark.")
    positions = fetch_all(
        """SELECT a.symbol,
                  (SELECT simulated_price FROM prices WHERE asset_id=a.id
                   AND timestamp<=? ORDER BY timestamp DESC, id DESC LIMIT 1) AS end_price,
                  (SELECT simulated_price FROM prices WHERE asset_id=a.id
                   AND timestamp>? AND timestamp<=? ORDER BY timestamp ASC, id ASC LIMIT 1) AS start_price
           FROM assets a
           WHERE EXISTS (
               SELECT 1 FROM portfolios p WHERE p.player_id=? AND p.asset_id=a.id AND p.quantity>0
           ) OR EXISTS (
               SELECT 1 FROM transactions t WHERE t.player_id=? AND t.asset_id=a.id
               AND t.timestamp>? AND t.timestamp<=?
           )""",
        (end_timestamp, start_timestamp, end_timestamp, player_id, player_id, start_timestamp, end_timestamp),
    )
    changes = []
    for row in positions:
        if row["start_price"] and row["end_price"]:
            changes.append((row["symbol"], row["end_price"] / row["start_price"] - 1))
    changes.sort(key=lambda item: item[1])
    transactions = fetch_all(
        """SELECT a.symbol, t.side, t.quantity, t.price, t.realized_pnl, t.timestamp
           FROM transactions t JOIN assets a ON a.id=t.asset_id
           WHERE t.player_id=? AND t.timestamp>? AND t.timestamp<=?
           ORDER BY t.timestamp""",
        (player_id, start_timestamp, end_timestamp),
    )
    events = fetch_all(
        """SELECT headline, sentiment, impact_level, affected_symbols
           FROM news WHERE timestamp>? AND timestamp<=? AND impact_level='high'
           ORDER BY timestamp""",
        (start_timestamp, end_timestamp),
    )
    for event in events:
        event["affected_symbols"] = json.loads(event["affected_symbols"])
    pnl = ending_value - starting_value
    percentage = (pnl / starting_value * 100) if starting_value else 0
    report = {
        "simulated_day": day,
        "starting_value": starting_value,
        "ending_value": ending_value,
        "profit_loss": pnl,
        "percentage_return": percentage,
        "best_symbol": changes[-1][0] if changes else None,
        "worst_symbol": changes[0][0] if changes else None,
        "important_news": events,
        "transactions": transactions,
    }
    with get_db() as db:
        db.execute(
            """INSERT OR IGNORE INTO daily_reports
               (simulated_day, starting_value, ending_value, profit_loss, percentage_return,
                best_symbol, worst_symbol, important_news, transactions, created_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                day, starting_value, ending_value, pnl, percentage,
                report["best_symbol"], report["worst_symbol"],
                json.dumps(events), json.dumps(transactions),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
    return report


def list_daily_reports(limit=30):
    return fetch_all(
        """SELECT * FROM daily_reports ORDER BY simulated_day DESC LIMIT ?""",
        (limit,),
    )