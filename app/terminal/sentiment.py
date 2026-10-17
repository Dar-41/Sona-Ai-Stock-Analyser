"""Sentiment analysis using ProsusAI/finbert."""

import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

_sentiment_pipeline = None


def get_sentiment_pipeline():
    global _sentiment_pipeline
    if _sentiment_pipeline is None:
        try:
            from transformers import pipeline
            logger.info("Loading ProsusAI/finbert pipeline...")
            _sentiment_pipeline = pipeline(
                "sentiment-analysis",
                model="ProsusAI/finbert",
                tokenizer="ProsusAI/finbert",
                truncation=True,
                max_length=512
            )
            logger.info("ProsusAI/finbert loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load FinBERT: {e}")
            _sentiment_pipeline = None
    return _sentiment_pipeline


def analyze_sentiment(text: str) -> Dict[str, Any]:
    """Score a headline text locally with FinBERT.
    
    Returns dict:
        label: 'positive', 'neutral', or 'negative'
        score: confidence score float between 0.0 and 1.0
        error: optional error string if scoring failed
    """
    if not text or not text.strip():
        return {"label": "neutral", "score": 0.0, "error": "Empty text"}
    
    pipe = get_sentiment_pipeline()
    if pipe is None:
        return {"label": None, "score": None, "error": "FinBERT model unavailable"}

    try:
        # truncate headline if too long
        cleaned_text = text.strip()[:500]
        res = pipe(cleaned_text)[0]
        return {
            "label": res["label"].lower(),
            "score": round(float(res["score"]), 4),
            "error": None
        }
    except Exception as e:
        logger.error(f"Error scoring sentiment for text: {e}")
        return {"label": None, "score": None, "error": str(e)}


def analyze_sentiments_batch(texts: List[str]) -> List[Dict[str, Any]]:
    """Score a batch of headline texts with FinBERT."""
    if not texts:
        return []
    pipe = get_sentiment_pipeline()
    if pipe is None:
        return [{"label": None, "score": None, "error": "FinBERT model unavailable"} for _ in texts]
    
    results = []
    # Process in batches to manage CPU/memory
    batch_size = 16
    for i in range(0, len(texts), batch_size):
        chunk = [t.strip()[:500] if t else "news" for t in texts[i:i + batch_size]]
        try:
            batch_res = pipe(chunk)
            for r in batch_res:
                results.append({
                    "label": r["label"].lower(),
                    "score": round(float(r["score"]), 4),
                    "error": None
                })
        except Exception as e:
            logger.error(f"Batch sentiment failure: {e}")
            for t in chunk:
                results.append(analyze_sentiment(t))
    return results
