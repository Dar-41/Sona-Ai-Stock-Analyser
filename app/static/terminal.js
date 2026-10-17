/**
 * Sona Ai Terminal - Core Application Logic
 * Function key navigation, command parser, real-time Canvas charts, and dense data panel views.
 */

// State
const AppState = {
    activeTab: 'mkts',
    activeTicker: 'AAPL',
    activeRange: '1Y',
    universe: ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM", "V", "SPY", "QQQ"],
    watchlist: JSON.parse(localStorage.getItem('sona_watchlist')) || ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM", "V", "SPY", "QQQ"],
    cache: {
        mkts: null,
        quote: {},
        fa: {},
        risk: null,
        news: null,
        eco: null
    }
};

// Utilities
function formatNumber(val, decimals = 2) {
    if (val === null || val === undefined || isNaN(val)) return 'N/A';
    return Number(val).toLocaleString('en-US', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals
    });
}

function formatCurrency(val) {
    if (val === null || val === undefined || isNaN(val)) return 'N/A';
    const absVal = Math.abs(val);
    const sign = val < 0 ? '-' : '';
    if (absVal >= 1e12) return `${sign}$${(absVal / 1e12).toFixed(2)}T`;
    if (absVal >= 1e9) return `${sign}$${(absVal / 1e9).toFixed(2)}B`;
    if (absVal >= 1e6) return `${sign}$${(absVal / 1e6).toFixed(2)}M`;
    if (absVal >= 1e3) return `${sign}$${(absVal / 1e3).toFixed(2)}K`;
    return `${sign}$${absVal.toFixed(2)}`;
}

function formatChange(chg, pct) {
    if (chg === null || chg === undefined || isNaN(chg)) return '<span>N/A</span>';
    const isUp = chg > 0;
    const isDown = chg < 0;
    const cls = isUp ? 'val-up' : (isDown ? 'val-down' : 'val-neutral');
    const sign = isUp ? '+' : '';
    const pctStr = pct !== null && pct !== undefined ? ` (${sign}${Number(pct).toFixed(2)}%)` : '';
    return `<span class="${cls}">${sign}${Number(chg).toFixed(2)}${pctStr}</span>`;
}

function formatTimestamp(isoStr) {
    if (!isoStr) return '--';
    try {
        const d = new Date(isoStr);
        return d.toISOString().replace('T', ' ').substring(0, 19) + ' UTC';
    } catch {
        return isoStr;
    }
}

// ---------------- Navigation & Command Bar ----------------

function switchTab(tabId) {
    AppState.activeTab = tabId;
    document.querySelectorAll('.f-tab').forEach(b => {
        b.classList.toggle('active', b.dataset.tab === tabId);
    });
    document.querySelectorAll('.tab-pane').forEach(p => {
        p.classList.toggle('active', p.id === `tab-${tabId}`);
    });

    setStatusMsg(`Switched to [${tabId.toUpperCase()}] tab. Real-time cached data.`);
    loadActiveTabData();
}

function setStatusMsg(msg) {
    const el = document.getElementById('footer-status-msg');
    if (el) el.textContent = msg;
}

function ensureTickerInUniverse(ticker) {
    const sym = ticker.trim().toUpperCase();
    if (!sym) return;
    if (!AppState.universe.includes(sym)) {
        AppState.universe.push(sym);
    }
    const sel = document.getElementById('active-ticker-select');
    if (sel) {
        let exists = false;
        for (let i = 0; i < sel.options.length; i++) {
            if (sel.options[i].value === sym) { exists = true; break; }
        }
        if (!exists) {
            const opt = document.createElement('option');
            opt.value = sym;
            opt.textContent = sym;
            sel.appendChild(opt);
        }
    }
    const nSel = document.getElementById('news-ticker-filter');
    if (nSel) {
        let exists = false;
        for (let i = 0; i < nSel.options.length; i++) {
            if (nSel.options[i].value === sym) { exists = true; break; }
        }
        if (!exists) {
            const opt = document.createElement('option');
            opt.value = sym;
            opt.textContent = sym;
            nSel.appendChild(opt);
        }
    }
}

function executeCommand(inputRaw) {
    const raw = (inputRaw || '').trim().toUpperCase();
    if (!raw) return;

    setStatusMsg(`Executing command: ${raw}...`);

    const parts = raw.split(/\s+/);
    const cmd = parts[0];
    const sub = parts[1] || '';

    // Direct tab commands
    const tabMap = {
        'MKTS': 'mkts', 'MARKET': 'mkts', 'MARKETS': 'mkts',
        'QUOTE': 'quote', 'Q': 'quote',
        'FA': 'fa', 'FUNDAMENTALS': 'fa',
        'RISK': 'risk',
        'NEWS': 'news',
        'ECO': 'eco', 'MACRO': 'eco'
    };

    if (tabMap[cmd]) {
        switchTab(tabMap[cmd]);
        return;
    }

    // Ticker commands (Accepts ANY ticker from Yahoo Finance)
    const cleanSym = cmd.replace(/[^A-Z0-9\.\-\^=]/g, '');
    if (cleanSym.length >= 1) {
        ensureTickerInUniverse(cleanSym);
        AppState.activeTicker = cleanSym;
        const sel = document.getElementById('active-ticker-select');
        if (sel) sel.value = cleanSym;

        if (sub === 'FA') {
            switchTab('fa');
        } else if (sub === 'RISK') {
            switchTab('risk');
        } else if (sub === 'NEWS') {
            switchTab('news');
            const nSel = document.getElementById('news-ticker-filter');
            if (nSel) nSel.value = cleanSym;
        } else {
            switchTab('quote');
        }
        return;
    }

    setStatusMsg(`Unknown command '${raw}'. Examples: AAPL, TSM, AMD FA, NFLX RISK, ECO, MKTS.`);
}

// ---------------- Data Loaders ----------------

