import json
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask, jsonify, render_template, request, send_from_directory

from config import BASE_DIR, FLASK_SECRET_KEY, PRICE_UPDATE_INTERVAL, SECONDS_PER_SIMULATED_DAY
from daily_report import list_daily_reports
from database import fetch_all, fetch_one, init_db
from game_clock import get_clock_state, initialize_clock, sync_clock, toggle_clock
from market_data import get_historical_data, search_investments
from market_engine import seed_assets, update_market
from news_engine import ensure_daily_news, list_news
from portfolio import ensure_player, get_portfolio_summary, portfolio_value_at
from price_history import get_history
from trading import trade

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
_scheduler = None


def _asset_rows():
    state = fetch_one("SELECT started_at, simulated_day FROM game_state WHERE id=1")
    day_start = None
    if state:
        day_start = datetime.fromtimestamp(
            state["started_at"] + (state["simulated_day"] - 1) * SECONDS_PER_SIMULATED_DAY,
            timezone.utc,
        ).isoformat()
    assets = fetch_all(
        """SELECT a.*,
            (SELECT simulated_price FROM prices WHERE asset_id=a.id
             ORDER BY timestamp DESC, id DESC LIMIT 1) AS simulated_price,
            (SELECT real_price FROM prices WHERE asset_id=a.id
             ORDER BY timestamp DESC, id DESC LIMIT 1) AS real_price,
            (SELECT timestamp FROM prices WHERE asset_id=a.id
             ORDER BY timestamp DESC, id DESC LIMIT 1) AS price_timestamp,
            (SELECT simulated_price FROM prices WHERE asset_id=a.id AND timestamp>=?
             ORDER BY timestamp ASC, id ASC LIMIT 1) AS opening_price
           FROM assets a WHERE a.active=1 ORDER BY a.symbol""",
        (day_start or "",),
    )
    for asset in assets:
        opening = asset.pop("opening_price")
        current = asset["simulated_price"]
        asset["daily_change_pct"] = (
            (current / opening - 1) * 100 if current and opening else None
        )
        asset["price_available"] = current is not None
    return assets


def _market_summary(assets):
    symbols = {"S&P 500": "SPY", "Nasdaq": "QQQ", "Bitcoin": "BTC-USD", "Gold": "GC=F"}
    by_symbol = {item["symbol"]: item for item in assets}
    markets = {}
    for name, symbol in symbols.items():
        quote = by_symbol.get(symbol, {})
        markets[name] = {
            "symbol": symbol,
            "price": quote.get("simulated_price"),
            "real_price": quote.get("real_price"),
            "change_pct": quote.get("daily_change_pct"),
        }
    priced = [item for item in assets if item["daily_change_pct"] is not None]
    return {
        "markets": markets,
        "gainers": sorted(priced, key=lambda x: x["daily_change_pct"], reverse=True)[:10],
        "losers": sorted(priced, key=lambda x: x["daily_change_pct"])[:10],
    }


def _portfolio_history(player_id, limit=120):
    times = fetch_all(
        """SELECT timestamp FROM (
             SELECT timestamp FROM prices
             UNION SELECT timestamp FROM transactions WHERE player_id=?
           ) ORDER BY timestamp DESC LIMIT ?""",
        (player_id, limit),
    )[::-1]
    return [
        {"timestamp": row["timestamp"], "value": portfolio_value_at(player_id, row["timestamp"])}
        for row in times
    ]


