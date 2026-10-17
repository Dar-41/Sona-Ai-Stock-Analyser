"""Macroeconomic data fetcher using public FRED CSV downloads."""

import io
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
import requests
import pandas as pd
import numpy as np

from app.terminal.config import FRED_SERIES

logger = logging.getLogger(__name__)


def fetch_fred_series(series_id: str) -> List[Dict[str, Any]]:
    """Download FRED CSV series and return list of {date, value} objects."""
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    try:
        resp = requests.get(url, timeout=15)
        if resp.status_code != 200:
            logger.error(f"Failed to fetch FRED series {series_id}: HTTP {resp.status_code}")
            return []

        df = pd.read_csv(io.StringIO(resp.text))
        if df.empty or len(df.columns) < 2:
            return []

        date_col = df.columns[0]
        val_col = df.columns[1]

        df[val_col] = pd.to_numeric(df[val_col], errors="coerce")
        df = df.dropna(subset=[val_col])

        records = []
        for _, row in df.iterrows():
            records.append({
                "date": str(row[date_col]),
                "value": round(float(row[val_col]), 4)
            })
        return records
    except Exception as e:
        logger.error(f"Error fetching FRED series {series_id}: {e}")
        return []


def get_macro_strip_and_summary(macro_data: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Compute the macro strip and summary metrics from cached FRED data."""
    fed_funds = None
    y10 = None
    y2 = None
    y3m = None
    spread_2s10s = None
    cpi_yoy = None
    unrate = None

    # Latest DFF
    if "DFF" in macro_data and macro_data["DFF"]:
        fed_funds = macro_data["DFF"][-1]["value"]

    # Latest DGS10
    if "DGS10" in macro_data and macro_data["DGS10"]:
        y10 = macro_data["DGS10"][-1]["value"]

    # Latest DGS2
    if "DGS2" in macro_data and macro_data["DGS2"]:
        y2 = macro_data["DGS2"][-1]["value"]

    # Latest DGS3MO
    if "DGS3MO" in macro_data and macro_data["DGS3MO"]:
        y3m = macro_data["DGS3MO"][-1]["value"]

    # 2s10s Spread
    if y10 is not None and y2 is not None:
        spread_2s10s = round(y10 - y2, 2)

    # CPI YoY
    if "CPIAUCSL" in macro_data and len(macro_data["CPIAUCSL"]) >= 13:
        latest_cpi = macro_data["CPIAUCSL"][-1]["value"]
        cpi_year_ago = macro_data["CPIAUCSL"][-13]["value"]
        if cpi_year_ago and cpi_year_ago > 0:
            cpi_yoy = round(((latest_cpi - cpi_year_ago) / cpi_year_ago) * 100, 2)

    # UNRATE
    if "UNRATE" in macro_data and macro_data["UNRATE"]:
        unrate = macro_data["UNRATE"][-1]["value"]

    # Yield curve points
    yield_curve = []
    if y3m is not None:
        yield_curve.append({"tenor": "3M", "rate": y3m})
    if y2 is not None:
        yield_curve.append({"tenor": "2Y", "rate": y2})
    if y10 is not None:
        yield_curve.append({"tenor": "10Y", "rate": y10})

    return {
        "fed_funds": fed_funds,
        "yield_10y": y10,
        "yield_2y": y2,
        "yield_3m": y3m,
        "spread_2s10s": spread_2s10s,
        "cpi_yoy": cpi_yoy,
        "unemployment_rate": unrate,
        "yield_curve": yield_curve,
        "source": "Federal Reserve Economic Data (FRED)",
        "updated_at": datetime.utcnow().isoformat()
    }