async function loadActiveTabData() {
    switch (AppState.activeTab) {
        case 'mkts':
            await loadMarketOverview();
            break;
        case 'quote':
            await loadQuoteDetail();
            break;
        case 'fa':
            await loadFundamentals();
            break;
        case 'risk':
            await loadRiskMetrics();
            break;
        case 'news':
            await loadNews();
            break;
        case 'eco':
            await loadEconomicData();
            break;
    }
}

// 1. MKTS
async function loadMarketOverview() {
    try {
        const wlParam = AppState.watchlist.join(',');
        const res = await fetch(`/api/mkts?watchlist=${wlParam}`);
        const data = await res.json();
        AppState.cache.mkts = data;

        // Render Macro Strip
        if (data.macro_strip) {
            const ms = data.macro_strip;
            document.getElementById('ms-fedfunds').textContent = ms.fed_funds !== null ? `${ms.fed_funds}%` : 'N/A';
            document.getElementById('ms-10y').textContent = ms.yield_10y !== null ? `${ms.yield_10y}%` : 'N/A';
            document.getElementById('ms-spread').textContent = ms.spread_2s10s !== null ? `${ms.spread_2s10s > 0 ? '+' : ''}${ms.spread_2s10s}%` : 'N/A';
            document.getElementById('ms-cpi').textContent = ms.cpi_yoy !== null ? `${ms.cpi_yoy}%` : 'N/A';
            document.getElementById('ms-unrate').textContent = ms.unemployment_rate !== null ? `${ms.unemployment_rate}%` : 'N/A';
            document.getElementById('macro-strip-meta').textContent = `SRC: ${ms.source} | UPDATED: ${formatTimestamp(ms.updated_at)}`;

            // Cards in MKTS
            document.getElementById('card-fedfunds').textContent = ms.fed_funds !== null ? `${ms.fed_funds}%` : 'N/A';
            document.getElementById('card-3m').textContent = ms.yield_3m !== null ? `${ms.yield_3m}%` : 'N/A';
            document.getElementById('card-2y').textContent = ms.yield_2y !== null ? `${ms.yield_2y}%` : 'N/A';
            document.getElementById('card-10y').textContent = ms.yield_10y !== null ? `${ms.yield_10y}%` : 'N/A';
            document.getElementById('card-spread').textContent = ms.spread_2s10s !== null ? `${ms.spread_2s10s > 0 ? '+' : ''}${ms.spread_2s10s}%` : 'N/A';
            document.getElementById('card-cpi').textContent = ms.cpi_yoy !== null ? `${ms.cpi_yoy}%` : 'N/A';
            document.getElementById('card-unrate').textContent = ms.unemployment_rate !== null ? `${ms.unemployment_rate}%` : 'N/A';
            document.getElementById('mkts-macro-time').textContent = `UPDATED: ${formatTimestamp(ms.updated_at)}`;
        }

        // Render Indices Table
        const idxTbody = document.querySelector('#market-indices-table tbody');
        if (data.market_indices && data.market_indices.length > 0) {
            const indexNames = {
                'SPY': 'S&P 500 ETF Trust',
                'QQQ': 'Invesco Nasdaq 100',
                'DIA': 'Dow Jones Industrial Avg',
                'IWM': 'Russell 2000 Small Cap',
                '^VIX': 'CBOE Volatility Index'
            };
            idxTbody.innerHTML = data.market_indices.map(item => {
                if (item.error) {
                    return `<tr>
                        <td><strong>${item.ticker}</strong></td>
                        <td>${indexNames[item.ticker] || item.ticker}</td>
                        <td colspan="6" class="val-down">${item.error}</td>
                    </tr>`;
                }
                return `<tr>
                    <td><strong>${item.ticker}</strong></td>
                    <td>${indexNames[item.ticker] || item.ticker}</td>
                    <td class="num">${formatNumber(item.price)}</td>
                    <td class="num">${formatChange(item.change, null)}</td>
                    <td class="num">${formatChange(item.pct_change ? 1 : -1, item.pct_change)}</td>
                    <td class="num">${formatNumber(item.day_high)}</td>
                    <td class="num">${formatNumber(item.day_low)}</td>
                    <td class="num">${formatNumber(item.volume, 0)}</td>
                </tr>`;
            }).join('');
            document.getElementById('mkts-indices-time').textContent = `UPDATED: ${formatTimestamp(data.updated_at)}`;
        }

        // Render Watchlist Table
        const wlTbody = document.querySelector('#watchlist-table tbody');
        if (data.watchlist && data.watchlist.length > 0) {
            wlTbody.innerHTML = data.watchlist.map(item => {
                if (item.error) {
                    return `<tr>
                        <td><strong>${item.ticker}</strong></td>
                        <td colspan="6" class="val-down">${item.error}</td>
                        <td><button class="micro-btn" onclick="openQuoteFor('${item.ticker}')">VIEW</button></td>
                    </tr>`;
                }
                return `<tr>
                    <td><strong>${item.ticker}</strong></td>
                    <td class="num">${formatNumber(item.price)}</td>
                    <td class="num">${formatChange(item.change, null)}</td>
                    <td class="num">${formatChange(item.pct_change ? 1 : -1, item.pct_change)}</td>
                    <td class="num">${formatNumber(item.day_high)}</td>
                    <td class="num">${formatNumber(item.day_low)}</td>
                    <td class="num">${formatNumber(item.volume, 0)}</td>
                    <td><button class="micro-btn" onclick="openQuoteFor('${item.ticker}')">QUOTE &gt;</button></td>
                </tr>`;
            }).join('');
            document.getElementById('mkts-watchlist-time').textContent = `UPDATED: ${formatTimestamp(data.updated_at)}`;
        }
    } catch (e) {
        console.error('Error loading MKTS:', e);
        setStatusMsg('Error loading MKTS data: ' + e.message);
    }
}

window.openQuoteFor = function(ticker) {
    AppState.activeTicker = ticker;
    const sel = document.getElementById('active-ticker-select');
    if (sel) sel.value = ticker;
    switchTab('quote');
};

