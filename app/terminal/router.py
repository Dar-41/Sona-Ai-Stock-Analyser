"""FastAPI application for Sona Ai Terminal."""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, Query, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
import os

from app.terminal.config import TICKER_UNIVERSE, MARKET_TICKERS, DEFAULT_WATCHLIST
from app.terminal.database import (
    init_db, get_db, QuoteCache, HistoricalPriceCache, NewsCache,
    FundamentalsCache, MacroCache, RiskMetricsCache, CorrelationMatrixCache
)
from app.terminal.data_fetchers.macro import get_macro_strip_and_summary
from app.terminal.data_fetchers.search import search_yahoo_tickers
from app.terminal.scheduler import (
    start_scheduler, run_initial_data_sync, ensure_ticker_cached,
    update_market_prices, update_macro_data,
    update_fundamentals_data, update_news_and_sentiment, update_risk_metrics
)

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("sona-terminal")

router = APIRouter(tags=["Terminal"])


# ---------------- API ENDPOINTS (READ ONLY FROM DATABASE) ----------------

@router.get("/universe")
def get_universe(db: Session = Depends(get_db)):
    """Return all tickers available in database plus base universe."""
    db_tickers = [r[0] for r in db.query(QuoteCache.ticker).all()]
    all_tickers = sorted(list(set(TICKER_UNIVERSE + db_tickers)))
    return {
        "universe": all_tickers,
        "default_watchlist": DEFAULT_WATCHLIST,
        "market_indices": MARKET_TICKERS
    }


@router.get("/search")
def search_tickers(q: str = Query(..., min_length=1)):
    """Search for ANY ticker symbol across Yahoo Finance global universe and SEC directory."""
    return search_yahoo_tickers(q, limit=10)


@router.get("/mkts")
def get_market_overview(watchlist: Optional[str] = None, db: Session = Depends(get_db)):
    """MKTS tab: Market indices, custom watchlist, and macro strip."""
    # 1. Market Indices
    indices_data = []
    for ticker in MARKET_TICKERS:
        q = db.query(QuoteCache).filter(QuoteCache.ticker == ticker).first()
        if q:
            indices_data.append({
                "ticker": q.ticker,
                "price": q.price,
                "change": q.change,
                "pct_change": q.pct_change,
                "day_high": q.day_high,
                "day_low": q.day_low,
                "volume": q.volume,
                "label": q.label,
                "source": q.source,
                "updated_at": q.updated_at.isoformat() if q.updated_at else None
            })
        else:
            indices_data.append({
                "ticker": ticker,
                "error": "Data unavailable: Cache empty",
                "label": "delayed",
                "source": "yfinance",
                "updated_at": None
            })

    # 2. Watchlist - Supports ANY Yahoo Finance ticker
    selected_tickers = watchlist.split(",") if watchlist else DEFAULT_WATCHLIST
    valid_tickers = [t.strip().upper() for t in selected_tickers if t.strip()]
    if not valid_tickers:
        valid_tickers = DEFAULT_WATCHLIST

    watchlist_data = []
    for ticker in valid_tickers:
        q = db.query(QuoteCache).filter(QuoteCache.ticker == ticker).first()
        if not q or q.price is None:
            # On-demand fetch and cache for ANY ticker from Yahoo Finance
            if ensure_ticker_cached(ticker):
                q = db.query(QuoteCache).filter(QuoteCache.ticker == ticker).first()

        if q and q.price is not None:
            watchlist_data.append({
                "ticker": q.ticker,
                "price": q.price,
                "change": q.change,
                "pct_change": q.pct_change,
                "day_high": q.day_high,
                "day_low": q.day_low,
                "volume": q.volume,
                "label": q.label,
                "source": q.source,
                "updated_at": q.updated_at.isoformat() if q.updated_at else None
            })
        else:
            watchlist_data.append({
                "ticker": ticker,
                "error": f"Data unavailable: Ticker '{ticker}' not found on Yahoo Finance",
                "label": "delayed",
                "source": "yfinance",
                "updated_at": None
            })

    # 3. Macro Strip (FRED)
    all_macro = {}
    for s_id in ["DFF", "DGS3MO", "DGS2", "DGS10", "CPIAUCSL", "UNRATE"]:
        rows = db.query(MacroCache).filter(MacroCache.series_id == s_id).order_by(MacroCache.date.asc()).all()
        all_macro[s_id] = [{"date": r.date, "value": r.value} for r in rows]

    macro_strip = get_macro_strip_and_summary(all_macro)

    db_tickers = [r[0] for r in db.query(QuoteCache.ticker).all()]
    all_universe = sorted(list(set(TICKER_UNIVERSE + db_tickers)))

    return {
        "market_indices": indices_data,
        "watchlist": watchlist_data,
        "macro_strip": macro_strip,
        "universe": all_universe,
        "updated_at": datetime.utcnow().isoformat(),
        "source": "yfinance & FRED"
    }


