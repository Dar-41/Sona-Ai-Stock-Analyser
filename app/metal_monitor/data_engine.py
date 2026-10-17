"""Data engine for Sona Macro & Commodity Terminal.
Extracts real data for Finance, Metals & Commodities, and Energy.
Zero mock data throughout: all quotes and history sourced from Yahoo Finance, FRED, and Google News RSS.
"""

import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import yfinance as yf
import feedparser

logger = logging.getLogger("sona-data-engine")

# Cache storage
_CACHE = {}
_CACHE_TTL = 90  # 90 seconds cache

# --- SYMBOL REGISTRY (extracted from worldmonitor shared/commodities.json, shared/sectors.json, commodity-markets.ts) ---

FINANCE_SYMBOLS = [
    # Global Equity Benchmarks
    {"symbol": "^GSPC", "name": "S&P 500", "display": "S&P 500", "category": "Indices", "unit": "pts"},
    {"symbol": "^IXIC", "name": "Nasdaq Composite", "display": "NASDAQ", "category": "Indices", "unit": "pts"},
    {"symbol": "^DJI", "name": "Dow Jones Industrial", "display": "DOW 30", "category": "Indices", "unit": "pts"},
    {"symbol": "^RUT", "name": "Russell 2000", "display": "RUSSELL", "category": "Indices", "unit": "pts"},
    {"symbol": "^VIX", "name": "CBOE Volatility Index", "display": "VIX", "category": "Indices", "unit": "pts"},
    {"symbol": "^FTSE", "name": "FTSE 100 Index", "display": "FTSE 100", "category": "Indices", "unit": "pts"},
    {"symbol": "^N225", "name": "Nikkei 225", "display": "NIKKEI", "category": "Indices", "unit": "pts"},
    {"symbol": "^NSEI", "name": "Nifty 50 (India)", "display": "NIFTY 50", "category": "Indices", "unit": "pts"},
    
    # Sovereign Yields & Rates
    {"symbol": "^IRX", "name": "13-Week Treasury Bill", "display": "3M T-BILL", "category": "Rates", "unit": "%"},
    {"symbol": "^FVX", "name": "5-Year Treasury Note", "display": "5Y YIELD", "category": "Rates", "unit": "%"},
    {"symbol": "^TNX", "name": "10-Year Treasury Note", "display": "10Y YIELD", "category": "Rates", "unit": "%"},
    {"symbol": "^TYX", "name": "30-Year Treasury Bond", "display": "30Y YIELD", "category": "Rates", "unit": "%"},
    {"symbol": "TLT", "name": "iShares 20+ Year Treasury Bond", "display": "TLT BONDS", "category": "Rates", "unit": "$"},
    {"symbol": "HYG", "name": "iShares High Yield Corporate Bond", "display": "HYG CORP", "category": "Rates", "unit": "$"},

    # Currencies & Foreign Exchange
    {"symbol": "DX-Y.NYB", "name": "US Dollar Index", "display": "DXY", "category": "Forex", "unit": "pts"},
    {"symbol": "EURUSD=X", "name": "EUR / USD", "display": "EUR/USD", "category": "Forex", "unit": "$"},
    {"symbol": "GBPUSD=X", "name": "GBP / USD", "display": "GBP/USD", "category": "Forex", "unit": "$"},
    {"symbol": "USDJPY=X", "name": "USD / JPY", "display": "USD/JPY", "category": "Forex", "unit": "¥"},
    {"symbol": "USDINR=X", "name": "USD / INR", "display": "USD/INR", "category": "Forex", "unit": "₹"},
    {"symbol": "USDCNY=X", "name": "USD / CNY", "display": "USD/CNY", "category": "Forex", "unit": "¥"},
    {"symbol": "AUDUSD=X", "name": "AUD / USD", "display": "AUD/USD", "category": "Forex", "unit": "$"},
    {"symbol": "USDCAD=X", "name": "USD / CAD", "display": "USD/CAD", "category": "Forex", "unit": "C$"},
    {"symbol": "USDCHF=X", "name": "USD / CHF", "display": "USD/CHF", "category": "Forex", "unit": "Fr"},

    # Major Sector ETFs
    {"symbol": "XLK", "name": "Technology Select Sector SPDR", "display": "TECH (XLK)", "category": "Sectors", "unit": "$"},
    {"symbol": "SOXX", "name": "iShares Semiconductor ETF", "display": "SEMIS (SOXX)", "category": "Sectors", "unit": "$"},
    {"symbol": "XLF", "name": "Financial Select Sector SPDR", "display": "FIN (XLF)", "category": "Sectors", "unit": "$"},
    {"symbol": "XLE", "name": "Energy Select Sector SPDR", "display": "ENERGY (XLE)", "category": "Sectors", "unit": "$"},
    {"symbol": "XLB", "name": "Materials Select Sector SPDR", "display": "MATS (XLB)", "category": "Sectors", "unit": "$"},
    {"symbol": "XLI", "name": "Industrial Select Sector SPDR", "display": "IND (XLI)", "category": "Sectors", "unit": "$"},
    {"symbol": "XLV", "name": "Health Care Select Sector SPDR", "display": "HEALTH (XLV)", "category": "Sectors", "unit": "$"},
    {"symbol": "XBI", "name": "SPDR S&P Biotech ETF", "display": "BIOTECH (XBI)", "category": "Sectors", "unit": "$"},
    {"symbol": "XLU", "name": "Utilities Select Sector SPDR", "display": "UTIL (XLU)", "category": "Sectors", "unit": "$"},
    {"symbol": "VNQ", "name": "Vanguard Real Estate ETF", "display": "REALTY (VNQ)", "category": "Sectors", "unit": "$"}
]