// 2. QUOTE
async function loadQuoteDetail() {
    const ticker = AppState.activeTicker;
    const range = AppState.activeRange;
    try {
        const res = await fetch(`/api/quote/${ticker}?range=${range}`);
        const data = await res.json();
        AppState.cache.quote[ticker] = data;

        document.getElementById('quote-ticker-symbol').textContent = ticker;
        document.getElementById('quote-panel-time').textContent = `UPDATED: ${formatTimestamp(data.updated_at)}`;

        if (data.error && !data.quote) {
            document.getElementById('quote-price').textContent = 'DATA UNAVAILABLE';
            document.getElementById('quote-chg').textContent = data.error;
            return;
        }

        const q = data.quote;
        if (q) {
            document.getElementById('quote-price').textContent = formatNumber(q.price);
            document.getElementById('quote-chg').innerHTML = formatChange(q.change, q.pct_change);
            document.getElementById('qm-prevclose').textContent = formatNumber(q.prev_close);
            document.getElementById('qm-dayhigh').textContent = formatNumber(q.day_high);
            document.getElementById('qm-daylow').textContent = formatNumber(q.day_low);
            document.getElementById('qm-52high').textContent = formatNumber(q.high52);
            document.getElementById('qm-52low').textContent = formatNumber(q.low52);
            document.getElementById('qm-ma50').textContent = formatNumber(q.ma50);
            document.getElementById('qm-ma200').textContent = formatNumber(q.ma200);
            document.getElementById('qm-volume').textContent = formatNumber(q.volume, 0);
        }

        // Render Canvas Charts
        if (data.candles && data.candles.length > 0) {
            renderPriceCanvas(data.candles, q ? q.ma50 : null, q ? q.ma200 : null);
            renderVolumeCanvas(data.candles);
        }
    } catch (e) {
        console.error('Error loading quote:', e);
        setStatusMsg('Error loading Quote data: ' + e.message);
    }
}

// 3. FA (Fundamentals)
async function loadFundamentals() {
    const ticker = AppState.activeTicker;
    try {
        const res = await fetch(`/api/fundamentals/${ticker}`);
        const data = await res.json();
        AppState.cache.fa[ticker] = data;

        document.getElementById('fa-ticker-display').textContent = ticker;
        document.getElementById('fa-company-name').textContent = data.company_name || ticker;
        document.getElementById('fa-cik-display').textContent = `CIK: ${data.cik || 'N/A'}`;
        document.getElementById('fa-updated-time').textContent = `UPDATED: ${formatTimestamp(data.updated_at)}`;

        const noteEl = document.getElementById('fa-etf-note');
        if (data.note) {
            noteEl.style.display = 'block';
            noteEl.textContent = data.note;
        } else {
            noteEl.style.display = 'none';
        }

        // Quarters Table
        const qTbody = document.querySelector('#fa-quarters-table tbody');
        if (data.error && (!data.quarters || data.quarters.length === 0)) {
            qTbody.innerHTML = `<tr><td colspan="7" class="val-down">${data.error}</td></tr>`;
        } else if (data.quarters && data.quarters.length > 0) {
            qTbody.innerHTML = data.quarters.map(q => {
                return `<tr>
                    <td><strong>${q.period}</strong></td>
                    <td>${q.end_date}</td>
                    <td class="num">${formatCurrency(q.revenue)}</td>
                    <td class="num ${q.net_income >= 0 ? 'gain' : 'loss'}">${formatCurrency(q.net_income)}</td>
                    <td class="num ${q.diluted_eps >= 0 ? 'gain' : 'loss'}">${q.diluted_eps !== null ? '$' + formatNumber(q.diluted_eps) : 'N/A'}</td>
                    <td class="num">${q.gross_margin !== null ? formatNumber(q.gross_margin) + '%' : 'N/A'}</td>
                    <td class="num ${q.net_margin >= 0 ? 'gain' : 'loss'}">${q.net_margin !== null ? formatNumber(q.net_margin) + '%' : 'N/A'}</td>
                </tr>`;
            }).join('');
        } else {
            qTbody.innerHTML = `<tr><td colspan="7" class="loading-cell">No quarterly XBRL facts available for ${ticker}.</td></tr>`;
        }

        // Filings Table
        const fTbody = document.querySelector('#fa-filings-table tbody');
        if (data.filings && data.filings.length > 0) {
            fTbody.innerHTML = data.filings.map(f => {
                return `<tr>
                    <td><strong class="highlight-ma50">${f.form}</strong></td>
                    <td>${f.date}</td>
                    <td>${f.description}</td>
                    <td><a href="${f.url}" target="_blank" rel="noopener" class="link-btn">[OPEN SEC ARCHIVE]</a></td>
                </tr>`;
            }).join('');
        } else {
            fTbody.innerHTML = `<tr><td colspan="4" class="loading-cell">No official filings records found.</td></tr>`;
        }
    } catch (e) {
        console.error('Error loading FA:', e);
        setStatusMsg('Error loading Fundamentals: ' + e.message);
    }
}

