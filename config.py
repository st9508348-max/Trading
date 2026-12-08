import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STARTING_BALANCE = 10_000.0
SECONDS_PER_SIMULATED_DAY = 20 * 60
PRICE_UPDATE_INTERVAL = 60
DEFAULT_CURRENCY = "USD"
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "investment_simulator.sqlite3")))
FINANCIAL_API_KEY = os.getenv("FINANCIAL_API_KEY", "")
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "local-development-key-change-me")
MARKET_DATA_CACHE_SECONDS = 60
MARKET_DATA_TIMEOUT_SECONDS = 15
SUPPORTED_ASSETS = [
    ("AAPL", "Apple Inc.", "stock", "Technology"),
    ("MSFT", "Microsoft Corporation", "stock", "Technology"),
    ("NVDA", "NVIDIA Corporation", "stock", "Technology"),
    ("TSLA", "Tesla, Inc.", "stock", "Automotive"),
    ("KO", "The Coca-Cola Company", "stock", "Consumer Staples"),
    ("SPY", "SPDR S&P 500 ETF Trust", "etf", "Broad Market"),
    ("QQQ", "Invesco QQQ Trust", "etf", "Technology"),
    ("BND", "Vanguard Total Bond Market ETF", "bond", "Fixed Income"),
    ("IEF", "iShares 7-10 Year Treasury Bond ETF", "bond", "Fixed Income"),
    ("BTC-USD", "Bitcoin", "cryptocurrency", "Digital Assets"),
    ("ETH-USD", "Ethereum", "cryptocurrency", "Digital Assets"),
    ("GC=F", "Gold Futures", "commodity", "Precious Metals"),
    ("SI=F", "Silver Futures", "commodity", "Precious Metals"),
    ("VNQ", "Vanguard Real Estate ETF", "real_estate", "Real Estate"),
]