"""Unit tests for every risk metric and cross-check verification.

Requirements:
- Unit tests for every metric using a small hand-calculated example:
  1. Daily log returns r_t = ln(P_t / P_{t-1})
  2. Annualized volatility = std(r) * sqrt(252) (sample std ddof=1)
  3. Annualized return = mean(r) * 252
  4. Sharpe ratio = (annualized return - risk-free rate) / annualized volatility
  5. Beta vs SPY = cov(r_stock, r_SPY) / var(r_SPY)
  6. Max drawdown = largest peak-to-trough decline of adjusted close
  7. Correlation matrix of daily returns
- Cross-check one ticker (AAPL): its latest price and 1Y volatility must
  match a manual calculation from the same yfinance data.
"""

import math
import numpy as np
import pytest
import yfinance as yf

from app.terminal.risk_calc import (
    compute_daily_log_returns,
    compute_annualized_volatility,
    compute_annualized_return,
    compute_sharpe_ratio,
    compute_beta,
    compute_max_drawdown,
    compute_metrics_for_ticker,
    compute_correlation_matrix
)
from app.terminal.data_fetchers.market import fetch_ticker_quote

# Hand-calculated example dataset
HAND_STOCK_PRICES = [100.0, 105.0, 102.0, 108.0]
HAND_SPY_PRICES = [200.0, 204.0, 202.0, 206.0]

# Exact analytical values:
r1 = math.log(105.0 / 100.0)
r2 = math.log(102.0 / 105.0)
r3 = math.log(108.0 / 102.0)
EXPECTED_LOG_RETURNS = [r1, r2, r3]

# Mean of log returns = (r1 + r2 + r3) / 3 = math.log(108/100) / 3
mean_r = math.log(108.0 / 100.0) / 3.0
EXPECTED_ANN_RETURN = mean_r * 252.0

# Sample variance of log returns: sum((r_i - mean_r)^2) / 2
var_r = ((r1 - mean_r)**2 + (r2 - mean_r)**2 + (r3 - mean_r)**2) / 2.0
std_r = math.sqrt(var_r)
EXPECTED_ANN_VOL = std_r * math.sqrt(252.0)

# Sharpe ratio with Rf = 0.045
EXPECTED_SHARPE = (EXPECTED_ANN_RETURN - 0.045) / EXPECTED_ANN_VOL

# SPY log returns:
m1 = math.log(204.0 / 200.0)
m2 = math.log(202.0 / 204.0)
m3 = math.log(206.0 / 202.0)
mean_m = math.log(206.0 / 200.0) / 3.0

var_m = ((m1 - mean_m)**2 + (m2 - mean_m)**2 + (m3 - mean_m)**2) / 2.0
cov_sm = ((r1 - mean_r)*(m1 - mean_m) + (r2 - mean_r)*(m2 - mean_m) + (r3 - mean_r)*(m3 - mean_m)) / 2.0
EXPECTED_BETA = cov_sm / var_m

# Max drawdown: peak at 105, trough at 102 -> (105 - 102) / 105 = 3 / 105
EXPECTED_MAX_DRAWDOWN = 3.0 / 105.0

# Pearson correlation between stock and spy
std_m = math.sqrt(var_m)
EXPECTED_CORR = cov_sm / (std_r * std_m)


def test_daily_log_returns():
    """Verify daily log returns r_t = ln(P_t / P_{t-1})."""
    computed = compute_daily_log_returns(HAND_STOCK_PRICES)
    assert len(computed) == 3
    for c, e in zip(computed, EXPECTED_LOG_RETURNS):
        assert abs(c - e) < 1e-12


def test_annualized_return():
    """Verify annualized return = mean(r) * 252."""
    log_returns = compute_daily_log_returns(HAND_STOCK_PRICES)
    ann_ret = compute_annualized_return(log_returns, trading_days=252)
    assert abs(ann_ret - EXPECTED_ANN_RETURN) < 1e-10


def test_annualized_volatility():
    """Verify annualized volatility = std(r) * sqrt(252)."""
    log_returns = compute_daily_log_returns(HAND_STOCK_PRICES)
    ann_vol = compute_annualized_volatility(log_returns, trading_days=252)
    assert abs(ann_vol - EXPECTED_ANN_VOL) < 1e-10


def test_sharpe_ratio():
    """Verify Sharpe ratio = (ann_return - Rf) / ann_vol."""
    sharpe = compute_sharpe_ratio(EXPECTED_ANN_RETURN, EXPECTED_ANN_VOL, risk_free_rate=0.045)
    assert abs(sharpe - EXPECTED_SHARPE) < 1e-10


def test_beta_vs_spy():
    """Verify Beta vs SPY = cov(r_stock, r_SPY) / var(r_SPY)."""
    r_stock = compute_daily_log_returns(HAND_STOCK_PRICES)
    r_spy = compute_daily_log_returns(HAND_SPY_PRICES)
    beta = compute_beta(r_stock, r_spy)
    assert abs(beta - EXPECTED_BETA) < 1e-10