// 4. RISK
async function loadRiskMetrics() {
    try {
        const wlParam = AppState.watchlist.join(',');
        const res = await fetch(`/api/risk?watchlist=${wlParam}`);
        const data = await res.json();
        AppState.cache.risk = data;

        document.getElementById('risk-updated-time').textContent = `UPDATED: ${formatTimestamp(data.updated_at)}`;

        // Table
        const tbody = document.querySelector('#risk-metrics-table tbody');
        if (data.metrics && data.metrics.length > 0) {
            tbody.innerHTML = data.metrics.map(m => {
                if (m.error) {
                    return `<tr>
                        <td><strong>${m.ticker}</strong></td>
                        <td colspan="7" class="val-down">${m.error}</td>
                    </tr>`;
                }
                const annRetCls = m.annualized_return >= 0 ? 'gain' : 'loss';
                const sharpeCls = m.sharpe_ratio >= 1.0 ? 'gain' : (m.sharpe_ratio < 0 ? 'loss' : 'val-neutral');
                return `<tr>
                    <td><strong>${m.ticker}</strong></td>
                    <td class="num ${annRetCls}">${m.annualized_return !== null ? (m.annualized_return * 100).toFixed(2) + '%' : 'N/A'}</td>
                    <td class="num">${m.annualized_volatility !== null ? (m.annualized_volatility * 100).toFixed(2) + '%' : 'N/A'}</td>
                    <td class="num ${sharpeCls}">${formatNumber(m.sharpe_ratio)}</td>
                    <td class="num">${formatNumber(m.beta)}</td>
                    <td class="num loss">${m.max_drawdown !== null ? (m.max_drawdown * 100).toFixed(2) + '%' : 'N/A'}</td>
                    <td class="num">${m.risk_free_rate !== null ? (m.risk_free_rate * 100).toFixed(2) + '%' : 'N/A'}</td>
                    <td class="num">${m.data_points || 252}</td>
                </tr>`;
            }).join('');
        }

        // Correlation Heatmap
        renderCorrelationHeatmap(data.correlation);
    } catch (e) {
        console.error('Error loading RISK:', e);
        setStatusMsg('Error loading Risk metrics: ' + e.message);
    }
}

function renderCorrelationHeatmap(corrData) {
    const container = document.getElementById('correlation-matrix-container');
    if (!corrData || !corrData.tickers || corrData.tickers.length === 0) {
        container.innerHTML = '<div class="loading-cell">Correlation data unavailable.</div>';
        return;
    }

    const tickers = corrData.tickers;
    const matrix = corrData.matrix;

    let html = '<table class="heatmap-table"><thead><tr><th>TKR</th>';
    tickers.forEach(t => {
        html += `<th>${t}</th>`;
    });
    html += '</tr></thead><tbody>';

    for (let i = 0; i < tickers.length; i++) {
        html += `<tr><th>${tickers[i]}</th>`;
        for (let j = 0; j < tickers.length; j++) {
            const val = matrix[i][j];
            const color = getCorrelationColor(val);
            html += `<td style="background-color:${color.bg}; color:${color.fg};">${val.toFixed(2)}</td>`;
        }
        html += '</tr>';
    }
    html += '</tbody></table>';
    container.innerHTML = html;
}

function getCorrelationColor(val) {
    if (val >= 0.999) {
        return { bg: '#2b1b00', fg: '#ffaa00' };
    }
    if (val > 0) {
        // green scale
        const alpha = Math.min(val, 1.0) * 0.45;
        return { bg: `rgba(0, 255, 102, ${alpha.toFixed(2)})`, fg: '#ffffff' };
    } else {
        // red scale
        const alpha = Math.min(Math.abs(val), 1.0) * 0.45;
        return { bg: `rgba(255, 59, 48, ${alpha.toFixed(2)})`, fg: '#ffffff' };
    }
}

// 5. NEWS
async function loadNews() {
    const filterTicker = document.getElementById('news-ticker-filter').value;
    const url = filterTicker === 'ALL' ? '/api/news' : `/api/news?ticker=${filterTicker}`;
    try {
        const res = await fetch(url);
        const data = await res.json();
        AppState.cache.news = data;

        document.getElementById('news-updated-time').textContent = `UPDATED: ${formatTimestamp(data.updated_at)}`;

        // Summary cards
        const sumGrid = document.getElementById('sentiment-summary-grid');
        const summary = data.summary || {};
        const sumTickers = Object.keys(summary);
        if (sumTickers.length > 0) {
            sumGrid.innerHTML = sumTickers.map(t => {
                const s = summary[t];
                const netCls = s.net_sentiment > 0 ? 'gain' : (s.net_sentiment < 0 ? 'loss' : 'val-neutral');
                return `<div class="sent-card">
                    <div class="sent-card-header">
                        <span>${t}</span>
                        <span class="badge ${s.net_sentiment > 0 ? 'badge-pos' : (s.net_sentiment < 0 ? 'badge-neg' : 'badge-neu')}">
                            ${s.net_sentiment > 0 ? 'BULLISH' : (s.net_sentiment < 0 ? 'BEARISH' : 'NEUTRAL')}
                        </span>
                    </div>
                    <div class="sent-card-score ${netCls}">
                        NET: ${s.net_sentiment > 0 ? '+' : ''}${s.net_sentiment}
                    </div>
                    <div class="sent-card-breakdown">
                        <span style="color:#00ff66;">+${s.positive}</span>
                        <span style="color:#ffaa00;">~${s.neutral}</span>
                        <span style="color:#ff3b30;">-${s.negative}</span>
                        <span style="margin-left:auto;">${(s.avg_confidence * 100).toFixed(0)}% CF</span>
                    </div>
                </div>`;
            }).join('');
        } else {
            sumGrid.innerHTML = '<div class="loading-cell">No sentiment summaries available.</div>';
        }

        // Articles Table
        const tbody = document.querySelector('#news-articles-table tbody');
        const articlesMap = data.articles || {};
        let allArticles = [];
        Object.keys(articlesMap).forEach(t => {
            allArticles = allArticles.concat(articlesMap[t]);
        });

        if (allArticles.length > 0) {
            tbody.innerHTML = allArticles.map(a => {
                let badgeClass = 'badge-neu';
                if (a.sentiment_label === 'positive') badgeClass = 'badge-pos';
                if (a.sentiment_label === 'negative') badgeClass = 'badge-neg';

                const conf = a.sentiment_score !== null ? (a.sentiment_score * 100).toFixed(1) + '%' : '--';
                return `<tr>
                    <td><strong>${a.ticker}</strong></td>
                    <td><span class="badge ${badgeClass}">${(a.sentiment_label || 'NEUTRAL').toUpperCase()}</span></td>
                    <td class="num">${conf}</td>
                    <td><a href="${a.url}" target="_blank" rel="noopener" class="news-link">${a.title}</a></td>
                    <td>${a.publisher}</td>
                    <td>${a.published_at}</td>
                    <td><span class="badge badge-standard">${a.feed_source}</span></td>
                </tr>`;
            }).join('');
        } else {
            tbody.innerHTML = '<tr><td colspan="7" class="loading-cell">No news headlines cached.</td></tr>';
        }
    } catch (e) {
        console.error('Error loading news:', e);
        setStatusMsg('Error loading News: ' + e.message);
    }
}