@router.get("/quote/{ticker}")
def get_quote_detail(ticker: str, range: str = "1Y", db: Session = Depends(get_db)):
    """QUOTE tab: quote, 50/200 MA, 52w high/low, volume, and historical price candles."""
    ticker_clean = ticker.strip().upper()
    q = db.query(QuoteCache).filter(QuoteCache.ticker == ticker_clean).first()
    
    # Query historical candles
    history_query = db.query(HistoricalPriceCache).filter(
        HistoricalPriceCache.ticker == ticker_clean
    ).order_by(HistoricalPriceCache.date.asc())
    
    all_history = history_query.all()
    if not q or not all_history:
        # Dynamically fetch and cache from Yahoo Finance
        if ensure_ticker_cached(ticker_clean):
            q = db.query(QuoteCache).filter(QuoteCache.ticker == ticker_clean).first()
            all_history = history_query.all()

    if not all_history:
        return {
            "ticker": ticker_clean,
            "error": f"Data unavailable: Ticker '{ticker_clean}' could not be fetched from Yahoo Finance",
            "quote": None,
            "candles": [],
            "source": "yfinance (delayed)",
            "updated_at": datetime.utcnow().isoformat()
        }

    # Filter by range
    now = datetime.utcnow()
    days_map = {
        "1M": 30,
        "6M": 180,
        "1Y": 365,
        "5Y": 365 * 5
    }
    days_limit = days_map.get(range.upper(), 365)
    cutoff_date = (now - timedelta(days=days_limit)).strftime("%Y-%m-%d")

    filtered_records = [r for r in all_history if r.date >= cutoff_date]
    if not filtered_records:
        filtered_records = all_history[-60:]

    candles = [{
        "date": r.date,
        "open": r.open,
        "high": r.high,
        "low": r.low,
        "close": r.close,
        "adj_close": r.adj_close,
        "volume": r.volume
    } for r in filtered_records]

    quote_obj = {
        "ticker": ticker_clean,
        "price": q.price if q else (filtered_records[-1].close if filtered_records else None),
        "change": q.change if q else None,
        "pct_change": q.pct_change if q else None,
        "day_high": q.day_high if q else None,
        "day_low": q.day_low if q else None,
        "volume": q.volume if q else (filtered_records[-1].volume if filtered_records else None),
        "ma50": q.ma50 if q else None,
        "ma200": q.ma200 if q else None,
        "high52": q.high52 if q else None,
        "low52": q.low52 if q else None,
        "label": "delayed",
        "source": "yfinance",
        "updated_at": q.updated_at.isoformat() if q and q.updated_at else datetime.utcnow().isoformat()
    }

    return {
        "ticker": ticker_clean,
        "quote": quote_obj,
        "candles": candles,
        "range": range.upper(),
        "source": "yfinance (delayed)",
        "updated_at": quote_obj["updated_at"]
    }