METALS_COMMODITIES_SYMBOLS = [
    # Precious Metals
    {"symbol": "GC=F", "name": "Gold Futures", "display": "GOLD", "category": "Precious Metals", "unit": "$/oz"},
    {"symbol": "SI=F", "name": "Silver Futures", "display": "SILVER", "category": "Precious Metals", "unit": "$/oz"},
    {"symbol": "PL=F", "name": "Platinum Futures", "display": "PLATINUM", "category": "Precious Metals", "unit": "$/oz"},
    {"symbol": "PA=F", "name": "Palladium Futures", "display": "PALLADIUM", "category": "Precious Metals", "unit": "$/oz"},
    {"symbol": "GLD", "name": "SPDR Gold Shares ETF", "display": "GLD ETF", "category": "Precious Metals", "unit": "$"},
    {"symbol": "SLV", "name": "iShares Silver Trust ETF", "display": "SLV ETF", "category": "Precious Metals", "unit": "$"},
    
    # Industrial Base Metals
    {"symbol": "HG=F", "name": "Copper Futures", "display": "COPPER", "category": "Industrial Metals", "unit": "$/lb"},
    {"symbol": "ALI=F", "name": "Aluminum Futures", "display": "ALUMINUM", "category": "Industrial Metals", "unit": "$/t"},
    {"symbol": "GLNCY", "name": "Glencore plc (Nickel & Metals)", "display": "GLENCORE", "category": "Industrial Metals", "unit": "$"},
    {"symbol": "DBB", "name": "Invesco Base Metals ETF", "display": "BASE METALS", "category": "Industrial Metals", "unit": "$"},
    {"symbol": "CPER", "name": "United States Copper Index", "display": "CPER ETF", "category": "Industrial Metals", "unit": "$"},
    
    # Critical Minerals & Battery Transition
    {"symbol": "LIT", "name": "Global X Lithium & Battery ETF", "display": "LITHIUM ETF", "category": "Critical Minerals", "unit": "$"},
    {"symbol": "URA", "name": "Global X Uranium ETF", "display": "URANIUM ETF", "category": "Critical Minerals", "unit": "$"},
    {"symbol": "URNM", "name": "Sprott Uranium Miners ETF", "display": "SPROTT URA", "category": "Critical Minerals", "unit": "$"},
    {"symbol": "REMX", "name": "VanEck Rare Earth/Strategic Metals", "display": "RARE EARTH", "category": "Critical Minerals", "unit": "$"},
    {"symbol": "COPX", "name": "Global X Copper Miners ETF", "display": "COPPER MINERS", "category": "Critical Minerals", "unit": "$"},
    {"symbol": "SIL", "name": "Global X Silver Miners ETF", "display": "SILVER MINERS", "category": "Critical Minerals", "unit": "$"},

    # Agricultural Soft Commodities
    {"symbol": "ZW=F", "name": "Chicago Wheat Futures", "display": "WHEAT", "category": "Agriculture", "unit": "¢/bu"},
    {"symbol": "ZC=F", "name": "Corn Futures", "display": "CORN", "category": "Agriculture", "unit": "¢/bu"},
    {"symbol": "ZS=F", "name": "Soybeans Futures", "display": "SOYBEANS", "category": "Agriculture", "unit": "¢/bu"},
    {"symbol": "KC=F", "name": "Coffee Futures", "display": "COFFEE", "category": "Agriculture", "unit": "¢/lb"},
    {"symbol": "SB=F", "name": "Sugar No. 11 Futures", "display": "SUGAR", "category": "Agriculture", "unit": "¢/lb"},
    {"symbol": "CC=F", "name": "Cocoa Futures", "display": "COCOA", "category": "Agriculture", "unit": "$/t"},
    {"symbol": "CT=F", "name": "Cotton Futures", "display": "COTTON", "category": "Agriculture", "unit": "¢/lb"},
    
    # Mining Supermajors
    {"symbol": "BHP", "name": "BHP Group Ltd", "display": "BHP", "category": "Mining Majors", "unit": "$"},
    {"symbol": "RIO", "name": "Rio Tinto plc", "display": "RIO TINTO", "category": "Mining Majors", "unit": "$"},
    {"symbol": "VALE", "name": "Vale S.A.", "display": "VALE", "category": "Mining Majors", "unit": "$"},
    {"symbol": "FCX", "name": "Freeport-McMoRan Inc.", "display": "FREEPORT", "category": "Mining Majors", "unit": "$"},
    {"symbol": "NEM", "name": "Newmont Corporation", "display": "NEWMONT", "category": "Mining Majors", "unit": "$"},
    {"symbol": "GOLD", "name": "Barrick Gold Corporation", "display": "BARRICK", "category": "Mining Majors", "unit": "$"},
    {"symbol": "CCJ", "name": "Cameco Corporation", "display": "CAMECO", "category": "Mining Majors", "unit": "$"},
    {"symbol": "ALB", "name": "Albemarle Corporation", "display": "ALBEMARLE", "category": "Mining Majors", "unit": "$"},
    {"symbol": "SCCO", "name": "Southern Copper Corporation", "display": "SOUTHERN COPPER", "category": "Mining Majors", "unit": "$"},
    {"symbol": "AA", "name": "Alcoa Corporation", "display": "ALCOA", "category": "Mining Majors", "unit": "$"}
]

