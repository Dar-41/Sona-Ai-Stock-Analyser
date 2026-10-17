"""Mathematical formulas for Risk Metrics.

Definitions (using daily data for last 252 trading days on Adjusted Close prices):
- Daily log returns: r_t = ln(P_t / P_{t-1})
- Annualized volatility: std(r) * sqrt(252)  (ddof=1)
- Annualized return: mean(r) * 252
- Sharpe ratio: (annualized return - risk-free rate) / annualized volatility
  where risk-free rate = latest DGS3MO / 100
- Beta vs SPY: cov(r_stock, r_SPY) / var(r_SPY)
- Max drawdown: largest peak-to-trough decline of adjusted close: max_t ((peak_t - P_t) / peak_t)
- Correlation matrix: Pearson correlation matrix of daily log returns across tickers.
"""

from typing import List, Dict, Tuple, Optional
import numpy as np
import pandas as pd


def compute_daily_log_returns(prices: List[float]) -> np.ndarray:
    """Calculate daily log returns r_t = ln(P_t / P_{t-1})."""
    if len(prices) < 2:
        return np.array([])
    prices_arr = np.array(prices, dtype=float)
    if np.any(prices_arr <= 0):
        raise ValueError("Prices must be strictly positive to compute log returns.")
    return np.log(prices_arr[1:] / prices_arr[:-1])


def compute_annualized_volatility(log_returns: np.ndarray, trading_days: int = 252) -> float:
    """Annualized volatility = std(r) * sqrt(252), sample std (ddof=1)."""
    if len(log_returns) < 2:
        return 0.0
    return float(np.std(log_returns, ddof=1) * np.sqrt(trading_days))


def compute_annualized_return(log_returns: np.ndarray, trading_days: int = 252) -> float:
    """Annualized return = mean(r) * 252."""
    if len(log_returns) == 0:
        return 0.0
    return float(np.mean(log_returns) * trading_days)


def compute_sharpe_ratio(
    ann_return: float,
    ann_vol: float,
    risk_free_rate: float
) -> Optional[float]:
    """Sharpe ratio = (annualized return - risk-free rate) / annualized volatility."""
    if ann_vol <= 1e-9 or np.isnan(ann_vol):
        return None
    return float((ann_return - risk_free_rate) / ann_vol)


def compute_beta(
    stock_returns: np.ndarray,
    spy_returns: np.ndarray
) -> Optional[float]:
    """Beta vs SPY = cov(r_stock, r_SPY) / var(r_SPY)."""
    if len(stock_returns) != len(spy_returns) or len(stock_returns) < 2:
        return None
    
    # Filter out any NaN pairs
    valid_idx = (~np.isnan(stock_returns)) & (~np.isnan(spy_returns))
    s_clean = stock_returns[valid_idx]
    m_clean = spy_returns[valid_idx]

    if len(s_clean) < 2:
        return None

    var_m = np.var(m_clean, ddof=1)
    if var_m <= 1e-12:
        return None
    cov_sm = np.cov(s_clean, m_clean, ddof=1)[0, 1]
    return float(cov_sm / var_m)


def compute_max_drawdown(prices: List[float]) -> float:
    """Max drawdown = largest peak-to-trough decline of adjusted close over the period."""
    if len(prices) < 2:
        return 0.0
    prices_arr = np.array(prices, dtype=float)
    cumulative_max = np.maximum.accumulate(prices_arr)
    drawdowns = (cumulative_max - prices_arr) / cumulative_max
    return float(np.max(drawdowns))


def compute_metrics_for_ticker(
    prices: List[float],
    spy_prices: Optional[List[float]] = None,
    risk_free_rate: float = 0.045,  # e.g., 4.5% = 0.045
    trading_days: int = 252
) -> Dict[str, Optional[float]]:
    """Compute all risk metrics for a single ticker over the given prices (last 252 trading days)."""
    if len(prices) < 2:
        return {
            "annualized_return": None,
            "annualized_volatility": None,
            "sharpe_ratio": None,
            "beta": None,
            "max_drawdown": None,
            "data_points": len(prices)
        }

    log_returns = compute_daily_log_returns(prices)
    ann_return = compute_annualized_return(log_returns, trading_days)
    ann_vol = compute_annualized_volatility(log_returns, trading_days)
    sharpe = compute_sharpe_ratio(ann_return, ann_vol, risk_free_rate)
    mdd = compute_max_drawdown(prices)

    beta = None
    if spy_prices is not None and len(spy_prices) == len(prices):
        spy_log_returns = compute_daily_log_returns(spy_prices)
        beta = compute_beta(log_returns, spy_log_returns)

    return {
        "annualized_return": ann_return,
        "annualized_volatility": ann_vol,
        "sharpe_ratio": sharpe,
        "beta": beta,
        "max_drawdown": mdd,
        "data_points": len(prices)
    }


def compute_correlation_matrix(
    returns_by_ticker: Dict[str, np.ndarray]
) -> Tuple[List[str], List[List[float]]]:
    """Compute correlation matrix from a dictionary of ticker -> daily log returns."""
    df = pd.DataFrame(returns_by_ticker).dropna()
    tickers = list(df.columns)
    if df.empty or len(tickers) == 0:
        return [], []
    corr_df = df.corr()
    matrix = []
    for t1 in tickers:
        row = []
        for t2 in tickers:
            val = corr_df.loc[t1, t2]
            row.append(float(val) if not np.isnan(val) else 0.0)
        matrix.append(row)
    return tickers, matrix