@router.get("/fundamentals/{ticker}")
def get_fundamentals(ticker: str, db: Session = Depends(get_db)):
    """FA tab: last 8 quarters of revenue, net income, diluted EPS, gross/net margin + SEC filings."""
    ticker_clean = ticker.strip().upper()
    fa = db.query(FundamentalsCache).filter(FundamentalsCache.ticker == ticker_clean).first()

    if not fa or not fa.quarters_json:
        # Dynamically fetch SEC fundamentals
        ensure_ticker_cached(ticker_clean)
        fa = db.query(FundamentalsCache).filter(FundamentalsCache.ticker == ticker_clean).first()

    if not fa or not fa.quarters_json:
        return {
            "ticker": ticker_clean,
            "error": f"Data unavailable: No SEC EDGAR fundamentals found for {ticker_clean}",
            "company_name": ticker_clean,
            "quarters": [],
            "filings": [],
            "source": "SEC EDGAR (data.sec.gov)",
            "updated_at": datetime.utcnow().isoformat()
        }

    quarters = json.loads(fa.quarters_json) if fa.quarters_json else []
    filings = json.loads(fa.filings_json) if fa.filings_json else []

    note = None
    if ticker_clean in ("SPY", "QQQ"):
        note = f"{ticker_clean} is an Exchange Traded Fund (ETF). Corporate income statement facts are not applicable."

    return {
        "ticker": ticker_clean,
        "company_name": fa.company_name or ticker_clean,
        "cik": fa.cik,
        "quarters": quarters,
        "filings": filings,
        "note": note,
        "error": None,
        "source": "SEC EDGAR (data.sec.gov)",
        "updated_at": fa.updated_at.isoformat() if fa.updated_at else datetime.utcnow().isoformat()
    }


@router.get("/risk")
def get_risk_metrics(watchlist: Optional[str] = None, db: Session = Depends(get_db)):
    """RISK tab: volatility, annualized return, Sharpe ratio, Beta vs SPY, max drawdown, and correlation matrix."""
    selected_tickers = watchlist.split(",") if watchlist else DEFAULT_WATCHLIST
    valid_tickers = [t.strip().upper() for t in selected_tickers if t.strip()]
    if not valid_tickers:
        valid_tickers = DEFAULT_WATCHLIST

    metrics_list = []
    latest_update = None
    for ticker in valid_tickers:
        r = db.query(RiskMetricsCache).filter(RiskMetricsCache.ticker == ticker).first()
        if not r:
            if ensure_ticker_cached(ticker):
                r = db.query(RiskMetricsCache).filter(RiskMetricsCache.ticker == ticker).first()

        if r:
            if not latest_update or (r.updated_at and r.updated_at > latest_update):
                latest_update = r.updated_at
            metrics_list.append({
                "ticker": r.ticker,
                "annualized_return": r.ann_return,
                "annualized_volatility": r.ann_vol,
                "sharpe_ratio": r.sharpe,
                "beta": r.beta,
                "max_drawdown": r.max_drawdown,
                "risk_free_rate": r.risk_free_rate,
                "data_points": r.data_points,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None
            })
        else:
            metrics_list.append({
                "ticker": ticker,
                "error": f"Data unavailable: Ticker '{ticker}' not found on Yahoo Finance",
                "annualized_return": None,
                "annualized_volatility": None,
                "sharpe_ratio": None,
                "beta": None,
                "max_drawdown": None,
                "updated_at": None
            })

    # Correlation Matrix
    corr_record = db.query(CorrelationMatrixCache).order_by(CorrelationMatrixCache.id.desc()).first()
    corr_data = {"tickers": [], "matrix": []}
    if corr_record and corr_record.tickers_json and corr_record.matrix_json:
        corr_data = {
            "tickers": json.loads(corr_record.tickers_json),
            "matrix": json.loads(corr_record.matrix_json)
        }

    return {
        "metrics": metrics_list,
        "correlation": corr_data,
        "risk_free_rate_source": "FRED DGS3MO / 100",
        "source": "252-day log returns via yfinance & FRED",
        "updated_at": latest_update.isoformat() if latest_update else datetime.utcnow().isoformat()
    }