// 6. ECO
async function loadEconomicData() {
    try {
        const res = await fetch('/api/eco');
        const data = await res.json();
        AppState.cache.eco = data;

        document.getElementById('eco-updated-time').textContent = `UPDATED: ${formatTimestamp(data.updated_at)}`;

        // Yield curve strip
        if (data.yield_curve) {
            data.yield_curve.forEach(y => {
                if (y.tenor === '3M') document.getElementById('yc-3m').textContent = `${y.rate}%`;
                if (y.tenor === '2Y') document.getElementById('yc-2y').textContent = `${y.rate}%`;
                if (y.tenor === '10Y') document.getElementById('yc-10y').textContent = `${y.rate}%`;
            });
            renderYieldCurveCanvas(data.yield_curve);
        }

        // Rates chart
        if (data.rates) {
            renderRatesTrendCanvas(data.rates);
        }

        // CPI YoY chart
        if (data.cpi_yoy) {
            renderCpiCanvas(data.cpi_yoy);
        }

        // Unemployment chart
        if (data.unemployment) {
            renderUnrateCanvas(data.unemployment);
        }
    } catch (e) {
        console.error('Error loading ECO:', e);
        setStatusMsg('Error loading Economic data: ' + e.message);
    }
}

// ---------------- High-Performance Terminal Canvas Charting Engine ----------------

function renderPriceCanvas(candles, ma50Val, ma200Val) {
    const canvas = document.getElementById('quote-price-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.parentElement.clientWidth || 800;
    const height = 360;
    canvas.width = width;
    canvas.height = height;

    ctx.fillStyle = '#040404';
    ctx.fillRect(0, 0, width, height);

    if (candles.length < 2) return;

    // Compute range
    let minP = Infinity;
    let maxP = -Infinity;
    candles.forEach(c => {
        if (c.low < minP) minP = c.low;
        if (c.high > maxP) maxP = c.high;
    });

    const pad = (maxP - minP) * 0.08;
    minP = Math.max(0, minP - pad);
    maxP = maxP + pad;

    const padLeft = 20;
    const padRight = 65;
    const padTop = 20;
    const padBottom = 25;
    const chartW = width - padLeft - padRight;
    const chartH = height - padTop - padBottom;

    // Draw horizontal grid lines
    const gridCount = 5;
    ctx.strokeStyle = '#1a1200';
    ctx.fillStyle = '#b37700';
    ctx.font = '10px "IBM Plex Mono", monospace';
    ctx.textAlign = 'left';

    for (let i = 0; i <= gridCount; i++) {
        const y = padTop + (chartH / gridCount) * i;
        const priceAtY = maxP - ((maxP - minP) / gridCount) * i;
        ctx.beginPath();
        ctx.moveTo(padLeft, y);
        ctx.lineTo(width - padRight, y);
        ctx.stroke();

        ctx.fillText('$' + priceAtY.toFixed(2), width - padRight + 5, y + 3);
    }

    // Moving average helper (simple rolling window)
    function calcMA(pts, window) {
        const ma = [];
        for (let i = 0; i < pts.length; i++) {
            if (i < window - 1) {
                ma.push(null);
            } else {
                let sum = 0;
                for (let k = 0; k < window; k++) sum += pts[i - k].close;
                ma.push(sum / window);
            }
        }
        return ma;
    }

    const ma50 = calcMA(candles, 50);
    const ma200 = calcMA(candles, 200);

    const xStep = chartW / (candles.length - 1);

    // 1. Draw 200-day MA line (pink/red)
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = '#ff6b81';
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < candles.length; i++) {
        if (ma200[i] !== null) {
            const x = padLeft + i * xStep;
            const y = padTop + chartH - ((ma200[i] - minP) / (maxP - minP)) * chartH;
            if (!started) { ctx.moveTo(x, y); started = true; }
            else { ctx.lineTo(x, y); }
        }
    }
    ctx.stroke();

    // 2. Draw 50-day MA line (cyan)
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = '#00d2d3';
    ctx.beginPath();
    started = false;
    for (let i = 0; i < candles.length; i++) {
        if (ma50[i] !== null) {
            const x = padLeft + i * xStep;
            const y = padTop + chartH - ((ma50[i] - minP) / (maxP - minP)) * chartH;
            if (!started) { ctx.moveTo(x, y); started = true; }
            else { ctx.lineTo(x, y); }
        }
    }
    ctx.stroke();

    // 3. Draw Price Line with Amber Glow
    ctx.lineWidth = 2;
    ctx.strokeStyle = '#ffaa00';
    ctx.shadowColor = 'rgba(255, 170, 0, 0.4)';
    ctx.shadowBlur = 4;
    ctx.beginPath();
    for (let i = 0; i < candles.length; i++) {
        const x = padLeft + i * xStep;
        const y = padTop + chartH - ((candles[i].close - minP) / (maxP - minP)) * chartH;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    }
    ctx.stroke();
    ctx.shadowBlur = 0; // reset shadow

    // Draw date labels along X axis
    ctx.fillStyle = '#886600';
    ctx.textAlign = 'center';
    const dateInterval = Math.max(1, Math.floor(candles.length / 5));
    for (let i = 0; i < candles.length; i += dateInterval) {
        const x = padLeft + i * xStep;
        ctx.fillText(candles[i].date, x, height - 5);
    }
}

