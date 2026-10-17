"""Scheduled background jobs to fetch, score, and cache financial terminal data in the database."""

import json
import logging
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.terminal.config import TICKER_UNIVERSE, MARKET_TICKERS, FRED_SERIES
from app.terminal.database import (
    SessionLocal, QuoteCache, HistoricalPriceCache, NewsCache,
    FundamentalsCache, MacroCache, RiskMetricsCache, CorrelationMatrixCache
)
from app.terminal.data_fetchers.market import fetch_ticker_quote, fetch_ticker_history
from app.terminal.data_fetchers.news import fetch_news_for_ticker
from app.terminal.data_fetchers.macro import fetch_fred_series
from app.terminal.data_fetchers.fundamentals import fetch_fundamentals_for_ticker
from app.terminal.sentiment import analyze_sentiment
from app.terminal.risk_calc import (
    compute_daily_log_returns, compute_annualized_return,
    compute_annualized_volatility, compute_sharpe_ratio,
    compute_beta, compute_max_drawdown, compute_correlation_matrix
)

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler()


def update_market_prices():
    """Fetch and cache latest quotes and historical prices for all tickers."""
    logger.info("Executing scheduled job: update_market_prices...")
    db = SessionLocal()
    try:
        db_tickers = [r[0] for r in db.query(QuoteCache.ticker).all()]
        all_tickers = sorted(list(set(TICKER_UNIVERSE + MARKET_TICKERS + db_tickers)))
        for ticker in all_tickers:
            # 1. Fetch Quote
            quote_data = fetch_ticker_quote(ticker)
            if not quote_data.get("error"):
                db_quote = db.query(QuoteCache).filter(QuoteCache.ticker == ticker).first()
                if not db_quote:
                    db_quote = QuoteCache(ticker=ticker)
                    db.add(db_quote)
                
                db_quote.price = quote_data.get("price")
                db_quote.change = quote_data.get("change")
                db_quote.pct_change = quote_data.get("pct_change")
                db_quote.day_high = quote_data.get("day_high")
                db_quote.day_low = quote_data.get("day_low")
                db_quote.volume = quote_data.get("volume")
                db_quote.ma50 = quote_data.get("ma50")
                db_quote.ma200 = quote_data.get("ma200")
                db_quote.high52 = quote_data.get("high52")
                db_quote.low52 = quote_data.get("low52")
                db_quote.label = quote_data.get("label", "delayed")
                db_quote.source = quote_data.get("source", "yfinance")
                db_quote.updated_at = datetime.utcnow()

            # 2. Fetch History (5Y history to support 1M, 6M, 1Y, 5Y and risk calc)
            hist_records = fetch_ticker_history(ticker, period="5y")
            existing_dates = set(
                r[0] for r in db.query(HistoricalPriceCache.date).filter(
                    HistoricalPriceCache.ticker == ticker
                ).all()
            )
            new_hist_objs = []
            for rec in hist_records:
                if rec["date"] not in existing_dates:
                    new_hist_objs.append(HistoricalPriceCache(
                        ticker=ticker,
                        date=rec["date"],
                        open=rec["open"],
                        high=rec["high"],
                        low=rec["low"],
                        close=rec["close"],
                        adj_close=rec["adj_close"],
                        volume=rec["volume"],
                        updated_at=datetime.utcnow()
                    ))
            if new_hist_objs:
                db.bulk_save_objects(new_hist_objs)

        db.commit()
        logger.info("Market prices updated successfully.")
        
        # After updating prices, recompute risk metrics
        update_risk_metrics()
    except Exception as e:
        db.rollback()
        logger.error(f"Error in update_market_prices: {e}")
    finally:
        db.close()


def update_macro_data():
    """Fetch and cache FRED macro series once a day."""
    logger.info("Executing scheduled job: update_macro_data...")
    db = SessionLocal()
    try:
        for series_id, name in FRED_SERIES.items():
            records = fetch_fred_series(series_id)
            for rec in records:
                existing = db.query(MacroCache).filter(
                    MacroCache.series_id == series_id,
                    MacroCache.date == rec["date"]
                ).first()
                if not existing:
                    new_macro = MacroCache(
                        series_id=series_id,
                        series_name=name,
                        date=rec["date"],
                        value=rec["value"],
                        updated_at=datetime.utcnow()
                    )
                    db.add(new_macro)
                else:
                    existing.value = rec["value"]
                    existing.updated_at = datetime.utcnow()

        db.commit()
        logger.info("Macro data updated successfully.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error in update_macro_data: {e}")
    finally:
        db.close()