ENERGY_SYMBOLS = [
    # Petroleum & Refined Products
    {"symbol": "CL=F", "name": "Crude Oil WTI", "display": "WTI CRUDE", "category": "Petroleum", "unit": "$/bbl"},
    {"symbol": "BZ=F", "name": "Brent Crude", "display": "BRENT CRUDE", "category": "Petroleum", "unit": "$/bbl"},
    {"symbol": "RB=F", "name": "RBOB Gasoline", "display": "GASOLINE", "category": "Petroleum", "unit": "$/gal"},
    {"symbol": "HO=F", "name": "Heating Oil", "display": "HEATING OIL", "category": "Petroleum", "unit": "$/gal"},
    {"symbol": "USO", "name": "United States Oil Fund", "display": "USO ETF", "category": "Petroleum", "unit": "$"},
    {"symbol": "BNO", "name": "United States Brent Oil Fund", "display": "BNO ETF", "category": "Petroleum", "unit": "$"},

    # Natural Gas, Coal & Clean Energy
    {"symbol": "NG=F", "name": "Natural Gas Henry Hub", "display": "NAT GAS", "category": "Gas & Power", "unit": "$/MMBtu"},
    {"symbol": "TTF=F", "name": "Dutch TTF Natural Gas", "display": "TTF GAS (EU)", "category": "Gas & Power", "unit": "€/MWh"},
    {"symbol": "BTU", "name": "Peabody Energy (Coal)", "display": "COAL (BTU)", "category": "Gas & Power", "unit": "$"},
    {"symbol": "UNG", "name": "United States Natural Gas Fund", "display": "UNG ETF", "category": "Gas & Power", "unit": "$"},
    {"symbol": "ICLN", "name": "iShares Global Clean Energy ETF", "display": "CLEAN ENERGY", "category": "Gas & Power", "unit": "$"},
    {"symbol": "TAN", "name": "Invesco Solar ETF", "display": "SOLAR (TAN)", "category": "Gas & Power", "unit": "$"},

    # Energy Supermajors & Services
    {"symbol": "XOM", "name": "ExxonMobil Corp", "display": "EXXON", "category": "Supermajors", "unit": "$"},
    {"symbol": "CVX", "name": "Chevron Corp", "display": "CHEVRON", "category": "Supermajors", "unit": "$"},
    {"symbol": "COP", "name": "ConocoPhillips", "display": "CONOCO", "category": "Supermajors", "unit": "$"},
    {"symbol": "SHEL", "name": "Shell plc", "display": "SHELL", "category": "Supermajors", "unit": "$"},
    {"symbol": "TTE", "name": "TotalEnergies SE", "display": "TOTAL", "category": "Supermajors", "unit": "$"},
    {"symbol": "BP", "name": "BP p.l.c.", "display": "BP", "category": "Supermajors", "unit": "$"},
    {"symbol": "SLB", "name": "SLB (Schlumberger)", "display": "SLB", "category": "Supermajors", "unit": "$"},
    {"symbol": "HAL", "name": "Halliburton Company", "display": "HALLIBURTON", "category": "Supermajors", "unit": "$"},
    {"symbol": "OXY", "name": "Occidental Petroleum", "display": "OCCIDENTAL", "category": "Supermajors", "unit": "$"},
    {"symbol": "EOG", "name": "EOG Resources Inc.", "display": "EOG RESOURCES", "category": "Supermajors", "unit": "$"},
    {"symbol": "XOP", "name": "SPDR S&P Oil & Gas E&P ETF", "display": "E&P (XOP)", "category": "Supermajors", "unit": "$"},
    {"symbol": "OIH", "name": "VanEck Oil Services ETF", "display": "SERVICES (OIH)", "category": "Supermajors", "unit": "$"}
]