function renderVolumeCanvas(candles) {
    const canvas = document.getElementById('quote-volume-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.parentElement.clientWidth || 800;
    const height = 100;
    canvas.width = width;
    canvas.height = height;

    ctx.fillStyle = '#040404';
    ctx.fillRect(0, 0, width, height);

    if (candles.length < 2) return;

    let maxVol = 0;
    candles.forEach(c => { if (c.volume > maxVol) maxVol = c.volume; });
    if (maxVol === 0) return;

    const padLeft = 20;
    const padRight = 65;
    const padTop = 10;
    const padBottom = 15;
    const chartW = width - padLeft - padRight;
    const chartH = height - padTop - padBottom;
    const barWidth = Math.max(1, (chartW / candles.length) * 0.7);

    for (let i = 0; i < candles.length; i++) {
        const c = candles[i];
        const barH = (c.volume / maxVol) * chartH;
        const x = padLeft + (i / (candles.length - 1)) * chartW - barWidth / 2;
        const y = padTop + chartH - barH;

        ctx.fillStyle = c.close >= c.open ? 'rgba(0, 255, 102, 0.5)' : 'rgba(255, 59, 48, 0.5)';
        ctx.fillRect(x, y, barWidth, barH);
    }

    ctx.fillStyle = '#886600';
    ctx.font = '9px "IBM Plex Mono", monospace';
    ctx.textAlign = 'left';
    ctx.fillText('VOL: ' + (maxVol / 1e6).toFixed(1) + 'M', width - padRight + 5, padTop + 10);
}

function renderYieldCurveCanvas(curvePoints) {
    const canvas = document.getElementById('yield-curve-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.parentElement.clientWidth || 800;
    const height = 200;
    canvas.width = width;
    canvas.height = height;

    ctx.fillStyle = '#040404';
    ctx.fillRect(0, 0, width, height);

    if (!curvePoints || curvePoints.length === 0) return;

    const padLeft = 60;
    const padRight = 60;
    const padTop = 30;
    const padBottom = 40;
    const chartW = width - padLeft - padRight;
    const chartH = height - padTop - padBottom;

    let minR = Math.min(...curvePoints.map(p => p.rate)) - 0.5;
    let maxR = Math.max(...curvePoints.map(p => p.rate)) + 0.5;
    minR = Math.max(0, minR);

    // Grid lines
    ctx.strokeStyle = '#1f1400';
    ctx.fillStyle = '#ffaa00';
    ctx.font = '11px "IBM Plex Mono", monospace';
    ctx.textAlign = 'right';

    for (let i = 0; i <= 4; i++) {
        const y = padTop + (chartH / 4) * i;
        const rVal = maxR - ((maxR - minR) / 4) * i;
        ctx.beginPath();
        ctx.moveTo(padLeft, y);
        ctx.lineTo(width - padRight, y);
        ctx.stroke();
        ctx.fillText(rVal.toFixed(2) + '%', padLeft - 8, y + 4);
    }

    // Line
    ctx.strokeStyle = '#ffaa00';
    ctx.lineWidth = 2.5;
    ctx.beginPath();

    const xStep = chartW / (curvePoints.length - 1);
    for (let i = 0; i < curvePoints.length; i++) {
        const x = padLeft + i * xStep;
        const y = padTop + chartH - ((curvePoints[i].rate - minR) / (maxR - minR)) * chartH;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // Points & labels
    for (let i = 0; i < curvePoints.length; i++) {
        const x = padLeft + i * xStep;
        const y = padTop + chartH - ((curvePoints[i].rate - minR) / (maxR - minR)) * chartH;

        ctx.fillStyle = '#00e5ff';
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = '#ffffff';
        ctx.textAlign = 'center';
        ctx.fillText(curvePoints[i].rate + '%', x, y - 8);

        ctx.fillStyle = '#ffaa00';
        ctx.fillText(curvePoints[i].tenor, x, height - 15);
    }
}

function renderRatesTrendCanvas(ratesObj) {
    const canvas = document.getElementById('rates-trend-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.parentElement.clientWidth || 400;
    const height = 240;
    canvas.width = width;
    canvas.height = height;

    ctx.fillStyle = '#040404';
    ctx.fillRect(0, 0, width, height);

    const ffunds = ratesObj.fed_funds || [];
    const y2 = ratesObj.yield_2y || [];
    const y10 = ratesObj.yield_10y || [];

    if (ffunds.length < 2) return;

    const padLeft = 45;
    const padRight = 20;
    const padTop = 20;
    const padBottom = 25;
    const chartW = width - padLeft - padRight;
    const chartH = height - padTop - padBottom;

    let allVals = [...ffunds.map(x => x.value), ...y2.map(x => x.value), ...y10.map(x => x.value)];
    let minV = Math.min(...allVals) - 0.2;
    let maxV = Math.max(...allVals) + 0.2;
    minV = Math.max(0, minV);

    // Line drawing helper
    function drawLine(pts, color) {
        if (!pts || pts.length < 2) return;
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        for (let i = 0; i < pts.length; i++) {
            const x = padLeft + (i / (pts.length - 1)) * chartW;
            const y = padTop + chartH - ((pts[i].value - minV) / (maxV - minV)) * chartH;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        }
        ctx.stroke();
    }

    drawLine(ffunds, '#ffaa00');
    drawLine(y2, '#00d2d3');
    drawLine(y10, '#ff6b81');

    // Legend
    ctx.font = '9px "IBM Plex Mono", monospace';
    ctx.textAlign = 'left';
    ctx.fillStyle = '#ffaa00';
    ctx.fillText('FED FUNDS', padLeft + 10, padTop + 10);
    ctx.fillStyle = '#00d2d3';
    ctx.fillText('2Y YIELD', padLeft + 80, padTop + 10);
    ctx.fillStyle = '#ff6b81';
    ctx.fillText('10Y YIELD', padLeft + 140, padTop + 10);
}

function renderCpiCanvas(cpiPts) {
    const canvas = document.getElementById('cpi-trend-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.parentElement.clientWidth || 400;
    const height = 240;
    canvas.width = width;
    canvas.height = height;

    ctx.fillStyle = '#040404';
    ctx.fillRect(0, 0, width, height);

    if (!cpiPts || cpiPts.length < 2) return;

    const padLeft = 45;
    const padRight = 20;
    const padTop = 20;
    const padBottom = 25;
    const chartW = width - padLeft - padRight;
    const chartH = height - padTop - padBottom;

    const vals = cpiPts.map(x => x.value);
    let minV = Math.min(...vals) - 0.5;
    let maxV = Math.max(...vals) + 0.5;

    ctx.strokeStyle = '#00ff66';
    ctx.lineWidth = 2;
    ctx.beginPath();
    for (let i = 0; i < cpiPts.length; i++) {
        const x = padLeft + (i / (cpiPts.length - 1)) * chartW;
        const y = padTop + chartH - ((cpiPts[i].value - minV) / (maxV - minV)) * chartH;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    }
    ctx.stroke();

    ctx.fillStyle = '#00ff66';
    ctx.font = '10px "IBM Plex Mono", monospace';
    ctx.fillText(`LATEST CPI YoY: ${cpiPts[cpiPts.length - 1].value}%`, padLeft + 10, padTop + 12);
}

function renderUnrateCanvas(unratePts) {
    const canvas = document.getElementById('unrate-trend-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.parentElement.clientWidth || 800;
    const height = 200;
    canvas.width = width;
    canvas.height = height;

    ctx.fillStyle = '#040404';
    ctx.fillRect(0, 0, width, height);

    if (!unratePts || unratePts.length < 2) return;

    const padLeft = 45;
    const padRight = 20;
    const padTop = 20;
    const padBottom = 25;
    const chartW = width - padLeft - padRight;
    const chartH = height - padTop - padBottom;

    const vals = unratePts.map(x => x.value);
    let minV = Math.min(...vals) - 0.5;
    let maxV = Math.max(...vals) + 0.5;

    ctx.strokeStyle = '#3b82f6';
    ctx.lineWidth = 2;
    ctx.beginPath();
    for (let i = 0; i < unratePts.length; i++) {
        const x = padLeft + (i / (unratePts.length - 1)) * chartW;
        const y = padTop + chartH - ((unratePts[i].value - minV) / (maxV - minV)) * chartH;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    }
    ctx.stroke();

    ctx.fillStyle = '#3b82f6';
    ctx.font = '10px "IBM Plex Mono", monospace';
    ctx.fillText(`LATEST UNEMPLOYMENT: ${unratePts[unratePts.length - 1].value}%`, padLeft + 10, padTop + 12);
}

// ---------------- Watchlist Modal Manager ----------------

function setupWatchlistModal() {
    const openBtn = document.getElementById('toggle-watchlist-modal-btn');
    const closeBtn = document.getElementById('close-modal-btn');
    const modal = document.getElementById('watchlist-modal');
    const grid = document.getElementById('ticker-checkbox-grid');
    const saveBtn = document.getElementById('save-watchlist-btn');
    const addInput = document.getElementById('add-ticker-input');
    const addBtn = document.getElementById('add-ticker-btn');
    const addSugg = document.getElementById('add-ticker-suggestions');

    function renderCheckboxes() {
        grid.innerHTML = AppState.universe.map(t => {
            const checked = AppState.watchlist.includes(t) ? 'checked' : '';
            return `<label class="ticker-checkbox-label">
                <input type="checkbox" value="${t}" ${checked}> ${t}
            </label>`;
        }).join('');
    }

    if (openBtn && modal) {
        openBtn.addEventListener('click', () => {
            renderCheckboxes();
            modal.style.display = 'flex';
            if (addInput) addInput.value = '';
            if (addSugg) addSugg.style.display = 'none';
        });
    }

    if (closeBtn && modal) {
        closeBtn.addEventListener('click', () => { modal.style.display = 'none'; });
    }

    // Live search for any Yahoo Finance ticker inside the watchlist modal
    let addDebounce = null;
    if (addInput && addSugg) {
        addInput.addEventListener('input', () => {
            clearTimeout(addDebounce);
            const q = addInput.value.trim();
            if (!q) {
                addSugg.style.display = 'none';
                return;
            }
            addDebounce = setTimeout(async () => {
                try {
                    const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
                    const items = await res.json();
                    if (items && items.length > 0) {
                        addSugg.innerHTML = items.map(it => `
                            <div class="suggestion-item" data-sym="${it.symbol}">
                                <span class="sugg-sym">${it.symbol}</span>
                                <span class="sugg-name">${it.name}</span>
                                <span class="sugg-badge">${it.type || it.exchange}</span>
                            </div>
                        `).join('');
                        addSugg.style.display = 'block';

                        addSugg.querySelectorAll('.suggestion-item').forEach(el => {
                            el.addEventListener('click', () => {
                                addInput.value = el.dataset.sym;
                                addSugg.style.display = 'none';
                                doAddTicker();
                            });
                        });
                    } else {
                        addSugg.style.display = 'none';
                    }
                } catch (e) {
                    console.error('Search error:', e);
                }
            }, 200);
        });
    }

    function doAddTicker() {
        const sym = (addInput.value || '').trim().toUpperCase();
        if (!sym) return;
        ensureTickerInUniverse(sym);
        if (!AppState.watchlist.includes(sym)) {
            AppState.watchlist.push(sym);
        }
        localStorage.setItem('sona_watchlist', JSON.stringify(AppState.watchlist));
        renderCheckboxes();
        addInput.value = '';
        if (addSugg) addSugg.style.display = 'none';
        setStatusMsg(`Added ${sym} to watchlist. Ingesting from Yahoo Finance...`);
        loadMarketOverview();
    }

    if (addBtn) {
        addBtn.addEventListener('click', doAddTicker);
    }
    if (addInput) {
        addInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                doAddTicker();
            }
        });
    }

    if (saveBtn && modal) {
        saveBtn.addEventListener('click', () => {
            const selected = [];
            grid.querySelectorAll('input:checked').forEach(cb => selected.push(cb.value));
            if (selected.length === 0) {
                alert('Please select at least one ticker for your watchlist.');
                return;
            }
            AppState.watchlist = selected;
            localStorage.setItem('sona_watchlist', JSON.stringify(selected));
            modal.style.display = 'none';
            setStatusMsg(`Updated watchlist: ${selected.join(', ')}`);
            loadMarketOverview();
        });
    }
}

function setupCommandSearch() {
    const input = document.getElementById('cmd-input');
    const sugg = document.getElementById('cmd-suggestions');
    if (!input || !sugg) return;

    let debounce = null;

    input.addEventListener('input', () => {
        clearTimeout(debounce);
        const val = input.value.trim();
        const parts = val.split(/\s+/);
        const firstWord = parts[0];

        const knownTabs = ['MKTS', 'MARKET', 'QUOTE', 'FA', 'RISK', 'NEWS', 'ECO', 'MACRO'];
        if (knownTabs.includes(firstWord.toUpperCase()) || val.length === 0 || parts.length > 1) {
            sugg.style.display = 'none';
            return;
        }

        debounce = setTimeout(async () => {
            try {
                const res = await fetch(`/api/search?q=${encodeURIComponent(val)}`);
                const items = await res.json();
                if (items && items.length > 0) {
                    sugg.innerHTML = items.map(it => `
                        <div class="suggestion-item" data-sym="${it.symbol}">
                            <span class="sugg-sym">${it.symbol}</span>
                            <span class="sugg-name">${it.name}</span>
                            <span class="sugg-badge">${it.type || it.exchange}</span>
                        </div>
                    `).join('');
                    sugg.style.display = 'block';

                    sugg.querySelectorAll('.suggestion-item').forEach(el => {
                        el.addEventListener('click', () => {
                            const sym = el.dataset.sym;
                            sugg.style.display = 'none';
                            input.value = '';
                            executeCommand(sym);
                        });
                    });
                } else {
                    sugg.style.display = 'none';
                }
            } catch (e) {
                sugg.style.display = 'none';
            }
        }, 200);
    });

    document.addEventListener('click', (e) => {
        if (!input.contains(e.target) && !sugg.contains(e.target)) {
            sugg.style.display = 'none';
        }
    });
}

async function initUniverse() {
    try {
        const res = await fetch('/api/universe');
        const data = await res.json();
        if (data.universe && data.universe.length > 0) {
            data.universe.forEach(t => ensureTickerInUniverse(t));
        }
    } catch (e) {
        console.error('Error initializing universe:', e);
    }
}

// ---------------- Event Listeners & Bootstrapping ----------------

document.addEventListener('DOMContentLoaded', () => {
    // 1. Live UTC Clock
    setInterval(() => {
        const el = document.getElementById('live-clock');
        if (el) {
            const now = new Date();
            el.textContent = now.toTimeString().substring(0, 8) + ' UTC';
        }
    }, 1000);

    // 2. Tab Navigation Buttons
    document.querySelectorAll('.f-tab').forEach(b => {
        b.addEventListener('click', () => {
            switchTab(b.dataset.tab);
        });
    });

    // 3. Range Buttons in Quote
    document.querySelectorAll('.range-btn').forEach(b => {
        b.addEventListener('click', () => {
            document.querySelectorAll('.range-btn').forEach(x => x.classList.remove('active'));
            b.classList.add('active');
            AppState.activeRange = b.dataset.range;
            loadQuoteDetail();
        });
    });

    // 4. Command Bar
    const cmdInput = document.getElementById('cmd-input');
    const cmdBtn = document.getElementById('cmd-exec-btn');

    if (cmdInput) {
        cmdInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                executeCommand(cmdInput.value);
                cmdInput.value = '';
            }
        });
    }
    if (cmdBtn && cmdInput) {
        cmdBtn.addEventListener('click', () => {
            executeCommand(cmdInput.value);
            cmdInput.value = '';
        });
    }

    // 5. Function Keys F1-F6 Interceptor
    window.addEventListener('keydown', (e) => {
        // Only if not typing in text input
        if (document.activeElement === cmdInput && e.key !== 'Escape') {
            return;
        }

        const fMap = {
            'F1': 'mkts',
            'F2': 'quote',
            'F3': 'fa',
            'F4': 'risk',
            'F5': 'news',
            'F6': 'eco'
        };

        if (fMap[e.key]) {
            e.preventDefault();
            switchTab(fMap[e.key]);
        }
    });

    // 6. Active Ticker Selector
    const tickerSel = document.getElementById('active-ticker-select');
    if (tickerSel) {
        tickerSel.value = AppState.activeTicker;
        tickerSel.addEventListener('change', () => {
            AppState.activeTicker = tickerSel.value;
            setStatusMsg(`Active ticker set to ${AppState.activeTicker}`);
            if (['quote', 'fa', 'news'].includes(AppState.activeTab)) {
                loadActiveTabData();
            }
        });
    }

    // 7. News Filter
    const newsFilter = document.getElementById('news-ticker-filter');
    if (newsFilter) {
        newsFilter.addEventListener('change', () => {
            loadNews();
        });
    }

    // 8. Refresh Cache Button
    const refreshBtn = document.getElementById('refresh-cache-btn');
    if (refreshBtn) {
        refreshBtn.addEventListener('click', async () => {
            setStatusMsg('Triggering background cache refresh...');
            try {
                await fetch('/api/refresh', { method: 'POST' });
                setStatusMsg('Cache refresh initiated. Updating UI...');
                setTimeout(loadActiveTabData, 2500);
            } catch (e) {
                setStatusMsg('Refresh failed: ' + e.message);
            }
        });
    }

    // 9. Universe and Command Search
    initUniverse();
    setupCommandSearch();

    // 10. Watchlist Modal
    setupWatchlistModal();

    // 11. Initial Tab Load
    switchTab('mkts');

    // 12. Auto-polling every 30 seconds
    setInterval(() => {
        loadActiveTabData();
    }, 30000);
});