def update_fundamentals_data():
    """Fetch and cache SEC EDGAR fundamentals once a day."""
    logger.info("Executing scheduled job: update_fundamentals_data...")
    db = SessionLocal()
    try:
        db_tickers = [r[0] for r in db.query(QuoteCache.ticker).all()]
        target_tickers = sorted(list(set(TICKER_UNIVERSE + db_tickers)))
        for ticker in target_tickers:
            data = fetch_fundamentals_for_ticker(ticker)
            if not data.get("error") or data.get("quarters") or data.get("filings"):
                db_fa = db.query(FundamentalsCache).filter(FundamentalsCache.ticker == ticker).first()
                if not db_fa:
                    db_fa = FundamentalsCache(ticker=ticker, cik=data.get("cik", ""))
                    db.add(db_fa)
                db_fa.company_name = data.get("company_name", ticker)
                db_fa.quarters_json = json.dumps(data.get("quarters", []))
                db_fa.filings_json = json.dumps(data.get("filings", []))
                db_fa.updated_at = datetime.utcnow()

        db.commit()
        logger.info("Fundamentals data updated successfully.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error in update_fundamentals_data: {e}")
    finally:
        db.close()


def update_news_and_sentiment():
    """Fetch news headlines every 30 mins and score sentiment locally with FinBERT."""
    logger.info("Executing scheduled job: update_news_and_sentiment...")
    db = SessionLocal()
    try:
        db_tickers = [r[0] for r in db.query(QuoteCache.ticker).all()]
        target_tickers = sorted(list(set(TICKER_UNIVERSE + db_tickers)))
        for ticker in target_tickers:
            articles = fetch_news_for_ticker(ticker, limit=10)
            if not articles:
                continue

            for art in articles:
                # Check if this article URL already exists in database
                existing = db.query(NewsCache).filter(
                    NewsCache.ticker == ticker,
                    NewsCache.url == art["url"]
                ).first()

                if not existing:
                    # Run FinBERT sentiment
                    s_res = analyze_sentiment(art["title"])
                    new_art = NewsCache(
                        ticker=ticker,
                        title=art["title"],
                        publisher=art["publisher"],
                        published_at=art["published_at"],
                        url=art["url"],
                        feed_source=art["feed_source"],
                        sentiment_label=s_res["label"],
                        sentiment_score=s_res["score"],
                        updated_at=datetime.utcnow()
                    )
                    db.add(new_art)
                else:
                    # If sentiment is missing, score it
                    if not existing.sentiment_label and not existing.sentiment_score:
                        s_res = analyze_sentiment(existing.title)
                        existing.sentiment_label = s_res["label"]
                        existing.sentiment_score = s_res["score"]
                        existing.updated_at = datetime.utcnow()

        db.commit()
        logger.info("News and sentiment updated successfully.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error in update_news_and_sentiment: {e}")
    finally:
        db.close()


