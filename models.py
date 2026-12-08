from dataclasses import dataclass


@dataclass
class Player:
    id: int
    username: str
    starting_balance: float
    created_at: str


@dataclass
class Asset:
    id: int
    symbol: str
    name: str
    category: str
    industry: str


@dataclass
class Transaction:
    id: int
    player_id: int
    asset_id: int
    side: str
    quantity: float
    price: float
    realized_pnl: float
    timestamp: str


@dataclass
class PortfolioPosition:
    player_id: int
    asset_id: int
    quantity: float
    average_cost: float


@dataclass
class HistoricalPrice:
    asset_id: int
    timestamp: str
    real_price: float | None
    simulated_price: float
    source: str


@dataclass
class NewsArticle:
    id: int
    headline: str
    body: str
    timestamp: str
    sentiment: str
    impact_level: str
    category: str
    affected_symbols: list[str]


@dataclass
class GameState:
    started_at: float
    simulated_day: int
    day_start_value: float
    last_tick_at: float