def create_app(start_scheduler=True):
    app = Flask(__name__, template_folder=str(BASE_DIR), static_folder=None)
    app.secret_key = FLASK_SECRET_KEY
    app.config["JSON_SORT_KEYS"] = False

    init_db()
    seed_assets()
    ensure_player()
    initialize_clock()
    clock = get_clock_state()
    ensure_daily_news(clock["simulated_day"])

    @app.get("/")
    def dashboard():
        return render_template("index.html")

    @app.get("/marketplace")
    def marketplace():
        return render_template("marketplace.html")

    @app.get("/portfolio")
    def portfolio_page():
        return render_template("portfolio.html")

    @app.get("/news")
    def news_page():
        return render_template("news.html")

    @app.get("/style.css")
    def stylesheet():
        return send_from_directory(str(BASE_DIR), "style.css")

    @app.get("/script.js")
    def frontend_script():
        return send_from_directory(str(BASE_DIR), "script.js")

    @app.get("/api/summary")
    def api_summary():
        player = ensure_player()
        assets = _asset_rows()
        return jsonify({
            "portfolio": get_portfolio_summary(player["id"]),
            "clock": sync_clock(),
            **_market_summary(assets),
            "news": list_news(limit=5),
        })

    @app.get("/api/assets")
    def api_assets():
        assets = _asset_rows()
        category = request.args.get("category", "").strip().lower()
        query = request.args.get("q", "")
        if category and category != "all":
            assets = [asset for asset in assets if asset["category"] == category]
        return jsonify({"assets": search_investments(query, assets)})

    @app.get("/api/search")
    def api_search():
        return jsonify({"results": search_investments(request.args.get("q", ""), _asset_rows())})

    @app.get("/api/prices")
    def api_prices():
        return jsonify({"assets": _asset_rows(), "updated_at": datetime.now(timezone.utc).isoformat()})

    @app.get("/api/portfolio")
    def api_portfolio():
        player = ensure_player()
        return jsonify(get_portfolio_summary(player["id"]))

    @app.get("/api/portfolio/history")
    def api_portfolio_history():
        player = ensure_player()
        return jsonify({"history": _portfolio_history(player["id"])})

    @app.get("/api/clock")
    def api_clock():
        return jsonify(sync_clock())

    @app.post("/api/clock/toggle")
    def api_clock_toggle():
        return jsonify(toggle_clock())

    @app.get("/api/reports")
    def api_reports():
        reports = list_daily_reports(limit=100)
        for report in reports:
            report["important_news"] = json.loads(report["important_news"])
            report["transactions"] = json.loads(report["transactions"])
        return jsonify({"reports": reports})

    @app.get("/api/news")
    def api_news():
        try:
            limit = min(100, max(1, int(request.args.get("limit", 50))))
        except ValueError:
            limit = 50
        return jsonify({"articles": list_news(
            limit, request.args.get("category"), request.args.get("sentiment"),
            request.args.get("q"), request.args.get("company"),
        )})

    @app.get("/api/history/<path:symbol>")
    def api_history(symbol):
        symbol = symbol.upper()
        asset = fetch_one("SELECT id FROM assets WHERE symbol=? AND active=1", (symbol,))
        if not asset:
            return jsonify({"error": "Investment was not found."}), 404
        local = get_history(symbol, limit=500)
        purchase_timestamp = None
        if request.args.get("since_purchase") == "true":
            player = ensure_player()
            trades = fetch_all(
                """SELECT side, quantity, timestamp FROM transactions
                   WHERE player_id=? AND asset_id=? ORDER BY timestamp""",
                (player["id"], asset["id"]),
            )
            quantity = 0.0
            for item in trades:
                if item["side"] == "buy":
                    if quantity <= 1e-10:
                        purchase_timestamp = item["timestamp"]
                    quantity += item["quantity"]
                else:
                    quantity = max(0.0, quantity - item["quantity"])
                    if quantity <= 1e-10:
                        purchase_timestamp = None
            if purchase_timestamp:
                local = [row for row in local if row["timestamp"] >= purchase_timestamp]
        else:
            historical = get_historical_data(symbol, period=request.args.get("period", "1mo"))
            real = historical["bars"]
        if request.args.get("since_purchase") == "true":
            real = []
            history_error = None
        else:
            history_error = historical["error"]
        return jsonify({
            "symbol": symbol,
            "purchase_timestamp": purchase_timestamp,
            "real_history_error": history_error,
            "simulated": [
                {"timestamp": row["timestamp"], "price": row["simulated_price"]}
                for row in local
            ],
            "real": [{"timestamp": row["timestamp"], "price": row["close"]} for row in real],
        })

    @app.get("/api/transactions")
    def api_transactions():
        player = ensure_player()
        return jsonify({"transactions": fetch_all(
            """SELECT t.id, a.symbol, a.name, t.side, t.quantity, t.price, t.realized_pnl, t.timestamp
               FROM transactions t JOIN assets a ON a.id=t.asset_id
               WHERE t.player_id=? ORDER BY t.timestamp DESC LIMIT 100""",
            (player["id"],),
        )})

    @app.post("/api/trade")
    def api_trade():
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return jsonify({"error": "A JSON object is required."}), 400
        player = ensure_player()
        try:
            result = trade(
                player["id"], payload.get("symbol", ""),
                payload.get("side", ""), payload.get("quantity"),
            )
            result["portfolio"] = get_portfolio_summary(player["id"])
            return jsonify(result)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception:
            logger.exception("Trade request failed")
            return jsonify({"error": "The trade could not be completed. Please retry."}), 500

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint or resource not found."}), 404
        return "Page not found", 404

    @app.errorhandler(500)
    def internal_error(error):
        logger.exception("Unhandled application error", exc_info=error)
        if request.path.startswith("/api/"):
            return jsonify({"error": "An internal server error occurred."}), 500
        return "An internal server error occurred.", 500

    if start_scheduler:
        global _scheduler
        if _scheduler is None or not _scheduler.running:
            _scheduler = BackgroundScheduler(daemon=True, timezone="UTC")
            _scheduler.add_job(
                sync_clock, "interval", seconds=5, id="game-clock",
                max_instances=1, coalesce=True, replace_existing=True,
            )
            _scheduler.add_job(
                update_market, "interval", seconds=PRICE_UPDATE_INTERVAL,
                id="market-update", max_instances=1, coalesce=True,
                replace_existing=True, next_run_time=datetime.now(timezone.utc),
            )
            _scheduler.start()
    return app


app = create_app(start_scheduler=False)


if __name__ == "__main__":
    app = create_app(start_scheduler=True)
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)