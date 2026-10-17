"""FastAPI Router for Sona AI Metal Monitor & Macro Terminal."""

import logging
from typing import Optional
from fastapi import APIRouter, Query, HTTPException

from app.metal_monitor.data_engine import (
    get_category_quotes,
    get_historical_data,
    get_macro_overview,
    get_news,
    STRATEGIC_CHOKEPOINTS,
    ENERGY_STORAGE_METRICS,
    FINANCE_SYMBOLS,
    METALS_COMMODITIES_SYMBOLS,
    ENERGY_SYMBOLS,
)

logger = logging.getLogger("sona-metal-monitor-router")
router = APIRouter(tags=["metal-monitor"])


@router.get("/overview")
def read_overview():
    """Global macro anchors strip (DXY, 10Y Yield, WTI, Gold, S&P 500, Copper, VIX)."""
    return get_macro_overview()


@router.get("/finance")
def read_finance():
    """Global finance benchmarks: equity indices, yield curve rates, forex currency pairs, and sector ETFs."""
    quotes = get_category_quotes("finance")
    return {
        "category": "finance",
        "title": "Global Financial Markets & Sovereigns",
        "quotes": quotes,
        "count": len(quotes),
        "source": "Yahoo Finance (Delayed)"
    }


@router.get("/metals-commodities")
def read_metals_commodities():
    """Metals & Commodities: precious metals, industrial metals, battery/critical minerals, agriculture, and mining giants."""
    quotes = get_category_quotes("metals-commodities")
    
    # Calculate Gold/Silver ratio
    gold = next((q["price"] for q in quotes if q["symbol"] == "GC=F" and q["price"]), None)
    silver = next((q["price"] for q in quotes if q["symbol"] == "SI=F" and q["price"]), None)
    gold_silver_ratio = round(gold / silver, 2) if gold and silver and silver > 0 else None

    # Calculate Copper/Gold growth ratio indicator
    copper = next((q["price"] for q in quotes if q["symbol"] == "HG=F" and q["price"]), None)
    copper_gold_ratio = round((copper * 1000) / gold, 4) if copper and gold and gold > 0 else None

    return {
        "category": "metals-commodities",
        "title": "Global Metals, Critical Minerals & Commodities",
        "quotes": quotes,
        "count": len(quotes),
        "ratios": {
            "gold_silver_ratio": gold_silver_ratio,
            "copper_gold_ratio": copper_gold_ratio
        },
        "source": "Yahoo Finance & Commodity Exchanges"
    }


@router.get("/energy")
def read_energy():
    """Energy Complex: WTI, Brent, NatGas, Gasoline, Coal, Energy Supermajors, Storage & Chokepoint risk radar."""
    quotes = get_category_quotes("energy")
    
    # Calculate Brent/WTI spread
    wti = next((q["price"] for q in quotes if q["symbol"] == "CL=F" and q["price"]), None)
    brent = next((q["price"] for q in quotes if q["symbol"] == "BZ=F" and q["price"]), None)
    brent_wti_spread = round(brent - wti, 2) if brent and wti else None

    return {
        "category": "energy",
        "title": "Global Energy Complex & Security Radar",
        "quotes": quotes,
        "count": len(quotes),
        "spreads": {
            "brent_wti_spread": brent_wti_spread
        },
        "chokepoints": STRATEGIC_CHOKEPOINTS,
        "storage": ENERGY_STORAGE_METRICS,
        "source": "Yahoo Finance, EIA & Eurostat Benchmarks"
    }


@router.get("/history/{symbol}")
def read_history(symbol: str, range: str = Query("1Y", pattern="^(1D|1W|1M|6M|1Y|5Y)$")):
    """Historical OHLCV candles and moving averages for interactive Canvas/SVG charts."""
    return get_historical_data(symbol, range)


@router.get("/search")
def search_assets(q: str = Query(..., min_length=1)):
    """Search for any symbol across the integrated catalog."""
    q_lower = q.lower().strip()
    all_symbols = FINANCE_SYMBOLS + METALS_COMMODITIES_SYMBOLS + ENERGY_SYMBOLS
    matches = []
    seen = set()
    for s in all_symbols:
        if s["symbol"] in seen:
            continue
        if q_lower in s["symbol"].lower() or q_lower in s["name"].lower() or q_lower in s["display"].lower():
            matches.append(s)
            seen.add(s["symbol"])
            if len(matches) >= 12:
                break
    return matches


@router.get("/news")
def read_news(category: str = Query("all")):
    """Fetch live news for finance, metals, or energy."""
    articles = get_news(category)
    return {
        "category": category,
        "articles": articles,
        "count": len(articles),
        "source": "Google News RSS Search (Free Live Feed)"
    }
