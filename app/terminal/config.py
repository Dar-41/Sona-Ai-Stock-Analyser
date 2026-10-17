"""Configuration and dynamic SEC CIK resolution for Sona Ai Terminal."""

import os
import json
import logging
import requests

logger = logging.getLogger(__name__)

# Base popular universe pre-configured for instant access
TICKER_UNIVERSE = [
    # Mega-cap Tech & High Volume
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "TSM", "AVGO", "AMD",
    "NFLX", "PLTR", "INTC", "CSCO", "ORCL", "CRM", "ADBE", "QCOM", "IBM", "TXN",
    # Finance
    "JPM", "V", "MA", "BAC", "WFC", "MS", "GS", "BLK", "C", "AXP",
    # Healthcare & Pharma
    "LLY", "UNH", "JNJ", "ABBV", "MRK", "PFE", "TMO", "ABT", "DHR", "BMY",
    # Consumer & Retail
    "WMT", "COST", "HD", "PG", "KO", "PEP", "NKE", "MCD", "DIS", "SBUX",
    # Energy & Industrial
    "XOM", "CVX", "COP", "CAT", "GE", "BA", "HON", "UPS", "UNP", "LMT",
    # Major ETFs & Benchmarks
    "SPY", "QQQ", "DIA", "IWM", "VOO", "VTI", "SOXX", "SMH", "XLF", "XLK"
]

# Market overview benchmark tickers for MKTS tab
MARKET_TICKERS = ["SPY", "QQQ", "DIA", "IWM", "^VIX"]

# Default active watchlist
DEFAULT_WATCHLIST = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM", "V", "SPY", "QQQ"]

# Fallback SEC EDGAR CIK Mapping (10 digits zero-padded)
BASE_CIK_MAPPING = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "NVDA": "0001045810",
    "AMZN": "0001018724",
    "GOOGL": "0001652044",
    "META": "0001326801",
    "TSLA": "0001318605",
    "JPM": "0000019617",
    "V": "0001403161",
    "SPY": "0000884394",
    "QQQ": "0001067839",
    "AMD": "0000002488",
    "NFLX": "0001065280",
    "PLTR": "0001321655",
    "DIS": "0001744489",
    "TSM": "0001046179",
    "WMT": "0000104169",
    "COST": "0000909832",
    "XOM": "0000034088",
    "LLY": "0000059478",
    "AVGO": "0001730168"
}

# Cache file for full SEC company tickers JSON (over 10,000 public companies)
SEC_TICKERS_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sec_company_tickers.json")
_DYNAMIC_CIK_CACHE = None

SEC_HEADERS = {
    "User-Agent": "SonaAiTerminal research@sona-terminal.local",
    "Accept-Encoding": "gzip, deflate",
    "Host": "data.sec.gov"
}

FRED_SERIES = {
    "DFF": "Federal Funds Effective Rate",
    "DGS3MO": "3-Month Treasury Constant Maturity Rate",
    "DGS2": "2-Year Treasury Constant Maturity Rate",
    "DGS10": "10-Year Treasury Constant Maturity Rate",
    "CPIAUCSL": "Consumer Price Index for All Urban Consumers (CPI)",
    "UNRATE": "Unemployment Rate"
}

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sona_terminal.db")
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)


def get_all_sec_ciks() -> dict:
    """Load or fetch the complete SEC company_tickers directory (10,000+ companies)."""
    global _DYNAMIC_CIK_CACHE
    if _DYNAMIC_CIK_CACHE is not None:
        return _DYNAMIC_CIK_CACHE

    _DYNAMIC_CIK_CACHE = dict(BASE_CIK_MAPPING)

    # 1. Try reading from local cache file
    if os.path.exists(SEC_TICKERS_CACHE_FILE):
        try:
            with open(SEC_TICKERS_CACHE_FILE, "r") as f:
                data = json.load(f)
                for entry in data.values():
                    t = entry.get("ticker", "").upper()
                    c = entry.get("cik_str")
                    if t and c:
                        _DYNAMIC_CIK_CACHE[t] = str(c).zfill(10)
                logger.info(f"Loaded {len(_DYNAMIC_CIK_CACHE)} SEC CIK mappings from local file.")
                return _DYNAMIC_CIK_CACHE
        except Exception as e:
            logger.warning(f"Failed to read local SEC cache: {e}")

    # 2. Fetch from SEC EDGAR if not cached locally
    try:
        headers = {"User-Agent": "SonaAiTerminal research@sona-terminal.local", "Accept-Encoding": "gzip, deflate"}
        resp = requests.get("https://www.sec.gov/files/company_tickers.json", headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            with open(SEC_TICKERS_CACHE_FILE, "w") as f:
                json.dump(data, f)
            for entry in data.values():
                t = entry.get("ticker", "").upper()
                c = entry.get("cik_str")
                if t and c:
                    _DYNAMIC_CIK_CACHE[t] = str(c).zfill(10)
            logger.info(f"Downloaded and cached {len(_DYNAMIC_CIK_CACHE)} SEC CIK mappings.")
    except Exception as e:
        logger.warning(f"Could not download SEC company_tickers: {e}")

    return _DYNAMIC_CIK_CACHE


def get_cik_for_ticker(ticker: str) -> str:
    """Resolve 10-digit CIK for ANY ticker in the US markets."""
    ticker_clean = ticker.strip().upper()
    all_ciks = get_all_sec_ciks()
    if ticker_clean in all_ciks:
        return all_ciks[ticker_clean]
    # Check without hyphens or dots (e.g., BRK-B -> BRK.B or BRKB)
    alt = ticker_clean.replace("-", "").replace(".", "")
    for k, v in all_ciks.items():
        if k.replace("-", "").replace(".", "") == alt:
            return v
    return None