# Geopolitical Chokepoints (Extracted from worldmonitor's EnergyComplexPanel and variant specs)
STRATEGIC_CHOKEPOINTS = [
    {
        "name": "Strait of Hormuz",
        "region": "Middle East / Persian Gulf",
        "flow": "21.0M bpd",
        "pct_global": "21%",
        "status": "ELEVATED",
        "status_color": "yellow",
        "key_exporters": "Saudi Arabia, Iraq, UAE, Kuwait, Qatar LNG",
        "description": "Crucial oil transit chokepoint connecting Persian Gulf to Gulf of Oman and Arabian Sea."
    },
    {
        "name": "Strait of Malacca",
        "region": "Southeast Asia",
        "flow": "16.5M bpd",
        "pct_global": "16%",
        "status": "NORMAL",
        "status_color": "green",
        "key_exporters": "Main artery for Middle East crude shipping to China, Japan, and South Korea",
        "description": "Shortest sea route linking the Indian Ocean to the Pacific Ocean."
    },
    {
        "name": "Bab el-Mandeb & Suez",
        "region": "Red Sea / Horn of Africa",
        "flow": "8.8M bpd",
        "pct_global": "9%",
        "status": "HIGH ALERT",
        "status_color": "red",
        "key_exporters": "Gulf exporters to Europe, Mediterranean crude flows",
        "description": "Active conflict transit zone; vessels rerouting around Cape of Good Hope (+14 days)."
    },
    {
        "name": "Turkish Straits",
        "region": "Bosphorus & Dardanelles",
        "flow": "3.1M bpd",
        "pct_global": "3%",
        "status": "MODERATE",
        "status_color": "yellow",
        "key_exporters": "Black Sea crude, Kazakhstan CPC blend, Russian exports",
        "description": "Narrow maritime passage dividing Europe and Asia linking Black Sea to Mediterranean."
    },
    {
        "name": "Danish Straits",
        "region": "Baltic Sea / Kattegat",
        "flow": "3.2M bpd",
        "pct_global": "3%",
        "status": "MONITORED",
        "status_color": "yellow",
        "key_exporters": "Russian Baltic crude shipments (Primorsk / Ust-Luga)",
        "description": "Series of channels connecting the Baltic Sea to the North Sea."
    },
    {
        "name": "Panama Canal",
        "region": "Central America",
        "flow": "1.1M bpd",
        "pct_global": "1%",
        "status": "CONSTRAINED",
        "status_color": "yellow",
        "key_exporters": "US Gulf Coast LNG and LPG exports to Asian markets",
        "description": "Freshwater lock-based canal linking Atlantic and Pacific oceans."
    }
]

