import sqlite3
from contextlib import contextmanager

from config import DATABASE_PATH


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    starting_balance REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    industry TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    timestamp TEXT NOT NULL,
    real_price REAL,
    simulated_price REAL NOT NULL,
    source TEXT NOT NULL,
    UNIQUE(asset_id, timestamp)
);
CREATE INDEX IF NOT EXISTS idx_prices_asset_time ON prices(asset_id, timestamp);
CREATE TABLE IF NOT EXISTS portfolios (
    player_id INTEGER NOT NULL REFERENCES players(id),
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    quantity REAL NOT NULL DEFAULT 0,
    average_cost REAL NOT NULL DEFAULT 0,
    PRIMARY KEY(player_id, asset_id)
);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL REFERENCES players(id),
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    side TEXT NOT NULL CHECK(side IN ('buy', 'sell')),
    quantity REAL NOT NULL,
    price REAL NOT NULL,
    realized_pnl REAL NOT NULL DEFAULT 0,
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_transactions_player_time ON transactions(player_id, timestamp);
CREATE TABLE IF NOT EXISTS news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    headline TEXT NOT NULL,
    body TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    sentiment TEXT NOT NULL CHECK(sentiment IN ('positive', 'negative', 'neutral')),
    impact_level TEXT NOT NULL CHECK(impact_level IN ('low', 'medium', 'high')),
    category TEXT NOT NULL,
    affected_symbols TEXT NOT NULL DEFAULT '[]',
    event_key TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS game_state (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    started_at REAL NOT NULL,
    simulated_day INTEGER NOT NULL DEFAULT 1,
    day_start_value REAL NOT NULL,
    last_tick_at REAL NOT NULL,
    paused INTEGER NOT NULL DEFAULT 0,
    paused_at REAL
);
CREATE TABLE IF NOT EXISTS daily_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    simulated_day INTEGER NOT NULL UNIQUE,
    starting_value REAL NOT NULL,
    ending_value REAL NOT NULL,
    profit_loss REAL NOT NULL,
    percentage_return REAL NOT NULL,
    best_symbol TEXT,
    worst_symbol TEXT,
    important_news TEXT NOT NULL DEFAULT '[]',
    transactions TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
"""


def connect():
    connection = sqlite3.connect(str(DATABASE_PATH), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


@contextmanager
def get_db():
    connection = connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as db:
        db.executescript(SCHEMA)
        columns = {row[1] for row in db.execute("PRAGMA table_info(game_state)").fetchall()}
        if "paused" not in columns:
            db.execute("ALTER TABLE game_state ADD COLUMN paused INTEGER NOT NULL DEFAULT 0")
        if "paused_at" not in columns:
            db.execute("ALTER TABLE game_state ADD COLUMN paused_at REAL")


def fetch_one(query, parameters=()):
    with get_db() as db:
        row = db.execute(query, parameters).fetchone()
        return dict(row) if row else None


def fetch_all(query, parameters=()):
    with get_db() as db:
        return [dict(row) for row in db.execute(query, parameters).fetchall()]


def execute(query, parameters=()):
    with get_db() as db:
        cursor = db.execute(query, parameters)
        return cursor.lastrowid