def update_risk_metrics():
    """Compute and cache risk metrics for all tickers over the last 252 trading days."""
    logger.info("Recomputing risk metrics...")
    db = SessionLocal()
    try:
        # 1. Get latest risk-free rate from FRED DGS3MO
        latest_3m = db.query(MacroCache).filter(
            MacroCache.series_id == "DGS3MO"
        ).order_by(MacroCache.date.desc()).first()
        rf = (latest_3m.value / 100.0) if (latest_3m and latest_3m.value is not None) else 0.0428

        # 2. Get SPY prices for beta calculation
        spy_records = db.query(HistoricalPriceCache).filter(
            HistoricalPriceCache.ticker == "SPY"
        ).order_by(HistoricalPriceCache.date.asc()).all()

        spy_date_map = {r.date: r.adj_close for r in spy_records}

        returns_by_ticker = {}

        for ticker in TICKER_UNIVERSE:
            records = db.query(HistoricalPriceCache).filter(
                HistoricalPriceCache.ticker == ticker
            ).order_by(HistoricalPriceCache.date.asc()).all()

            if len(records) < 20:
                continue

            # Take last 252 trading days
            window_records = records[-252:]
            adj_prices = [r.adj_close for r in window_records]

            # Matching SPY prices for the exact same trading dates
            spy_window_prices = [spy_date_map.get(r.date) for r in window_records]
            
            # Daily log returns
            log_returns = compute_daily_log_returns(adj_prices)
            returns_by_ticker[ticker] = log_returns

            ann_return = compute_annualized_return(log_returns, 252)
            ann_vol = compute_annualized_volatility(log_returns, 252)
            sharpe = compute_sharpe_ratio(ann_return, ann_vol, rf)
            mdd = compute_max_drawdown(adj_prices)

            beta = None
            if all(p is not None for p in spy_window_prices) and len(spy_window_prices) == len(adj_prices):
                spy_log_returns = compute_daily_log_returns(spy_window_prices)
                beta = compute_beta(log_returns, spy_log_returns)

            db_risk = db.query(RiskMetricsCache).filter(RiskMetricsCache.ticker == ticker).first()
            if not db_risk:
                db_risk = RiskMetricsCache(ticker=ticker)
                db.add(db_risk)

            db_risk.ann_return = round(ann_return, 4) if ann_return is not None else None
            db_risk.ann_vol = round(ann_vol, 4) if ann_vol is not None else None
            db_risk.sharpe = round(sharpe, 4) if sharpe is not None else None
            db_risk.beta = round(beta, 4) if beta is not None else None
            db_risk.max_drawdown = round(mdd, 4) if mdd is not None else None
            db_risk.risk_free_rate = round(rf, 4)
            db_risk.data_points = len(adj_prices)
            db_risk.updated_at = datetime.utcnow()

        # 3. Compute correlation matrix across universe
        tickers, matrix = compute_correlation_matrix(returns_by_ticker)
        if tickers and matrix:
            db_corr = db.query(CorrelationMatrixCache).first()
            if not db_corr:
                db_corr = CorrelationMatrixCache()
                db.add(db_corr)
            db_corr.tickers_json = json.dumps(tickers)
            db_corr.matrix_json = json.dumps(matrix)
            db_corr.updated_at = datetime.utcnow()

        db.commit()
        logger.info("Risk metrics and correlation matrix updated successfully.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error in update_risk_metrics: {e}")
    finally:
        db.close()


