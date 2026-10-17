"""Ticker search module for Yahoo Finance and SEC company directory."""

import logging
from typing import List, Dict, Any
import requests

from app.terminal.config import get_all_sec_ciks

logger = logging.getLogger(__name__)


def search_yahoo_tickers(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Search for ANY ticker across Yahoo Finance global universe.
    
    Returns list of dicts:
        symbol: ticker symbol (e.g. 'AAPL', 'TSM', 'AMD', 'BTC-USD')
        name: company or asset name
        exchange: exchange code (e.g. 'NASDAQ', 'NYSE', 'CCY')
        type: asset type ('EQUITY', 'ETF', 'INDEX', 'CURRENCY', etc.)
    """
    q_clean = query.strip()
    if not q_clean:
        return []

    results: List[Dict[str, Any]] = []
    seen_symbols = set()

    # 1. Query Yahoo Finance Search API
    try:
        url = f"https://query2.finance.yahoo.com/v1/finance/search?q={requests.utils.quote(q_clean)}&quotesCount={limit}&newsCount=0"
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "application/json"
        }
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            quotes = data.get("quotes", [])
            for item in quotes:
                sym = item.get("symbol")
                if sym and sym not in seen_symbols:
                    seen_symbols.add(sym)
                    results.append({
                        "symbol": sym,
                        "name": item.get("shortname") or item.get("longname") or sym,
                        "exchange": item.get("exchange", ""),
                        "type": item.get("quoteType", "EQUITY")
                    })
    except Exception as e:
        logger.warning(f"Yahoo Finance search failed for '{query}': {e}")

    # 2. Also check local SEC registry for any exact match
    q_upper = q_clean.upper()
    sec_ciks = get_all_sec_ciks()
    if q_upper in sec_ciks and q_upper not in seen_symbols:
        results.insert(0, {
            "symbol": q_upper,
            "name": f"{q_upper} (SEC Registered)",
            "exchange": "US",
            "type": "EQUITY"
        })

    return results[:limit]
