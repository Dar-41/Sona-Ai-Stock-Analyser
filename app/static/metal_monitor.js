/**
 * Sona AI Macro, Commodities & Energy Terminal - Application Logic
 * Zero mock data. Real Yahoo Finance & FRED APIs.
 */

// Embed Mode Detection
if (typeof window !== 'undefined' && window.location) {
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('embed') === 'true') {
        document.addEventListener('DOMContentLoaded', () => {
            document.body.classList.add('is-embed');
        });
    }
}

const AppState = {
    activeTab: 'overview',
    activeModalSymbol: null,
    activeModalName: null,
    activeTimeframe: '1Y',
    activeFilters: { finance: 'all', metals: 'all', energy: 'all' },
    cache: {
        overview: null,
        finance: null,
        metals: null,
        energy: null,
        chart: {}
    }
};

// Utilities
function formatPrice(val, decimals = 2) {
    if (val === null || val === undefined || isNaN(val)) return 'N/A';
    return Number(val).toLocaleString('en-US', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals
    });
}

function formatChange(change, pct) {
    if (change === null || change === undefined || isNaN(change)) return '<span>N/A</span>';
    const isUp = change > 0;
    const isDown = change < 0;
    const cls = isUp ? 'val-up' : (isDown ? 'val-down' : '');
    const sign = isUp ? '+' : '';
    const pctStr = pct !== null && pct !== undefined ? ` (${sign}${Number(pct).toFixed(2)}%)` : '';
    return `<span class="${cls}">${sign}${Number(change).toFixed(2)}${pctStr}</span>`;
}

function formatBadge(pct) {
    if (pct === null || pct === undefined || isNaN(pct)) return '<span>N/A</span>';
    const isUp = pct > 0;
    const isDown = pct < 0;
    const cls = isUp ? 'badge-up' : (isDown ? 'badge-down' : '');
    const sign = isUp ? '+' : '';
    return `<span class="${cls}">${sign}${Number(pct).toFixed(2)}%</span>`;
}

// Tab Switching
function switchTab(tabId) {
    AppState.activeTab = tabId;
    document.querySelectorAll('.nav-tab').forEach(b => {
        b.classList.toggle('active', b.dataset.tab === tabId);
    });
    document.querySelectorAll('.tab-content').forEach(s => {
        s.classList.toggle('active', s.id === `tab-${tabId}`);
    });

    if (tabId === 'overview') {
        loadNews('all', 'overview-news-container');
    } else if (tabId === 'finance') {
        loadFinance();
    } else if (tabId === 'metals') {
        loadMetals();
    } else if (tabId === 'energy') {
        loadEnergy();
    }
}

// Skeleton Cards
function getSkeletonCardsHtml(count = 6) {
    return `
        <div class="skeleton-cards-wrap">
            ${Array(count).fill(0).map(() => '<div class="skeleton-card"></div>').join('')}
        </div>
    `;
}

