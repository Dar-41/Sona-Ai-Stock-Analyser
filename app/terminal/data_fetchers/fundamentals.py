"""Fundamentals data fetcher using SEC EDGAR APIs (companyfacts & submissions)."""

import json
import logging
import time
from datetime import datetime, date
from typing import Dict, Any, List, Optional
import requests

from app.terminal.config import get_cik_for_ticker, SEC_HEADERS

logger = logging.getLogger(__name__)


def _fetch_sec_json(url: str) -> Optional[Dict[str, Any]]:
    """Fetch JSON from SEC EDGAR with required headers and rate limit control."""
    try:
        # Guarantee we stay well below 10 requests per second
        time.sleep(0.15)
        resp = requests.get(url, headers=SEC_HEADERS, timeout=15)
        if resp.status_code == 200:
            return resp.json()
        else:
            logger.warning(f"SEC API returned HTTP {resp.status_code} for {url}")
            return None
    except Exception as e:
        logger.error(f"Error fetching SEC URL {url}: {e}")
        return None


def _get_best_quarterly_series(
    facts: Dict[str, Any],
    concept_names: List[str],
    unit: str = "USD"
) -> Dict[str, Dict[str, Any]]:
    """Extract quarterly data points (duration ~65 to 110 days) across prioritized concepts."""
    best_series: Dict[str, Dict[str, Any]] = {}
    
    for concept in concept_names:
        if concept in facts:
            units = facts[concept].get("units", {}).get(unit, [])
            curr_series: Dict[str, Dict[str, Any]] = {}
            for u in units:
                if "start" in u and "end" in u and u.get("form") in ("10-Q", "10-K"):
                    try:
                        d1 = date.fromisoformat(u["start"])
                        d2 = date.fromisoformat(u["end"])
                        days = (d2 - d1).days
                        # 3 months is roughly 80-100 days
                        if 65 <= days <= 110:
                            curr_series[u["end"]] = {
                                "val": float(u["val"]),
                                "fp": u.get("fp", ""),
                                "fy": u.get("fy", ""),
                                "form": u.get("form", ""),
                                "filed": u.get("filed", "")
                            }
                    except Exception:
                        continue
            if curr_series:
                if not best_series or max(curr_series.keys()) > max(best_series.keys()):
                    best_series = curr_series
                else:
                    # Also backfill any missing quarters from alternative concept
                    for k, v in curr_series.items():
                        if k not in best_series:
                            best_series[k] = v

    return best_series


