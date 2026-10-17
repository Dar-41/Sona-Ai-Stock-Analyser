"""News fetcher for Sona Ai Terminal with Yahoo -> Google News RSS fallback."""

import logging
from datetime import datetime
from typing import List, Dict, Any
import yfinance as yf
import feedparser

logger = logging.getLogger(__name__)


def fetch_news_for_ticker(ticker: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Fetch the latest news headlines for a ticker.
    
    Tries yfinance Ticker.news first. If empty or fails, falls back to Google News RSS search feed:
    https://news.google.com/rss/search?q={ticker}+stock&hl=en-US&gl=US&ceid=US:en
    
    Keeps up to `limit` most recent headlines per ticker with:
    - title
    - publisher
    - published_at
    - url
    - feed_source ('Yahoo News' or 'Google News RSS')
    """
    articles: List[Dict[str, Any]] = []

    # 1. Try yfinance Ticker.news
    try:
        t = yf.Ticker(ticker)
        yf_news = getattr(t, "news", None)
        if yf_news and isinstance(yf_news, list) and len(yf_news) > 0:
            for item in yf_news[:limit]:
                # In yfinance, item can be a dict or object
                if isinstance(item, dict):
                    content = item.get("content", item)
                    title = content.get("title") or item.get("title")
                    link = None
                    if "canonicalUrl" in content and isinstance(content["canonicalUrl"], dict):
                        link = content["canonicalUrl"].get("url")
                    elif "clickThroughUrl" in content and isinstance(content["clickThroughUrl"], dict):
                        link = content["clickThroughUrl"].get("url")
                    elif "link" in item:
                        link = item.get("link")
                    elif "url" in item:
                        link = item.get("url")

                    pub_provider = content.get("provider", {})
                    publisher = pub_provider.get("displayName") if isinstance(pub_provider, dict) else item.get("publisher", "Yahoo Finance")
                    pub_time = content.get("pubDate") or item.get("providerPublishTime")

                    if title and link:
                        articles.append({
                            "ticker": ticker,
                            "title": title.strip(),
                            "publisher": publisher or "Yahoo Finance",
                            "published_at": str(pub_time) if pub_time else datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                            "url": link,
                            "feed_source": "Yahoo News"
                        })
            if articles:
                logger.info(f"Retrieved {len(articles)} articles for {ticker} from Yahoo News.")
                return articles[:limit]
    except Exception as e:
        logger.warning(f"yfinance news failed for {ticker}: {e}. Falling back to Google News RSS.")

    # 2. Fallback to Google News RSS
    try:
        rss_url = f"https://news.google.com/rss/search?q={ticker}+stock&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(rss_url)
        if feed.entries:
            for entry in feed.entries[:limit]:
                title = getattr(entry, "title", "").strip()
                link = getattr(entry, "link", "")
                published = getattr(entry, "published", "")
                
                # Extract publisher from entry.source or title
                publisher = "Google News"
                if hasattr(entry, "source") and isinstance(entry.source, dict) and "title" in entry.source:
                    publisher = entry.source.get("title", "Google News")
                elif " - " in title:
                    parts = title.rsplit(" - ", 1)
                    if len(parts) == 2:
                        title = parts[0].strip()
                        publisher = parts[1].strip()

                if title and link:
                    articles.append({
                        "ticker": ticker,
                        "title": title,
                        "publisher": publisher,
                        "published_at": published or datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                        "url": link,
                        "feed_source": "Google News RSS"
                    })
            logger.info(f"Retrieved {len(articles)} articles for {ticker} from Google News RSS.")
            return articles[:limit]
    except Exception as e:
        logger.error(f"Google News RSS failed for {ticker}: {e}")

    return []