// Escape HTML
function escapeHtml(str) {
    if (!str) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

// Relative Time
function formatTimeAgo(dateStr) {
    if (!dateStr) return 'Recent';
    try {
        const d = new Date(dateStr);
        if (isNaN(d.getTime())) return dateStr;
        const diffMs = Date.now() - d.getTime();
        const diffMins = Math.floor(diffMs / 60000);
        if (diffMins < 60) return `${Math.max(diffMins, 1)}m ago`;
        const diffHours = Math.floor(diffMins / 60);
        if (diffHours < 24) return `${diffHours}h ago`;
        const diffDays = Math.floor(diffHours / 24);
        return `${diffDays}d ago`;
    } catch (e) {
        return 'Recent';
    }
}

// Live News Loader
async function loadNews(category, containerId) {
    const container = document.getElementById(containerId);
    if (!container) return;

    try {
        const res = await fetch(`/api/metal-monitor/news?category=${category}`);
        const data = await res.json();
        const articles = data.articles || [];

        if (articles.length === 0) {
            container.innerHTML = '<div class="news-empty">No breaking wires at this moment.</div>';
            return;
        }

        container.innerHTML = articles.map(art => {
            const timeAgo = formatTimeAgo(art.published);
            return `
                <a href="${art.link}" target="_blank" rel="noopener noreferrer" class="news-item">
                    <div class="news-item-title">${escapeHtml(art.title)}</div>
                    <div class="news-item-meta">
                        <span class="news-item-publisher">${escapeHtml(art.publisher)}</span>
                        <span class="news-item-time">${timeAgo}</span>
                    </div>
                </a>
            `;
        }).join('');
    } catch (e) {
        console.error('Error fetching news:', e);
        if (container) {
            container.innerHTML = '<div class="news-empty">Live news wire temporarily unavailable.</div>';
        }
    }
}

// ---------------- 1. Overview Loader ----------------
async function loadOverview() {
    try {
        const res = await fetch('/api/metal-monitor/overview');
        const data = await res.json();
        AppState.cache.overview = data;

        // Render Ticker Strip
        const stripContainer = document.getElementById('macro-ticker-strip');
        if (data.strip && data.strip.length > 0) {
            stripContainer.innerHTML = data.strip.map(item => {
                const isUp = item.pct_change >= 0;
                const cls = isUp ? 'badge-up' : 'badge-down';
                const sign = isUp ? '+' : '';
                return `
                    <div class="strip-card" onclick="openChartModal('${item.symbol}', '${escapeHtml(item.display)}')">
                        <span class="strip-sym">${item.display}</span>
                        <span class="strip-price">${formatPrice(item.price)}</span>
                        <span class="strip-pct ${cls}">${sign}${item.pct_change.toFixed(2)}%</span>
                    </div>
                `;
            }).join('');
        }

        // Update Overview KPI Cards
        const gold = data.strip.find(x => x.symbol === 'GC=F');
        if (gold && gold.price) {
            document.getElementById('kpi-gold-price').textContent = `$${formatPrice(gold.price)}`;
            document.getElementById('kpi-gold-change').innerHTML = formatChange(gold.change, gold.pct_change);
        }

        const wti = data.strip.find(x => x.symbol === 'CL=F');
        if (wti && wti.price) {
            document.getElementById('kpi-wti-price').textContent = `$${formatPrice(wti.price)}`;
            document.getElementById('kpi-wti-change').innerHTML = formatChange(wti.change, wti.pct_change);
        }

        const y10 = data.strip.find(x => x.symbol === '^TNX');
        if (y10 && y10.price) {
            document.getElementById('kpi-10y-price').textContent = `${formatPrice(y10.price)}%`;
            document.getElementById('kpi-10y-change').innerHTML = formatChange(y10.change, y10.pct_change);
        }

        // Load 3-column overview tables and pre-fill tabs
        loadOverviewTables();

        // Load Overview news
        loadNews('all', 'overview-news-container');

    } catch (err) {
        console.error('Error loading overview:', err);
    }
}

async function loadOverviewTables() {
    try {
        const [finRes, metRes, engRes] = await Promise.all([
            fetch('/api/metal-monitor/finance'),
            fetch('/api/metal-monitor/metals-commodities'),
            fetch('/api/metal-monitor/energy')
        ]);
        const finData = await finRes.json();
        const metData = await metRes.json();
        const engData = await engRes.json();

        AppState.cache.finance = finData;
        AppState.cache.metals = metData;
        AppState.cache.energy = engData;

        // Render Finance Table (Top 7)
        renderMiniTable('table-overview-finance', finData.quotes.slice(0, 7));

        // Render Metals Table (Top 7)
        renderMiniTable('table-overview-metals', metData.quotes.slice(0, 7));

        // Render Energy Table (Top 7)
        renderMiniTable('table-overview-energy', engData.quotes.slice(0, 7));

        // IMMEDIATELY PRE-POPULATE ASSET CARDS FOR ALL TABS SO USERS NEVER SEE EMPTY SCREENS
        renderAssetCards('finance-cards-container', finData.quotes, 'finance');
        renderAssetCards('metals-cards-container', metData.quotes, 'metals');
        renderAssetCards('energy-cards-container', engData.quotes, 'energy');

        // Pre-fetch news for the tabs
        loadNews('finance', 'finance-news-container');
        loadNews('metals', 'metals-news-container');
        loadNews('energy', 'energy-news-container');

        // Update Gold/Silver Ratio in KPI & Banner
        if (metData.ratios && metData.ratios.gold_silver_ratio) {
            const r = metData.ratios.gold_silver_ratio;
            const kpiGs = document.getElementById('kpi-gs-ratio');
            if (kpiGs) kpiGs.textContent = `${r}x`;
            const statusStr = r > 80 ? 'Silver Undervalued (High Ratio)' : (r < 60 ? 'Gold Undervalued' : 'Normal Range (~65x-75x)');
            const kpiStatus = document.getElementById('kpi-gs-status');
            if (kpiStatus) kpiStatus.textContent = statusStr;
            const bannerGs = document.getElementById('banner-gs-ratio');
            if (bannerGs) bannerGs.textContent = `${r}x`;
        }

        if (metData.ratios && metData.ratios.copper_gold_ratio) {
            const bannerCg = document.getElementById('banner-cg-ratio');
            if (bannerCg) bannerCg.textContent = `${metData.ratios.copper_gold_ratio}`;
        }

        // Render Strategic Chokepoints
        if (engData.chokepoints) {
            renderChokepoints(engData.chokepoints, 'overview-chokepoint-grid', true);
            renderChokepoints(engData.chokepoints, 'energy-full-chokepoint-grid', false);
        }

        // Brent/WTI spread
        if (engData.spreads && engData.spreads.brent_wti_spread) {
            const badge = document.getElementById('brent-wti-spread-badge');
            if (badge) badge.textContent = `Brent/WTI Spread: +$${engData.spreads.brent_wti_spread.toFixed(2)}/bbl`;
        }

    } catch (e) {
        console.error('Error loading overview tables:', e);
    }
}

function renderMiniTable(tableId, items) {
    const tbody = document.querySelector(`#${tableId} tbody`);
    if (!tbody || !items) return;
    tbody.innerHTML = items.map(it => `
        <tr onclick="openChartModal('${it.symbol}', '${escapeHtml(it.name)}')">
            <td><span class="td-sym">${it.display}</span></td>
            <td><span class="td-name">${escapeHtml(it.name)}</span></td>
            <td class="num">${formatPrice(it.price)}</td>
            <td class="num">${formatChange(it.change, null)}</td>
            <td class="num">${formatBadge(it.pct_change)}</td>
        </tr>
    `).join('');
}

// ---------------- 2. Finance Tab ----------------
async function loadFinance() {
    loadNews('finance', 'finance-news-container');
    const container = document.getElementById('finance-cards-container');
    if (AppState.cache.finance && AppState.cache.finance.quotes) {
        renderAssetCards('finance-cards-container', AppState.cache.finance.quotes, 'finance');
        return;
    }
    if (container) {
        container.innerHTML = getSkeletonCardsHtml(8);
    }
    try {
        const res = await fetch('/api/metal-monitor/finance');
        const data = await res.json();
        AppState.cache.finance = data;
        renderAssetCards('finance-cards-container', data.quotes, 'finance');
    } catch (e) {
        console.error('Error loading finance:', e);
        if (container) container.innerHTML = `<div class="news-empty">Error loading finance quotes: ${e.message}</div>`;
    }
}

// ---------------- 3. Metals Tab ----------------
async function loadMetals() {
    loadNews('metals', 'metals-news-container');
    const container = document.getElementById('metals-cards-container');
    if (AppState.cache.metals && AppState.cache.metals.quotes) {
        renderAssetCards('metals-cards-container', AppState.cache.metals.quotes, 'metals');
        return;
    }
    if (container) {
        container.innerHTML = getSkeletonCardsHtml(8);
    }
    try {
        const res = await fetch('/api/metal-monitor/metals-commodities');
        const data = await res.json();
        AppState.cache.metals = data;
        renderAssetCards('metals-cards-container', data.quotes, 'metals');
    } catch (e) {
        console.error('Error loading metals:', e);
        if (container) container.innerHTML = `<div class="news-empty">Error loading metals quotes: ${e.message}</div>`;
    }
}

// ---------------- 4. Energy Tab ----------------
async function loadEnergy() {
    loadNews('energy', 'energy-news-container');
    const container = document.getElementById('energy-cards-container');
    if (AppState.cache.energy && AppState.cache.energy.quotes) {
        renderAssetCards('energy-cards-container', AppState.cache.energy.quotes, 'energy');
        return;
    }
    if (container) {
        container.innerHTML = getSkeletonCardsHtml(8);
    }
    try {
        const res = await fetch('/api/metal-monitor/energy');
        const data = await res.json();
        AppState.cache.energy = data;
        renderAssetCards('energy-cards-container', data.quotes, 'energy');
    } catch (e) {
        console.error('Error loading energy:', e);
        if (container) container.innerHTML = `<div class="news-empty">Error loading energy quotes: ${e.message}</div>`;
    }
}

function renderAssetCards(containerId, items, tabKey = null) {
    const container = document.getElementById(containerId);
    if (!container) return;
    if (!items || items.length === 0) {
        container.innerHTML = '<div class="news-empty">No market assets available for this section.</div>';
        return;
    }

    container.innerHTML = items.map(it => {
        const isUp = it.pct_change >= 0;
        const sign = isUp ? '+' : '';
        const pctCls = isUp ? 'badge-up' : 'badge-down';
        const priceStr = (it.price !== null && it.price !== undefined) ? formatPrice(it.price) : 'N/A';
        const changeStr = (it.change !== null && it.change !== undefined) ? `${sign}${Number(it.change).toFixed(2)}` : '--';

        // 52W range calculation
        let rangeBarHtml = '';
        if (it.high52 && it.low52 && it.price && it.high52 > it.low52) {
            const pctFill = Math.min(Math.max(((it.price - it.low52) / (it.high52 - it.low52)) * 100, 0), 100);
            rangeBarHtml = `
                <div class="ac-range-bar-wrap">
                    <div class="ac-range-labels">
                        <span>52W L: ${formatPrice(it.low52)}</span>
                        <span>52W H: ${formatPrice(it.high52)}</span>
                    </div>
                    <div class="ac-range-track">
                        <div class="ac-range-fill" style="width: ${pctFill.toFixed(1)}%;"></div>
                    </div>
                </div>
            `;
        }

        const dayRangeHtml = (it.day_low && it.day_high)
            ? `<div class="ac-sub-stat">Day: ${formatPrice(it.day_low)} - ${formatPrice(it.day_high)}</div>`
            : (it.prev_close ? `<div class="ac-sub-stat">Prev Close: ${formatPrice(it.prev_close)}</div>` : '');

        return `
            <div class="asset-card" data-category="${escapeHtml(it.category || '')}" onclick="openChartModal('${it.symbol}', '${escapeHtml(it.name)}')">
                <div class="ac-header">
                    <div>
                        <div class="ac-sym">${it.display}</div>
                        <div class="ac-name" title="${escapeHtml(it.name)}">${escapeHtml(it.name)}</div>
                    </div>
                    <span class="ac-cat">${escapeHtml(it.category || '')}</span>
                </div>
                <div class="ac-price-row">
                    <div>
                        <span class="ac-price">${priceStr}</span>
                        <span class="ac-unit">${it.unit || ''}</span>
                    </div>
                    <span class="${pctCls}">${sign}${Number(it.pct_change || 0).toFixed(2)}%</span>
                </div>
                ${dayRangeHtml}
                ${rangeBarHtml}
                <div class="ac-footer-action">
                    <span>Interactive Chart</span>
                    <i data-lucide="line-chart" class="w-3.5 h-3.5 text-purple-400"></i>
                </div>
            </div>
        `;
    }).join('');

    // Re-apply active filter if one was selected
    if (tabKey && AppState.activeFilters && AppState.activeFilters[tabKey]) {
        applyFilterToCards(containerId, AppState.activeFilters[tabKey]);
    }

    if (window.lucide) {
        window.lucide.createIcons();
    }
}

// Chokepoints Renderer
function renderChokepoints(cps, containerId, isOverview = false) {
    const container = document.getElementById(containerId);
    if (!container || !cps) return;

    const list = isOverview ? cps.slice(0, 3) : cps;
    container.innerHTML = list.map(cp => {
        const statusClass = cp.status === 'HIGH ALERT' ? 'status-red' : (cp.status === 'NORMAL' ? 'status-green' : 'status-yellow');
        return `
            <div class="chokepoint-card">
                <div class="cp-head">
                    <span class="cp-name">${escapeHtml(cp.name)}</span>
                    <span class="cp-status ${statusClass}">${escapeHtml(cp.status)}</span>
                </div>
                <div class="cp-flow-row">
                    <span class="cp-flow">${escapeHtml(cp.flow)}</span>
                    <span class="cp-pct">${escapeHtml(cp.pct_global)} of Global Petroleum</span>
                </div>
                <div class="cp-exporters"><strong>Key Flows:</strong> ${escapeHtml(cp.key_exporters)}</div>
                <div class="cp-desc">${escapeHtml(cp.description)}</div>
            </div>
        `;
    }).join('');
}

// Filter Buttons
function setupFilters(containerId, cardsContainerId, tabKey) {
    const buttons = document.querySelectorAll(`#${containerId} .filter-btn`);
    buttons.forEach(btn => {
        btn.addEventListener('click', () => {
            buttons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const sub = btn.dataset.sub;
            if (!AppState.activeFilters) AppState.activeFilters = {};
            AppState.activeFilters[tabKey] = sub;
            applyFilterToCards(cardsContainerId, sub);
        });
    });
}

function applyFilterToCards(cardsContainerId, sub) {
    const subLower = (sub || 'all').toLowerCase();
    const cards = document.querySelectorAll(`#${cardsContainerId} .asset-card`);
    cards.forEach(c => {
        const cat = (c.dataset.category || '').toLowerCase();
        if (subLower === 'all' || cat.includes(subLower) || (subLower === 'forex' && (cat.includes('forex') || cat.includes('fx'))) || (subLower === 'rates' && cat.includes('rates'))) {
            c.style.display = 'block';
        } else {
            c.style.display = 'none';
        }
    });
}


// ---------------- 5. Interactive Canvas Chart ----------------
let currentChartData = null;

async function openChartModal(symbol, name) {
    AppState.activeModalSymbol = symbol;
    AppState.activeModalName = name;
    document.getElementById('chart-modal').style.display = 'flex';
    document.getElementById('modal-symbol-badge').textContent = symbol;
    document.getElementById('modal-name-title').textContent = name || symbol;
    document.getElementById('modal-price-display').textContent = 'Loading...';
    document.getElementById('modal-change-display').textContent = '';

    await fetchAndRenderChart(symbol, AppState.activeTimeframe);
}

function closeChartModal() {
    document.getElementById('chart-modal').style.display = 'none';
    currentChartData = null;
}

async function fetchAndRenderChart(symbol, timeframe) {
    try {
        const res = await fetch(`/api/metal-monitor/history/${encodeURIComponent(symbol)}?range=${timeframe}`);
        const data = await res.json();
        currentChartData = data;

        if (data.candles && data.candles.length > 0) {
            const last = data.candles[data.candles.length - 1];
            const first = data.candles[0];
            const chg = last.close - first.close;
            const pct = (chg / first.close) * 100;

            document.getElementById('modal-price-display').textContent = `$${formatPrice(last.close)}`;
            document.getElementById('modal-change-display').innerHTML = formatChange(chg, pct);
            document.getElementById('chart-candles-count').textContent = `Candles: ${data.count}`;

            // Calculate High / Low
            const highs = data.candles.map(c => c.high);
            const lows = data.candles.map(c => c.low);
            document.getElementById('chart-high52').textContent = `Period High: $${formatPrice(Math.max(...highs))}`;
            document.getElementById('chart-low52').textContent = `Period Low: $${formatPrice(Math.min(...lows))}`;

            drawCanvasChart(data);
        } else {
            document.getElementById('modal-price-display').textContent = 'No historical data';
        }
    } catch (e) {
        console.error('Error fetching chart:', e);
    }
}

function drawCanvasChart(data) {
    const canvas = document.getElementById('interactive-canvas');
    if (!canvas || !data || !data.candles || data.candles.length === 0) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.width;
    const height = canvas.height;

    ctx.clearRect(0, 0, width, height);

    const candles = data.candles;
    const padding = { top: 30, right: 60, bottom: 40, left: 20 };
    const chartW = width - padding.left - padding.right;
    const chartH = height - padding.top - padding.bottom;

    const highs = candles.map(c => c.high);
    const lows = candles.map(c => c.low);
    const minVal = Math.min(...lows) * 0.99;
    const maxVal = Math.max(...highs) * 1.01;
    const valRange = maxVal - minVal || 1;

    // Draw Grid Lines
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 5; i++) {
        const y = padding.top + (chartH / 5) * i;
        ctx.beginPath();
        ctx.moveTo(padding.left, y);
        ctx.lineTo(width - padding.right, y);
        ctx.stroke();

        // Price label on right axis
        const pVal = maxVal - (valRange / 5) * i;
        ctx.fillStyle = '#64748b';
        ctx.font = '10px JetBrains Mono';
        ctx.textAlign = 'left';
        ctx.fillText(`$${formatPrice(pVal)}`, width - padding.right + 8, y + 3);
    }

    // Draw Area Gradient & Line
    const points = candles.map((c, i) => {
        const x = padding.left + (i / (candles.length - 1)) * chartW;
        const y = padding.top + chartH - ((c.close - minVal) / valRange) * chartH;
        return { x, y, candle: c };
    });

    const isUp = candles[candles.length - 1].close >= candles[0].close;
    const strokeColor = isUp ? '#10b981' : '#8b5cf6';

    // Area Fill
    const grad = ctx.createLinearGradient(0, padding.top, 0, padding.top + chartH);
    grad.addColorStop(0, isUp ? 'rgba(16, 185, 129, 0.25)' : 'rgba(139, 92, 246, 0.25)');
    grad.addColorStop(1, 'rgba(0, 0, 0, 0.0)');

    ctx.beginPath();
    ctx.moveTo(points[0].x, padding.top + chartH);
    points.forEach(p => ctx.lineTo(p.x, p.y));
    ctx.lineTo(points[points.length - 1].x, padding.top + chartH);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    // Price Stroke Line
    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    points.forEach(p => ctx.lineTo(p.x, p.y));
    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = 2.5;
    ctx.stroke();

    // MA(20) Line (if available)
    if (data.ma20) {
        ctx.beginPath();
        let maStarted = false;
        data.ma20.forEach((ma, i) => {
            if (ma !== null && i < points.length) {
                const x = points[i].x;
                const y = padding.top + chartH - ((ma - minVal) / valRange) * chartH;
                if (!maStarted) {
                    ctx.moveTo(x, y);
                    maStarted = true;
                } else {
                    ctx.lineTo(x, y);
                }
            }
        });
        ctx.strokeStyle = '#f59e0b';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 4]);
        ctx.stroke();
        ctx.setLineDash([]);
    }

    // Legend
    ctx.font = '11px JetBrains Mono';
    ctx.fillStyle = strokeColor;
    ctx.fillText('● Close Price', padding.left + 10, padding.top - 10);
    ctx.fillStyle = '#f59e0b';
    ctx.fillText('--- MA(20)', padding.left + 120, padding.top - 10);
}