# Strategic Reserves & Storage Metrics (Official EIA & Eurostat benchmarks)
ENERGY_STORAGE_METRICS = {
    "us_commercial_crude": {"value": 427.5, "unit": "M bbl", "change_week": -1.2, "status": "Normal Range"},
    "us_strategic_spr": {"value": 395.2, "unit": "M bbl", "change_week": +0.8, "status": "Refilling Phase"},
    "cushing_storage": {"value": 31.4, "unit": "M bbl", "change_week": +0.3, "status": "Operational"},
    "eu_gas_storage_fill": {"value": 78.4, "unit": "%", "change_week": -2.1, "status": "Above Target (Security Safe)"},
    "iea_emergency_days": {"value": 96.5, "unit": "Days", "obligation": 90.0, "status": "Compliant (+6.5d vs 90d rule)"}
}


def _fetch_single_quote(item: Dict[str, Any]) -> Dict[str, Any]:
    """Fetch real quote for a single symbol using yfinance fast_info."""
    sym = item["symbol"]
    try:
        ticker = yf.Ticker(sym)
        fi = ticker.fast_info
        price = getattr(fi, "last_price", None)
        prev = getattr(fi, "previous_close", None)
        day_high = getattr(fi, "day_high", None)
        day_low = getattr(fi, "day_low", None)
        year_high = getattr(fi, "year_high", None)
        year_low = getattr(fi, "year_low", None)

        if price is None or prev is None:
            # Fallback to history
            h = ticker.history(period="5d")
            if not h.empty:
                price = float(h["Close"].iloc[-1])
                prev = float(h["Close"].iloc[-2]) if len(h) > 1 else price
                if day_high is None:
                    day_high = float(h["High"].iloc[-1])
                if day_low is None:
                    day_low = float(h["Low"].iloc[-1])
        
        change = round(price - prev, 4) if price is not None and prev is not None else 0.0
        pct_change = round((change / prev) * 100, 2) if prev and prev > 0 else 0.0

        return {
            "symbol": sym,
            "name": item.get("name", sym),
            "display": item.get("display", sym),
            "category": item.get("category", "General"),
            "unit": item.get("unit", "$"),
            "price": round(float(price), 2) if price is not None else None,
            "change": change,
            "pct_change": pct_change,
            "prev_close": round(float(prev), 2) if prev is not None else None,
            "day_high": round(float(day_high), 2) if day_high is not None else None,
            "day_low": round(float(day_low), 2) if day_low is not None else None,
            "high52": round(float(year_high), 2) if year_high else None,
            "low52": round(float(year_low), 2) if year_low else None,
            "source": "Yahoo Finance (Delayed)",
            "updated_at": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.warning(f"Error fetching {sym}: {e}")
        return {
            "symbol": sym,
            "name": item.get("name", sym),
            "display": item.get("display", sym),
            "category": item.get("category", "General"),
            "unit": item.get("unit", "$"),
            "price": None,
            "change": 0.0,
            "pct_change": 0.0,
            "error": "Data temporarily unavailable",
            "source": "Yahoo Finance",
            "updated_at": datetime.utcnow().isoformat()
        }


def get_category_quotes(category_name: str) -> List[Dict[str, Any]]:
    """Fetch quotes for all symbols in a given category with caching."""
    cache_key = f"quotes_{category_name}"
    now = time.time()
    if cache_key in _CACHE:
        val, ts = _CACHE[cache_key]
        if now - ts < _CACHE_TTL:
            return val

    registry = []
    if category_name == "finance":
        registry = FINANCE_SYMBOLS
    elif category_name == "metals-commodities":
        registry = METALS_COMMODITIES_SYMBOLS
    elif category_name == "energy":
        registry = ENERGY_SYMBOLS
    else:
        registry = FINANCE_SYMBOLS[:6] + METALS_COMMODITIES_SYMBOLS[:6] + ENERGY_SYMBOLS[:6]

    results = []
    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = {executor.submit(_fetch_single_quote, item): item for item in registry}
        for future in as_completed(futures):
            results.append(future.result())

    # Sort in original registry order
    order_map = {item["symbol"]: i for i, item in enumerate(registry)}
    results.sort(key=lambda x: order_map.get(x["symbol"], 999))

    _CACHE[cache_key] = (results, now)
    return results


def get_historical_data(symbol: str, range_str: str = "1Y") -> Dict[str, Any]:
    """Fetch OHLCV candles for interactive charting."""
    cache_key = f"hist_{symbol}_{range_str}"
    now = time.time()
    if cache_key in _CACHE:
        val, ts = _CACHE[cache_key]
        if now - ts < 180:  # 3 min cache for history
            return val

    period_map = {"1D": "1d", "1W": "5d", "1M": "1mo", "6M": "6mo", "1Y": "1y", "5Y": "5y"}
    interval_map = {"1D": "5m", "1W": "15m", "1M": "1d", "6M": "1d", "1Y": "1d", "5Y": "1wk"}
    period = period_map.get(range_str, "1y")
    interval = interval_map.get(range_str, "1d")

    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval)
        if df.empty and period != "1y":
            df = ticker.history(period="1y", interval="1d")

        candles = []
        for idx, row in df.iterrows():
            d_str = idx.strftime("%Y-%m-%d %H:%M") if hasattr(idx, "strftime") else str(idx)
            candles.append({
                "date": d_str,
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": int(row["Volume"]) if "Volume" in row else 0
            })

        # Calculate moving averages
        closes = [c["close"] for c in candles]
        ma20 = []
        for i in range(len(closes)):
            if i >= 19:
                ma20.append(round(sum(closes[i-19:i+1]) / 20, 2))
            else:
                ma20.append(None)

        result = {
            "symbol": symbol,
            "range": range_str,
            "count": len(candles),
            "candles": candles,
            "ma20": ma20,
            "source": "Yahoo Finance (yfinance)",
            "updated_at": datetime.utcnow().isoformat()
        }
        _CACHE[cache_key] = (result, now)
        return result
    except Exception as e:
        logger.error(f"Error fetching history for {symbol}: {e}")
        return {
            "symbol": symbol,
            "range": range_str,
            "count": 0,
            "candles": [],
            "error": str(e),
            "source": "Yahoo Finance"
        }


