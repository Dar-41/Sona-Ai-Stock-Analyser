"""Market data fetcher using yfinance."""

import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
import yfinance as yf
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def fetch_ticker_quote(ticker: str) -> Dict[str, Any]:
    """Fetch current/recent delayed quote and moving averages for a ticker.
    
    Returns structured quote dictionary with label 'delayed' and source 'yfinance'.
    """
    try:
        t = yf.Ticker(ticker)
        fi = t.fast_info

        price = getattr(fi, "last_price", None)
        prev_close = getattr(fi, "previous_close", None)
        day_high = getattr(fi, "day_high", None)
        day_low = getattr(fi, "day_low", None)
        volume = getattr(fi, "last_volume", None)
        ma50 = getattr(fi, "fifty_day_average", None)
        ma200 = getattr(fi, "two_hundred_day_average", None)
        high52 = getattr(fi, "year_high", None)
        low52 = getattr(fi, "year_low", None)

        # Fallback or compute change
        change = None
        pct_change = None
        if price is not None and prev_close is not None and prev_close > 0:
            change = price - prev_close
            pct_change = (change / prev_close) * 100

        # If any essential metric is missing, fetch 1Y history to compute accurately
        if price is None or ma50 is None or ma200 is None or high52 is None or low52 is None:
            hist = t.history(period="1y")
            if not hist.empty:
                if price is None:
                    price = float(hist["Close"].iloc[-1])
                    if len(hist) > 1 and prev_close is None:
                        prev_close = float(hist["Close"].iloc[-2])
                        change = price - prev_close
                        pct_change = (change / prev_close) * 100
                if day_high is None:
                    day_high = float(hist["High"].iloc[-1])
                if day_low is None:
                    day_low = float(hist["Low"].iloc[-1])
                if volume is None:
                    volume = float(hist["Volume"].iloc[-1])
                if ma50 is None and len(hist) >= 50:
                    ma50 = float(hist["Close"].tail(50).mean())
                if ma200 is None and len(hist) >= 200:
                    ma200 = float(hist["Close"].tail(200).mean())
                if high52 is None:
                    high52 = float(hist["High"].max())
                if low52 is None:
                    low52 = float(hist["Low"].min())

        if price is None:
            return {
                "ticker": ticker,
                "error": f"Data unavailable: No price found for {ticker}",
                "updated_at": datetime.utcnow().isoformat()
            }

        return {
            "ticker": ticker,
            "price": round(float(price), 2) if price is not None else None,
            "prev_close": round(float(prev_close), 2) if prev_close is not None else None,
            "change": round(float(change), 2) if change is not None else None,
            "pct_change": round(float(pct_change), 2) if pct_change is not None else None,
            "day_high": round(float(day_high), 2) if day_high is not None else None,
            "day_low": round(float(day_low), 2) if day_low is not None else None,
            "volume": int(volume) if volume is not None and not np.isnan(volume) else None,
            "ma50": round(float(ma50), 2) if ma50 is not None and not np.isnan(ma50) else None,
            "ma200": round(float(ma200), 2) if ma200 is not None and not np.isnan(ma200) else None,
            "high52": round(float(high52), 2) if high52 is not None and not np.isnan(high52) else None,
            "low52": round(float(low52), 2) if low52 is not None and not np.isnan(low52) else None,
            "label": "delayed",
            "source": "yfinance",
            "updated_at": datetime.utcnow().isoformat(),
            "error": None
        }
    except Exception as e:
        logger.error(f"Error fetching quote for {ticker}: {e}")
        return {
            "ticker": ticker,
            "error": f"Data unavailable: {str(e)}",
            "updated_at": datetime.utcnow().isoformat()
        }


def fetch_ticker_history(ticker: str, period: str = "5y") -> List[Dict[str, Any]]:
    """Fetch daily historical candles for a ticker (date, open, high, low, close, adj_close, volume)."""
    try:
        t = yf.Ticker(ticker)
        # auto_adjust=False ensures we get both Close and Adj Close
        df = t.history(period=period, auto_adjust=False)
        if df.empty:
            # Fallback if auto_adjust=False failed
            df = t.history(period=period)
            if "Adj Close" not in df.columns and "Close" in df.columns:
                df["Adj Close"] = df["Close"]

        records = []
        for index, row in df.iterrows():
            date_str = index.strftime("%Y-%m-%d")
            records.append({
                "ticker": ticker,
                "date": date_str,
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "adj_close": round(float(row.get("Adj Close", row["Close"])), 4),
                "volume": int(row["Volume"]) if not np.isnan(row["Volume"]) else 0
            })
        return records
    except Exception as e:
        logger.error(f"Error fetching history for {ticker}: {e}")
        return []