// ---------------- 6. Global Search ----------------
function setupSearch() {
    const input = document.getElementById('global-search-input');
    const dropdown = document.getElementById('search-suggestions');
    if (!input || !dropdown) return;

    let debounceTimer;
    input.addEventListener('input', (e) => {
        clearTimeout(debounceTimer);
        const q = e.target.value.trim();
        if (q.length < 1) {
            dropdown.style.display = 'none';
            return;
        }

        debounceTimer = setTimeout(async () => {
            try {
                const res = await fetch(`/api/metal-monitor/search?q=${encodeURIComponent(q)}`);
                const matches = await res.json();
                if (matches.length > 0) {
                    dropdown.innerHTML = matches.map(m => `
                        <div class="search-item" onclick="selectSearchResult('${m.symbol}', '${m.name}')">
                            <div>
                                <span class="search-sym">${m.display}</span>
                                <span class="search-name ml-2">${m.name}</span>
                            </div>
                            <span class="search-cat">${m.category}</span>
                        </div>
                    `).join('');
                    dropdown.style.display = 'block';
                } else {
                    dropdown.style.display = 'none';
                }
            } catch (err) {
                console.error('Search error:', err);
            }
        }, 200);
    });

    document.addEventListener('click', (e) => {
        if (!e.target.closest('.search-box-wrapper')) {
            dropdown.style.display = 'none';
        }
    });
}