@router.get("/news")
def get_news(ticker: Optional[str] = None, db: Session = Depends(get_db)):
    """NEWS tab: 10 latest headlines per ticker with FinBERT sentiment & confidence, plus average sentiment."""
    query = db.query(NewsCache)
    if ticker:
        ticker_clean = ticker.strip().upper()
        cnt = db.query(NewsCache).filter(NewsCache.ticker == ticker_clean).count()
        if cnt == 0:
            ensure_ticker_cached(ticker_clean)
        query = query.filter(NewsCache.ticker == ticker_clean)
    
    articles = query.order_by(NewsCache.id.desc()).limit(100).all()

    # Group by ticker
    articles_by_ticker = {}
    for art in articles:
        if art.ticker not in articles_by_ticker:
            articles_by_ticker[art.ticker] = []
        if len(articles_by_ticker[art.ticker]) < 10:
            articles_by_ticker[art.ticker].append({
                "id": art.id,
                "ticker": art.ticker,
                "title": art.title,
                "publisher": art.publisher,
                "published_at": art.published_at,
                "url": art.url,
                "feed_source": art.feed_source,
                "sentiment_label": art.sentiment_label,
                "sentiment_score": art.sentiment_score,
                "updated_at": art.updated_at.isoformat() if art.updated_at else None
            })

    # Compute average sentiment per ticker
    summary_by_ticker = {}
    for t, arts in articles_by_ticker.items():
        pos_cnt = sum(1 for a in arts if a["sentiment_label"] == "positive")
        neu_cnt = sum(1 for a in arts if a["sentiment_label"] == "neutral")
        neg_cnt = sum(1 for a in arts if a["sentiment_label"] == "negative")
        total = len(arts)
        
        # Net sentiment: (positive - negative) / total
        net_sentiment = round((pos_cnt - neg_cnt) / total, 2) if total > 0 else 0.0
        
        # Average confidence score
        valid_scores = [a["sentiment_score"] for a in arts if a["sentiment_score"] is not None]
        avg_score = round(sum(valid_scores) / len(valid_scores), 2) if valid_scores else 0.0

        summary_by_ticker[t] = {
            "total_articles": total,
            "positive": pos_cnt,
            "neutral": neu_cnt,
            "negative": neg_cnt,
            "net_sentiment": net_sentiment,
            "avg_confidence": avg_score
        }

    return {
        "articles": articles_by_ticker,
        "summary": summary_by_ticker,
        "source": "Yahoo News / Google News RSS + ProsusAI/finbert (Hugging Face)",
        "updated_at": datetime.utcnow().isoformat()
    }


@router.get("/eco")
def get_economic_data(db: Session = Depends(get_db)):
    """ECO tab: FRED charts for rates, CPI YoY, and unemployment, plus the yield curve."""
    all_macro = {}
    series_ids = ["DFF", "DGS3MO", "DGS2", "DGS10", "CPIAUCSL", "UNRATE"]
    for s_id in series_ids:
        rows = db.query(MacroCache).filter(MacroCache.series_id == s_id).order_by(MacroCache.date.asc()).all()
        all_macro[s_id] = [{"date": r.date, "value": r.value} for r in rows]

    summary = get_macro_strip_and_summary(all_macro)

    # Compute CPI YoY series
    cpi_yoy_series = []
    cpi_list = all_macro.get("CPIAUCSL", [])
    if len(cpi_list) >= 13:
        for i in range(12, len(cpi_list)):
            curr = cpi_list[i]
            prev = cpi_list[i - 12]
            if prev["value"] and prev["value"] > 0:
                yoy = round(((curr["value"] - prev["value"]) / prev["value"]) * 100, 2)
                cpi_yoy_series.append({"date": curr["date"], "value": yoy})

    # Limit historical chart data to last 5 years for fast frontend rendering
    five_years_ago = (datetime.utcnow() - timedelta(days=365 * 5)).strftime("%Y-%m-%d")

    rates_series = {
        "fed_funds": [x for x in all_macro.get("DFF", []) if x["date"] >= five_years_ago],
        "yield_2y": [x for x in all_macro.get("DGS2", []) if x["date"] >= five_years_ago],
        "yield_10y": [x for x in all_macro.get("DGS10", []) if x["date"] >= five_years_ago],
    }

    return {
        "summary": summary,
        "yield_curve": summary.get("yield_curve", []),
        "rates": rates_series,
        "cpi_yoy": [x for x in cpi_yoy_series if x["date"] >= five_years_ago],
        "unemployment": [x for x in all_macro.get("UNRATE", []) if x["date"] >= five_years_ago],
        "source": "Federal Reserve Economic Data (FRED - fred.stlouisfed.org)",
        "updated_at": datetime.utcnow().isoformat()
    }


@router.post("/refresh")
def trigger_refresh(background_tasks: BackgroundTasks):
    """Trigger background refresh of all cached data."""
    background_tasks.add_task(run_initial_data_sync, force=True)
    return {"status": "refresh_initiated", "message": "Background cache sync started."}