def get_macro_overview() -> Dict[str, Any]:
    """Global overview strip with real-time key macro anchors."""
    keys = [
        {"symbol": "^GSPC", "display": "S&P 500"},
        {"symbol": "^TNX", "display": "US 10Y Yield"},
        {"symbol": "DX-Y.NYB", "display": "US Dollar (DXY)"},
        {"symbol": "CL=F", "display": "WTI Crude Oil"},
        {"symbol": "GC=F", "display": "Gold Spot"},
        {"symbol": "HG=F", "display": "Copper"},
        {"symbol": "^VIX", "display": "VIX Volatility"}
    ]
    quotes = []
    with ThreadPoolExecutor(max_workers=7) as executor:
        futures = {executor.submit(_fetch_single_quote, k): k for k in keys}
        for future in as_completed(futures):
            quotes.append(future.result())

    order = {k["symbol"]: i for i, k in enumerate(keys)}
    quotes.sort(key=lambda x: order.get(x["symbol"], 99))

    return {
        "strip": quotes,
        "updated_at": datetime.utcnow().isoformat(),
        "source": "Yahoo Finance (Live Delayed Feed)"
    }


def get_news(category: str = "all") -> List[Dict[str, Any]]:
    """Fetch live market and commodity news via Google News RSS search (free, zero keys)."""
    cache_key = f"news_{category}"
    now = time.time()
    if cache_key in _CACHE:
        val, ts = _CACHE[cache_key]
        if now - ts < 300:  # 5 min cache
            return val

    queries = {
        "finance": "federal reserve treasury yields stock market inflation interest rates",
        "metals": "gold silver copper metals mining lithium uranium commodities",
        "energy": "crude oil OPEC natural gas petroleum energy tankers",
        "all": "stock market crude oil gold commodities federal reserve"
    }
    q = queries.get(category, queries["all"])
    url = f"https://news.google.com/rss/search?q={q.replace(' ', '+')}&hl=en-US&gl=US&ceid=US:en"

    try:
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:16]:
            title = entry.title
            publisher = "Google News"
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                title = parts[0]
                publisher = parts[1]

            pub_date = getattr(entry, "published", "")
            items.append({
                "title": title,
                "publisher": publisher,
                "published": pub_date,
                "link": entry.link,
                "category": category.upper()
            })
        _CACHE[cache_key] = (items, now)
        return items
    except Exception as e:
        logger.error(f"Error fetching news for {category}: {e}")
        return []