def test_max_drawdown():
    """Verify Max drawdown = largest peak-to-trough decline of adjusted close."""
    mdd = compute_max_drawdown(HAND_STOCK_PRICES)
    assert abs(mdd - EXPECTED_MAX_DRAWDOWN) < 1e-10

    # Test an edge case where prices only rise: drawdown should be 0.0
    rising = [10.0, 20.0, 30.0, 40.0]
    assert compute_max_drawdown(rising) == 0.0

    # Test an edge case with a severe crash: 100 -> 50 = 50% drawdown
    crash = [100.0, 50.0, 75.0]
    assert abs(compute_max_drawdown(crash) - 0.50) < 1e-10


def test_correlation_matrix():
    """Verify correlation matrix computation across tickers."""
    r_stock = compute_daily_log_returns(HAND_STOCK_PRICES)
    r_spy = compute_daily_log_returns(HAND_SPY_PRICES)

    returns_dict = {
        "STOCK": r_stock,
        "SPY": r_spy
    }
    tickers, matrix = compute_correlation_matrix(returns_dict)

    assert tickers == ["STOCK", "SPY"]
    assert len(matrix) == 2
    assert abs(matrix[0][0] - 1.0) < 1e-10
    assert abs(matrix[1][1] - 1.0) < 1e-10
    assert abs(matrix[0][1] - EXPECTED_CORR) < 1e-6
    assert abs(matrix[1][0] - EXPECTED_CORR) < 1e-6


def test_metrics_for_ticker_composite():
    """Verify all metrics computed in composite function match individual formulas."""
    metrics = compute_metrics_for_ticker(
        prices=HAND_STOCK_PRICES,
        spy_prices=HAND_SPY_PRICES,
        risk_free_rate=0.045,
        trading_days=252
    )

    assert abs(metrics["annualized_return"] - EXPECTED_ANN_RETURN) < 1e-10
    assert abs(metrics["annualized_volatility"] - EXPECTED_ANN_VOL) < 1e-10
    assert abs(metrics["sharpe_ratio"] - EXPECTED_SHARPE) < 1e-10
    assert abs(metrics["beta"] - EXPECTED_BETA) < 1e-10
    assert abs(metrics["max_drawdown"] - EXPECTED_MAX_DRAWDOWN) < 1e-10
    assert metrics["data_points"] == 4


def test_crosscheck_ticker_price_and_volatility():
    """Cross-check AAPL: latest price and 1Y volatility must match manual calculation from same yfinance data."""
    ticker_sym = "AAPL"
    
    # 1. Fetch data directly via yfinance
    t = yf.Ticker(ticker_sym)
    hist = t.history(period="1y", auto_adjust=False)
    if hist.empty:
        hist = t.history(period="1y")
    
    assert not hist.empty, f"yfinance returned empty history for {ticker_sym}"
    
    # Take last 252 trading days (or full 1Y window if slightly less)
    window_df = hist.tail(252)
    assert len(window_df) >= 200, f"Insufficient trading days for {ticker_sym}"
    
    # Determine price series
    col = "Adj Close" if "Adj Close" in window_df.columns else "Close"
    adj_prices = window_df[col].tolist()
    
    # Manual step-by-step calculation:
    manual_log_returns = []
    for i in range(1, len(adj_prices)):
        manual_log_returns.append(math.log(adj_prices[i] / adj_prices[i - 1]))
    
    manual_mean = sum(manual_log_returns) / len(manual_log_returns)
    manual_sq_diff_sum = sum((r - manual_mean) ** 2 for r in manual_log_returns)
    manual_sample_var = manual_sq_diff_sum / (len(manual_log_returns) - 1)
    manual_sample_std = math.sqrt(manual_sample_var)
    manual_ann_vol = manual_sample_std * math.sqrt(252)
    
    # Calculation via our backend function:
    lib_log_returns = compute_daily_log_returns(adj_prices)
    lib_ann_vol = compute_annualized_volatility(lib_log_returns, 252)
    
    # Verify volatility matches exactly:
    assert abs(lib_ann_vol - manual_ann_vol) < 1e-10, (
        f"Library annualized vol ({lib_ann_vol}) does not match manual calc ({manual_ann_vol})"
    )
    
    # Check latest price match with backend fetcher:
    quote = fetch_ticker_quote(ticker_sym)
    assert quote.get("error") is None, f"Quote fetcher returned error: {quote.get('error')}"
    latest_price = quote["price"]
    
    # In yfinance, latest price is either last trade from fast_info or the last close from history
    last_close = round(float(hist["Close"].iloc[-1]), 2)
    fast_price = getattr(t.fast_info, "last_price", None)
    if fast_price is not None:
        fast_price = round(float(fast_price), 2)
    
    # Latest price should match fast_price or last_close within small market fluctuation
    assert (abs(latest_price - last_close) < 5.0) or (fast_price is not None and abs(latest_price - fast_price) < 0.1), (
        f"Fetched price {latest_price} does not match yfinance close {last_close} or fast_info {fast_price}"
    )

    print(f"\n[CROSS-CHECK SUCCESS] {ticker_sym} Latest Price: ${latest_price:.2f}, 1Y Ann Vol: {lib_ann_vol*100:.2f}% (Matches manual calculation: {manual_ann_vol*100:.2f}%)")