def ensure_ticker_cached(ticker: str) -> bool:
    """Ensure ANY ticker from Yahoo Finance is fetched, scored, and cached in the database on demand."""
    ticker_clean = ticker.strip().upper()
    if not ticker_clean:
        return False

    db = SessionLocal()
    try:
        existing = db.query(QuoteCache).filter(QuoteCache.ticker == ticker_clean).first()
        if existing and existing.price is not None:
            return True

        logger.info(f"Dynamically ingesting new ticker from Yahoo Finance: {ticker_clean}...")
        
        # 1. Fetch Quote
        quote_data = fetch_ticker_quote(ticker_clean)
        if quote_data.get("error") or quote_data.get("price") is None:
            logger.warning(f"Failed to ingest {ticker_clean}: yfinance error: {quote_data.get('error')}")
            return False

        if not existing:
            existing = QuoteCache(ticker=ticker_clean)
            db.add(existing)

        existing.price = quote_data.get("price")
        existing.change = quote_data.get("change")
        existing.pct_change = quote_data.get("pct_change")
        existing.day_high = quote_data.get("day_high")
        existing.day_low = quote_data.get("day_low")
        existing.volume = quote_data.get("volume")
        existing.ma50 = quote_data.get("ma50")
        existing.ma200 = quote_data.get("ma200")
        existing.high52 = quote_data.get("high52")
        existing.low52 = quote_data.get("low52")
        existing.label = quote_data.get("label", "delayed")
        existing.source = quote_data.get("source", "yfinance")
        existing.updated_at = datetime.utcnow()

        # 2. Fetch History (5Y)
        hist_records = fetch_ticker_history(ticker_clean, period="5y")
        existing_dates = set(
            r[0] for r in db.query(HistoricalPriceCache.date).filter(
                HistoricalPriceCache.ticker == ticker_clean
            ).all()
        )
        new_objs = []
        for rec in hist_records:
            if rec["date"] not in existing_dates:
                new_objs.append(HistoricalPriceCache(
                    ticker=ticker_clean,
                    date=rec["date"],
                    open=rec["open"],
                    high=rec["high"],
                    low=rec["low"],
                    close=rec["close"],
                    adj_close=rec["adj_close"],
                    volume=rec["volume"],
                    updated_at=datetime.utcnow()
                ))
        if new_objs:
            db.bulk_save_objects(new_objs)
        db.commit()

        # 3. Fetch SEC Fundamentals
        fa_data = fetch_fundamentals_for_ticker(ticker_clean)
        if fa_data.get("quarters") or fa_data.get("filings"):
            db_fa = db.query(FundamentalsCache).filter(FundamentalsCache.ticker == ticker_clean).first()
            if not db_fa:
                db_fa = FundamentalsCache(ticker=ticker_clean, cik=fa_data.get("cik", ""))
                db.add(db_fa)
            db_fa.company_name = fa_data.get("company_name", ticker_clean)
            db_fa.quarters_json = json.dumps(fa_data.get("quarters", []))
            db_fa.filings_json = json.dumps(fa_data.get("filings", []))
            db_fa.updated_at = datetime.utcnow()
            db.commit()

        # 4. Fetch News & Score Sentiment with FinBERT
        articles = fetch_news_for_ticker(ticker_clean, limit=10)
        for art in articles:
            existing_art = db.query(NewsCache).filter(
                NewsCache.ticker == ticker_clean,
                NewsCache.url == art["url"]
            ).first()
            if not existing_art:
                s_res = analyze_sentiment(art["title"])
                db.add(NewsCache(
                    ticker=ticker_clean,
                    title=art["title"],
                    publisher=art["publisher"],
                    published_at=art["published_at"],
                    url=art["url"],
                    feed_source=art["feed_source"],
                    sentiment_label=s_res["label"],
                    sentiment_score=s_res["score"],
                    updated_at=datetime.utcnow()
                ))
        db.commit()

        # 5. Compute Risk Metrics
        update_risk_metrics()
        logger.info(f"Successfully ingested and cached {ticker_clean}.")
        return True
    except Exception as e:
        db.rollback()
        logger.error(f"Error in ensure_ticker_cached for {ticker_clean}: {e}")
        return False
    finally:
        db.close()


def start_scheduler():
    """Start APScheduler with the intervals required by the prompt."""
    if not scheduler.running:
        # Prices every 15 minutes during US market hours (9:30-16:00 ET, Mon-Fri)
        scheduler.add_job(
            update_market_prices,
            trigger=CronTrigger(minute="*/15", hour="9-16", day_of_week="mon-fri", timezone="America/New_York"),
            id="job_prices_market_hours",
            replace_existing=True
        )
        # Additional safety check every 15 mins
        scheduler.add_job(
            update_market_prices,
            trigger=IntervalTrigger(minutes=15),
            id="job_prices_interval",
            replace_existing=True
        )
        # News and sentiment every 30 minutes
        scheduler.add_job(
            update_news_and_sentiment,
            trigger=IntervalTrigger(minutes=30),
            id="job_news_interval",
            replace_existing=True
        )
        # Macro data once a day
        scheduler.add_job(
            update_macro_data,
            trigger=IntervalTrigger(hours=24),
            id="job_macro_daily",
            replace_existing=True
        )
        # Fundamentals once a day
        scheduler.add_job(
            update_fundamentals_data,
            trigger=IntervalTrigger(hours=24),
            id="job_fundamentals_daily",
            replace_existing=True
        )
        scheduler.start()
        logger.info("Scheduler started successfully.")


def run_initial_data_sync(force: bool = False):
    """Seed or update database on startup so visitors immediately see real data."""
    logger.info("Running initial data sync check...")
    db = SessionLocal()
    try:
        quote_count = db.query(QuoteCache).count()
        macro_count = db.query(MacroCache).count()
        news_count = db.query(NewsCache).count()
        fa_count = db.query(FundamentalsCache).count()
    finally:
        db.close()

    if force or macro_count == 0:
        logger.info("Seeding macro data...")
        update_macro_data()

    if force or quote_count == 0:
        logger.info("Seeding market prices and historical data...")
        update_market_prices()

    if force or fa_count == 0:
        logger.info("Seeding fundamentals data...")
        update_fundamentals_data()

    if force or news_count == 0:
        logger.info("Seeding news and FinBERT sentiment...")
        update_news_and_sentiment()

    logger.info("Initial data sync completed.")