def fetch_fundamentals_for_ticker(ticker: str) -> Dict[str, Any]:
    """Fetch companyfacts and submissions for a ticker.
    
    Returns:
    - quarters: last 8 quarters of revenue, net_income, diluted_eps, gross_margin, net_margin
    - filings: latest 10-K, 10-Q, 8-K filings with links
    - company_name: entity name
    """
    cik = get_cik_for_ticker(ticker)
    if not cik:
        return {
            "ticker": ticker,
            "company_name": ticker,
            "quarters": [],
            "filings": [],
            "error": f"CIK not mapped for ticker {ticker}",
            "updated_at": datetime.utcnow().isoformat()
        }

    # Handle ETFs like SPY, QQQ
    if ticker in ("SPY", "QQQ"):
        return {
            "ticker": ticker,
            "cik": cik,
            "company_name": "SPDR S&P 500 ETF Trust" if ticker == "SPY" else "Invesco QQQ Trust",
            "quarters": [],
            "filings": [],
            "note": f"{ticker} is an Exchange Traded Fund (ETF). Corporate income statement facts are not applicable.",
            "error": None,
            "source": "SEC EDGAR",
            "updated_at": datetime.utcnow().isoformat()
        }

    # 1. Fetch Submissions (company metadata and filings)
    sub_url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    sub_data = _fetch_sec_json(sub_url)
    company_name = ticker
    filings = []

    if sub_data:
        company_name = sub_data.get("name", ticker)
        recent = sub_data.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        accessions = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])
        dates = recent.get("filingDate", [])
        descriptions = recent.get("primaryDocDescription", [])

        cik_int = int(cik)
        # Collect recent 10-K, 10-Q, 8-K filings (up to 15 filings)
        for i in range(len(forms)):
            form_type = forms[i]
            if form_type in ("10-K", "10-Q", "8-K"):
                accn = accessions[i]
                doc = primary_docs[i]
                f_date = dates[i]
                desc = descriptions[i] if i < len(descriptions) and descriptions[i] else form_type
                accn_clean = accn.replace("-", "")
                doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_clean}/{doc}"
                filings.append({
                    "form": form_type,
                    "date": f_date,
                    "description": desc,
                    "url": doc_url
                })
                if len(filings) >= 15:
                    break

    # 2. Fetch Company Facts
    facts_url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    facts_data = _fetch_sec_json(facts_url)

    quarters = []
    if facts_data and "facts" in facts_data and "us-gaap" in facts_data["facts"]:
        gaap = facts_data["facts"]["us-gaap"]

        rev_map = _get_best_quarterly_series(gaap, [
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
            "InterestAndDividendIncomeOperating"
        ], unit="USD")

        ni_map = _get_best_quarterly_series(gaap, [
            "NetIncomeLoss",
            "ProfitLoss"
        ], unit="USD")

        gp_map = _get_best_quarterly_series(gaap, [
            "GrossProfit"
        ], unit="USD")

        cor_map = _get_best_quarterly_series(gaap, [
            "CostOfGoodsAndServicesSold",
            "CostOfRevenue",
            "CostOfGoodsSold"
        ], unit="USD")

        eps_map = _get_best_quarterly_series(gaap, [
            "EarningsPerShareDiluted",
            "EarningsPerShareBasic"
        ], unit="USD/shares")

        # Collect union of available quarter end dates
        all_dates = sorted(list(set(list(rev_map.keys()) + list(ni_map.keys()))), reverse=True)[:8]

        for d in all_dates:
            rev_entry = rev_map.get(d)
            ni_entry = ni_map.get(d)
            gp_entry = gp_map.get(d)
            cor_entry = cor_map.get(d)
            eps_entry = eps_map.get(d)

            rev_val = rev_entry["val"] if rev_entry else None
            ni_val = ni_entry["val"] if ni_entry else None
            eps_val = eps_entry["val"] if eps_entry else None

            gp_val = None
            if gp_entry:
                gp_val = gp_entry["val"]
            elif rev_val is not None and cor_entry:
                gp_val = rev_val - cor_entry["val"]

            # Calculate margins
            gross_margin = None
            if gp_val is not None and rev_val and rev_val > 0:
                gross_margin = round((gp_val / rev_val) * 100, 2)

            net_margin = None
            if ni_val is not None and rev_val and rev_val > 0:
                net_margin = round((ni_val / rev_val) * 100, 2)

            fp = ""
            fy = ""
            form = ""
            for item in (rev_entry, ni_entry, eps_entry):
                if item:
                    fp = item.get("fp", fp)
                    fy = str(item.get("fy", fy))
                    form = item.get("form", form)
                    if fp and fy:
                        break

            period_label = f"{fy} {fp}".strip() if (fy and fp) else d

            quarters.append({
                "period": period_label,
                "end_date": d,
                "form": form,
                "revenue": rev_val,
                "net_income": ni_val,
                "diluted_eps": eps_val,
                "gross_margin": gross_margin,
                "net_margin": net_margin
            })

    if not quarters and not filings:
        return {
            "ticker": ticker,
            "cik": cik,
            "company_name": company_name,
            "quarters": [],
            "filings": [],
            "error": f"Data unavailable: No SEC EDGAR facts found for {ticker}",
            "source": "SEC EDGAR",
            "updated_at": datetime.utcnow().isoformat()
        }

    return {
        "ticker": ticker,
        "cik": cik,
        "company_name": company_name,
        "quarters": quarters,
        "filings": filings,
        "error": None,
        "source": "SEC EDGAR (data.sec.gov)",
        "updated_at": datetime.utcnow().isoformat()
    }
