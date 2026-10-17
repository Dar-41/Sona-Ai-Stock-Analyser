"""Database setup and ORM models for Sona Ai Terminal."""

import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, Index
from sqlalchemy.orm import declarative_base, sessionmaker

from app.terminal.config import DATABASE_URL

connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class QuoteCache(Base):
    __tablename__ = "quotes_cache"

    ticker = Column(String(20), primary_key=True)
    price = Column(Float, nullable=True)
    change = Column(Float, nullable=True)
    pct_change = Column(Float, nullable=True)
    day_high = Column(Float, nullable=True)
    day_low = Column(Float, nullable=True)
    volume = Column(Float, nullable=True)
    ma50 = Column(Float, nullable=True)
    ma200 = Column(Float, nullable=True)
    high52 = Column(Float, nullable=True)
    low52 = Column(Float, nullable=True)
    label = Column(String(50), default="delayed")
    source = Column(String(50), default="yfinance")
    updated_at = Column(DateTime, default=datetime.utcnow)


class HistoricalPriceCache(Base):
    __tablename__ = "historical_prices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), index=True)
    date = Column(String(20), index=True)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    adj_close = Column(Float)
    volume = Column(Float)
    updated_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_ticker_date", "ticker", "date", unique=True),
    )


class NewsCache(Base):
    __tablename__ = "news_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), index=True)
    title = Column(Text, nullable=False)
    publisher = Column(String(200), nullable=True)
    published_at = Column(String(100), nullable=True)
    url = Column(Text, nullable=False)
    feed_source = Column(String(50), nullable=False)  # 'Yahoo News' or 'Google News RSS'
    sentiment_label = Column(String(20), nullable=True)  # 'positive', 'neutral', 'negative'
    sentiment_score = Column(Float, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow)


class FundamentalsCache(Base):
    __tablename__ = "fundamentals_cache"

    ticker = Column(String(20), primary_key=True)
    cik = Column(String(20), nullable=False)
    company_name = Column(String(200), nullable=True)
    quarters_json = Column(Text, nullable=True)  # JSON string of last 8 quarters
    filings_json = Column(Text, nullable=True)   # JSON string of 10-K, 10-Q, 8-K filings
    updated_at = Column(DateTime, default=datetime.utcnow)


class MacroCache(Base):
    __tablename__ = "macro_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    series_id = Column(String(50), index=True)
    series_name = Column(String(200), nullable=True)
    date = Column(String(20), index=True)
    value = Column(Float, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_series_date", "series_id", "date", unique=True),
    )


class RiskMetricsCache(Base):
    __tablename__ = "risk_metrics_cache"

    ticker = Column(String(20), primary_key=True)
    ann_return = Column(Float, nullable=True)
    ann_vol = Column(Float, nullable=True)
    sharpe = Column(Float, nullable=True)
    beta = Column(Float, nullable=True)
    max_drawdown = Column(Float, nullable=True)
    risk_free_rate = Column(Float, nullable=True)
    data_points = Column(Integer, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow)


class CorrelationMatrixCache(Base):
    __tablename__ = "correlation_matrix_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    matrix_json = Column(Text, nullable=False)
    tickers_json = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