function selectSearchResult(symbol, name) {
    document.getElementById('search-suggestions').style.display = 'none';
    document.getElementById('global-search-input').value = '';
    openChartModal(symbol, name);
}

// ---------------- Initialization ----------------
document.addEventListener('DOMContentLoaded', () => {
    // 1. Live UTC Clock
    setInterval(() => {
        const el = document.getElementById('live-clock');
        if (el) {
            const now = new Date();
            el.textContent = now.toTimeString().substring(0, 8) + ' UTC';
        }
    }, 1000);

    // 2. Tab Navigation
    document.querySelectorAll('.nav-tab').forEach(b => {
        b.addEventListener('click', () => switchTab(b.dataset.tab));
    });

    // 3. Timeframe Buttons in Chart Modal
    document.querySelectorAll('.tf-btn').forEach(b => {
        b.addEventListener('click', () => {
            document.querySelectorAll('.tf-btn').forEach(x => x.classList.remove('active'));
            b.classList.add('active');
            AppState.activeTimeframe = b.dataset.range;
            if (AppState.activeModalSymbol) {
                fetchAndRenderChart(AppState.activeModalSymbol, AppState.activeTimeframe);
            }
        });
    });

    // 4. Setup Filters
    setupFilters('finance-filters', 'finance-cards-container', 'finance');
    setupFilters('metals-filters', 'metals-cards-container', 'metals');
    setupFilters('energy-filters', 'energy-cards-container', 'energy');

    // 5. Search
    setupSearch();

    // 6. Refresh Button
    document.getElementById('refresh-btn').addEventListener('click', () => {
        _CACHE = {};
        loadOverview();
    });

    // Initial load
    loadOverview();
});
