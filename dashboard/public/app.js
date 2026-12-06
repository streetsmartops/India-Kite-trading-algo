const $ = s => document.querySelector(s);
const inr = (x, d = 0) => x == null || isNaN(x) ? '—' : '₹' + Number(x).toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: d });
const pct = x => x == null || isNaN(x) ? '—' : (x >= 0 ? '+' : '') + Number(x).toFixed(2) + '%';
const cls = x => x > 0 ? 'up' : x < 0 ? 'down' : '';
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const get = u => fetch(u).then(r => r.json());
let S = null;

function toast(msg, ms = 4000) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('on'), ms); }

// ---------- tabs
document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x.id === b.dataset.tab));
  try { localStorage.setItem('tab', b.dataset.tab); } catch {}
  load(b.dataset.tab);
});

// ---------- line chart with crosshair tooltip (single series → no legend; the card title names it)
function lineChart(el, pts, { baseline } = {}) {
  if (!pts.length) { el.innerHTML = '<div class="empty">No data yet — run a scan or the test run.</div>'; return; }
  const W = el.clientWidth || 800, H = el.clientHeight || 260, m = { l: 64, r: 16, t: 12, b: 26 };
  const ys = pts.map(p => p.y).concat(baseline != null ? [baseline] : []);
  let lo = Math.min(...ys), hi = Math.max(...ys); const pad = (hi - lo) * 0.08 || hi * 0.02 || 1; lo -= pad; hi += pad;
  const X = i => m.l + (pts.length === 1 ? (W - m.l - m.r) / 2 : i / (pts.length - 1) * (W - m.l - m.r));
  const Y = v => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
  const ticks = 4, grid = [];
  for (let i = 0; i <= ticks; i++) { const v = lo + (hi - lo) * i / ticks; grid.push(`<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${inr(v)}</text>`); }
  const xl = [0, Math.floor(pts.length / 2), pts.length - 1].filter((v, i, a) => a.indexOf(v) === i)
    .map(i => `<text x="${X(i)}" y="${H - 6}" text-anchor="${i === 0 ? 'start' : i === pts.length - 1 ? 'end' : 'middle'}">${esc(pts[i].x.slice(0, 10))}</text>`).join('');
  const d = pts.map((p, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(p.y).toFixed(1)}`).join('');
  const base = baseline != null ? `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(baseline)}" y2="${Y(baseline)}" stroke="var(--text-secondary)" stroke-dasharray="3 4" stroke-width="1"/>
    <text x="${W - m.r}" y="${Y(baseline) - 5}" text-anchor="end">start ${inr(baseline)}</text>` : '';
  const last = pts[pts.length - 1];
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Equity over time"><g class="grid">${grid.join('')}</g>${base}
    <path d="${d}" fill="none" stroke="var(--series-1)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${X(pts.length - 1)}" cy="${Y(last.y)}" r="4" fill="var(--series-1)" stroke="var(--surface-1)" stroke-width="2"/>
    <text x="${X(pts.length - 1) - 8}" y="${Y(last.y) - 10}" text-anchor="end" style="fill:var(--text-primary);font-weight:600">${inr(last.y)}</text>
    ${xl}<line id="xh" y1="${m.t}" y2="${H - m.b}" stroke="var(--text-secondary)" stroke-width="1" visibility="hidden"/>
    <circle id="xd" r="5" fill="var(--series-1)" stroke="var(--surface-1)" stroke-width="2" visibility="hidden"/>
    <rect x="${m.l}" y="0" width="${W - m.l - m.r}" height="${H}" fill="transparent"/></svg>`;
  const svg = el.querySelector('svg'), tip = $('#tip'), xh = svg.querySelector('#xh'), xd = svg.querySelector('#xd');
  svg.onmousemove = e => {
    const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) * W / r.width;
    const i = Math.max(0, Math.min(pts.length - 1, Math.round((x - m.l) / (W - m.l - m.r) * (pts.length - 1))));
    xh.setAttribute('x1', X(i)); xh.setAttribute('x2', X(i)); xh.setAttribute('visibility', 'visible');
    xd.setAttribute('cx', X(i)); xd.setAttribute('cy', Y(pts[i].y)); xd.setAttribute('visibility', 'visible');
    const chg = baseline ? ` <span class="${cls(pts[i].y - baseline)}">${pct((pts[i].y / baseline - 1) * 100)}</span>` : '';
    tip.innerHTML = `<b>${inr(pts[i].y)}</b>${chg}<br><span class="muted">${esc(pts[i].x.replace('T', ' '))}</span>`;
    tip.style.display = 'block'; tip.style.left = (e.clientX + 14) + 'px'; tip.style.top = (e.clientY - 10) + 'px';
  };
  svg.onmouseleave = () => { tip.style.display = 'none'; xh.setAttribute('visibility', 'hidden'); xd.setAttribute('visibility', 'hidden'); };
}

function tile(k, v, s = '', c = '') { return `<div class="tile"><div class="k">${k}</div><div class="v ${c}">${v}</div><div class="s">${s}</div></div>`; }

function posTable(pos, full) {
  if (!pos.length) return '<div class="empty">No open positions. The algo buys when a verified 6/30 SMA crossover appears.</div>';
  return `<table><tr><th>Symbol</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Last</th><th class="n">P&amp;L</th>${full ? '<th class="n">52w high (exit)</th><th>Progress to exit</th><th>Since</th>' : '<th>To exit</th>'}</tr>` +
    pos.map(p => {
      const last = p.last_price || p.avg_price, pnl = (last - p.avg_price) * p.qty;
      const tgt = p.high_52w || p.high_52w_at_entry, prog = tgt ? Math.max(0, Math.min(100, (last - p.avg_price) / (tgt - p.avg_price) * 100)) : 0;
      const gap = tgt ? (tgt / last - 1) * 100 : null;
      return `<tr><td><b>${esc(p.symbol)}</b></td><td class="n">${p.qty}</td><td class="n">${p.avg_price.toFixed(2)}</td><td class="n">${last.toFixed(2)}</td>
      <td class="n ${cls(pnl)}">${inr(pnl)} <span class="muted">${pct((last / p.avg_price - 1) * 100)}</span></td>` +
      (full ? `<td class="n">${tgt ? tgt.toFixed(2) : '—'}</td><td><div class="bar" title="${prog.toFixed(0)}%"><i style="width:${prog}%"></i></div><span class="muted">${gap != null ? gap.toFixed(1) + '% to go' : ''}</span></td><td>${esc(p.entry_date)}</td>`
            : `<td class="muted">${gap != null ? gap.toFixed(1) + '%' : '—'}</td>`) + '</tr>';
    }).join('') + '</table>';
}

async function loadState() {
  S = await get('/api/state');
  const k = S.kpi, m = S.meta, mk = S.market;
  if (S.version) $('#ver').textContent = 'v' + S.version;
  const mode = (m.mode || S.config.mode || 'paper').toUpperCase();
  $('#badges').innerHTML = [
    `<span class="badge"><span class="dot ${mode === 'LIVE' ? 'r' : 'y'}"></span>${mode === 'LIVE' ? 'LIVE — real orders' : mode === 'LIVE-MONITOR' ? 'LIVE (monitor only)' : 'PAPER trading'}</span>`,
    `<span class="badge"><span class="dot ${mk.open ? 'g' : ''}"></span>Market ${mk.open ? 'open' : mk.tradingDay ? 'closed' : 'holiday/weekend'} · ${esc(mk.ist)} IST</span>`,
    `<span class="badge"><span class="dot ${S.kite.loggedIn ? 'g' : ''}"></span>Kite ${S.kite.loggedIn ? 'connected ' + esc(S.kite.user || '') : S.kite.apiKeyConfigured ? 'not logged in today' : 'API key not set'}</span>`,
    S.paused ? '<span class="badge"><span class="dot r"></span>PAUSED</span>' : '',
    `<span class="badge">Data: ${esc(m.data_source || '—')} · ${esc(m.universe_size || '—')} stocks</span>`,
  ].join('');
  $('#btnPause').textContent = S.paused ? 'Resume' : 'Pause';
  $('#btnLogin').style.display = S.kite.loggedIn ? 'none' : '';
  $('#tiles').innerHTML = [
    tile('Equity', inr(k.equity), `started with ${inr(k.start)}`),
    tile('Total return', pct(k.returnPct), inr(k.equity - k.start), cls(k.returnPct)),
    tile('Cash available', inr(k.cash), `${inr(k.invested)} invested`),
    tile('Unrealized P&L', inr(k.unrealized), `${k.openPositions} / ${S.config.max_positions} slots used`, cls(k.unrealized)),
    tile('Realized P&L', inr(k.realized), `${k.closedTrades} closed trades`, cls(k.realized)),
    tile('Win rate', k.winRate == null ? '—' : k.winRate.toFixed(0) + '%', 'closed trades'),
  ].join('');
  $('#posMini').innerHTML = posTable(S.positions, false);
  $('#posFull').innerHTML = posTable(S.positions, true);
  $('#eqNote').textContent = m.last_cycle ? 'last scan ' + m.last_cycle.replace('T', ' ').slice(0, 16) : 'no scans yet';
}

async function loadOverview() {
  const [eq, ev] = await Promise.all([get('/api/equity'), get('/api/events')]);
  lineChart($('#eqChart'), eq.map(e => ({ x: e.ts, y: e.equity })), { baseline: S?.kpi.start });
  $('#events').innerHTML = ev.map(e => `<div class="${e.level}">${esc(e.ts.slice(5, 16).replace('T', ' '))}  ${esc(e.msg)}</div>`).join('') || '<div class="empty">No events yet</div>';
}

async function loadSignals() {
  const sg = await get('/api/signals');
  if (!sg.length) { $('#sigTable').innerHTML = '<div class="empty">No crossover signals yet.</div>'; return; }
  $('#sigTable').innerHTML = `<table><tr><th>Seen</th><th>Symbol</th><th>Cross date</th><th class="n">Close</th><th class="n">SMA6</th><th class="n">SMA30</th><th class="n">52w high</th><th>Checks</th><th>Result</th></tr>` +
    sg.map((s, i) => {
      const ch = JSON.parse(s.checks || '[]'), passed = ch.filter(c => c.pass).length;
      const pc = s.action === 'BUY' ? 'b' : s.verified ? 'g' : 'r';
      return `<tr class="click" data-i="${i}"><td>${esc(s.ts.slice(5, 16).replace('T', ' '))}</td><td><b>${esc(s.symbol)}</b></td><td>${esc(s.signal_date)}</td>
      <td class="n">${(s.close || 0).toFixed(2)}</td><td class="n">${(s.sma_fast || 0).toFixed(2)}</td><td class="n">${(s.sma_slow || 0).toFixed(2)}</td><td class="n">${(s.high_52w || 0).toFixed(2)}</td>
      <td>${passed}/${ch.length}</td><td><span class="pill ${pc}">${esc(s.action)}</span></td></tr>
      <tr class="det" id="det${i}" style="display:none"><td colspan="9"><ul class="checks">${ch.map(c => `<li>${c.pass ? '✅' : '❌'} <b>${esc(c.name)}</b> — ${esc(c.detail)}</li>`).join('')}</ul></td></tr>`;
    }).join('') + '</table>';
  document.querySelectorAll('#sigTable tr.click').forEach(r => r.onclick = () => { const d = $('#det' + r.dataset.i); d.style.display = d.style.display === 'none' ? '' : 'none'; });
}

async function loadOrders() {
  const o = await get('/api/orders');
  $('#ordTable').innerHTML = !o.length ? '<div class="empty">No orders yet.</div>' :
    `<table><tr><th>Time</th><th>Mode</th><th>Side</th><th>Symbol</th><th class="n">Qty</th><th class="n">Fill</th><th class="n">Charges</th><th class="n">P&amp;L</th><th>Status</th><th>Reason</th></tr>` +
    o.map(x => `<tr><td>${esc(x.ts.slice(0, 16).replace('T', ' '))}</td><td>${esc(x.mode)}</td><td><span class="pill ${x.side === 'BUY' ? 'b' : 'g'}">${x.side}</span></td><td><b>${esc(x.symbol)}</b></td>
      <td class="n">${x.qty}</td><td class="n">${x.fill_price ? x.fill_price.toFixed(2) : '—'}</td><td class="n">${inr(x.charges, 2)}</td><td class="n ${cls(x.pnl)}">${x.pnl == null ? '' : inr(x.pnl)}</td>
      <td>${esc(x.status)}</td><td class="muted">${esc(x.reason)}</td></tr>`).join('') + '</table>';
}

async function loadReports() {
  const r = await get('/api/reports');
  $('#repList').innerHTML = !r.length ? '<div class="empty">No reports yet. One is generated automatically after the last session of each week.</div>' :
    `<table><tr><th>Week</th><th>Dates</th><th>Mode</th><th class="n">Equity</th><th class="n">Week return</th></tr>` +
    r.map(x => `<tr class="click" data-f="${esc(x.file)}"><td><b>${esc(x.week)}</b></td><td>${esc(x.from)} → ${esc(x.to)}</td><td>${esc(x.mode)}</td><td class="n">${inr(x.equity)}</td><td class="n ${cls(x.ret)}">${pct(x.ret)}</td></tr>`).join('') + '</table>';
  const show = f => { const fr = $('#repFrame'); fr.src = '/reports/' + f; fr.style.display = 'block'; };
  document.querySelectorAll('#repList tr.click').forEach(t => t.onclick = () => show(t.dataset.f));
  if (r.length) show(r[0].file);
}

async function loadBacktest() {
  const b = await get('/api/backtest');
  if (!b) { $('#btTiles').innerHTML = ''; $('#btChart').innerHTML = '<div class="empty">No test run yet. Run: .venv/bin/python -m engine.cli backtest</div>'; return; }
  $('#btTiles').innerHTML = [
    tile('Final equity', inr(b.final_equity), `from ${inr(b.starting_capital)}`),
    tile('Return', pct(b.return_pct), `${b.start} → ${b.end}`, cls(b.return_pct)),
    tile('Max drawdown', pct(b.max_drawdown_pct), 'peak to trough', 'down'),
    tile('Closed trades', b.closed_trades, `win rate ${b.win_rate_pct ?? '—'}%`),
    tile('Avg hold', (b.avg_hold_days ?? '—') + ' days', 'entry → 52w high'),
    tile('Still open', b.open_positions.length, 'never reached 52w high yet'),
  ].join('');
  $('#btNote').textContent = `${b.symbols_tested} stocks · charges included`;
  lineChart($('#btChart'), b.curve.map(c => ({ x: c.date, y: c.equity })), { baseline: b.starting_capital });
  $('#btTrades').innerHTML = `<table><tr><th>Symbol</th><th>Entry</th><th>Exit</th><th class="n">Days</th><th class="n">P&amp;L</th></tr>` +
    b.trades.slice().reverse().map(t => `<tr><td><b>${esc(t.symbol)}</b></td><td>${t.entry}</td><td>${t.exit}</td><td class="n">${t.days}</td><td class="n ${cls(t.pnl)}">${inr(t.pnl)}</td></tr>`).join('') + '</table>';
  $('#btOpen').innerHTML = `<table><tr><th>Symbol</th><th>Entry</th><th class="n">Entry px</th><th class="n">Last</th><th class="n">52w target</th><th class="n">Unrealized</th></tr>` +
    b.open_positions.map(p => `<tr><td><b>${esc(p.symbol)}</b></td><td>${p.entry}</td><td class="n">${p.entry_px}</td><td class="n">${p.last}</td><td class="n">${p.target_52w}</td><td class="n ${cls(p.unrealized)}">${inr(p.unrealized)}</td></tr>`).join('') + '</table>';
}

function loadSetup() {
  const c = S?.config || {};
  $('#setupBody').innerHTML = `
  <h3>How the algo trades</h3>
  <ul><li><b>Universe:</b> ${esc(S?.meta.universe_size || '')} stocks — NSE lists: Nifty 100, Nifty Midcap 150, Nifty Smallcap 250, minus protected holdings.</li>
  <li><b>Buy:</b> SMA ${c.strategy?.fast_sma} crosses above SMA ${c.strategy?.slow_sma} on a <i>completed</i> daily candle, and passes every verification check (fresh data, recomputed SMAs agree, spread ≥ ${c.verification?.min_sma_spread_pct}%, close and live price above SMA30, liquidity ≥ ₹${c.verification?.min_avg_turnover_cr} Cr/day, price ≤ ${c.verification?.max_pct_of_52w_high}% of 52w high).</li>
  <li><b>Sell:</b> live price reaches the stock's 52-week high.</li>
  <li><b>Protected CORE holdings (never bought, never sold):</b> ${esc((c.protected_symbols || []).join(', ') || 'none')}</li>
  <li><b>Sizing:</b> up to ${c.max_positions} positions, ${c.per_position_pct}% of equity each (max ₹${c.execution?.max_order_value}), CNC delivery, limit orders ±${c.execution?.limit_buffer_pct}% around last price.</li>
  <li><b>Schedule:</b> weekdays 09:15–15:30 IST, scans every ${c.execution?.scan_interval_minutes} min; entries ${esc((c.execution?.entry_window_ist || []).join('–'))}. Holidays from <code>data/holidays.json</code>.</li></ul>
  <h3>Going live (you do these steps)</h3>
  <ol><li>Create a Kite Connect app at <b>developers.kite.trade</b>. Set its redirect URL to <code>http://127.0.0.1:5006/api/kite/callback</code>.</li>
  <li>Copy <code>.env.example</code> to <code>.env</code>, fill <code>KITE_API_KEY</code> and <code>KITE_API_SECRET</code>.</li>
  <li>Register your static IP with Zerodha if their API order rules require it for your account.</li>
  <li>Set <code>"mode": "live"</code> in <code>settings.json</code> and <code>KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK</code> in <code>.env</code>. Both are required.</li>
  <li>Each trading morning click <b>Log in to Kite</b> (Kite sessions expire daily ~6 AM).</li></ol>
  <p>All settings live in <code>settings.json</code> in the project folder (your private copy of <code>settings.template.json</code>). Check edits with <code>.venv/bin/python -m engine.cli settings</code>.</p>
  <p class="warn">Paper mode is the default. Pause stops all new orders instantly (positions are kept). The algo only ever sells shares it bought itself. Guides: <code>docs/kite-setup/</code> and <code>docs/runbook/</code> in the project folder.</p>`;
}

async function load(tab) {
  await loadState();
  if (tab === 'overview') await loadOverview();
  if (tab === 'trading') await loadTrading();
  if (tab === 'signals') await loadSignals();
  if (tab === 'orders') await loadOrders();
  if (tab === 'reports') await loadReports();
  if (tab === 'backtest') await loadBacktest();
  if (tab === 'setup') loadSetup();
}
const cur = () => document.querySelector('#tabs button.on').dataset.tab;

async function act(btn, url, label) {
  btn.disabled = true; const t = btn.textContent; btn.textContent = label;
  try { const r = await fetch(url, { method: 'POST' }).then(r => r.json()); toast((r.ok ? '✓ ' : '⚠ ') + (r.out || '').trim().split('\n').slice(-3).join('\n')); }
  finally { btn.disabled = false; btn.textContent = t; load(cur()); }
}
$('#btnScan').onclick = e => act(e.target, '/api/scan', 'Scanning…');
$('#btnPause').onclick = e => act(e.target, S?.paused ? '/api/resume' : '/api/pause', '…');
async function kiteCheck(btn) {
  btn.disabled = true; const t = btn.textContent; btn.textContent = 'Testing…';
  document.querySelector('#tabs button[data-tab="setup"]').click();
  try {
    const r = await get('/api/kite/check');
    const ic = { PASS: '✅', WARN: '⚠️', FAIL: '❌', SKIP: '⏭️' };
    $('#chkTime').textContent = (r.ok ? 'Kite is up and connected · ' : 'Not fully connected · ') + (r.checked_at || '').replace('T', ' ');
    $('#chkBody').innerHTML = '<table><tr><th></th><th>Check</th><th>Result</th><th>What to do</th></tr>' + (r.results || []).map(x =>
      `<tr><td>${ic[x.status]}</td><td><b>${esc(x.check)}</b></td><td>${esc(x.detail)}</td><td class="muted">${x.status === 'PASS' ? '' : esc(x.fix)}</td></tr>`).join('') + '</table>';
    toast(r.ok ? '✓ Kite is up and connected' : '⚠ Kite not fully connected — see Setup tab');
  } finally { btn.disabled = false; btn.textContent = t; }
}
$('#btnCheck').onclick = e => kiteCheck(e.target);
$('#btnReport').onclick = e => act(e.target, '/api/report', 'Generating…');

const kp = new URLSearchParams(location.search).get('kite');
if (kp) { toast(kp === 'ok' ? '✓ Logged in to Kite for today' : '⚠ Kite login failed'); history.replaceState(null, '', '/'); }
let start = 'overview'; try { start = localStorage.getItem('tab') || 'overview'; } catch {}
(document.querySelector(`#tabs button[data-tab="${start}"]`) || document.querySelector('#tabs button')).click();
setInterval(() => load(cur()), 30000);
window.addEventListener('resize', () => { if (cur() === 'overview' || cur() === 'backtest') load(cur()); if (cur() === 'trading' && TV.sym) openSymbol(TV.sym); });

// ================= Trading view =================
let TV = { sym: null, list: null };
const pillFor = a => a === 'BUY' ? '<span class="pill b">BOUGHT</span>' : a === 'VERIFIED' ? '<span class="pill g">VERIFIED</span>' : a === 'REJECTED' ? '<span class="pill r">REJECTED</span>' : a ? `<span class="pill">${esc(a)}</span>` : '';

async function loadTrading() {
  TV.list = await get('/api/tv/list');
  renderTvList();
  const first = TV.sym || TV.list.positions[0] || TV.list.traded[0] || TV.list.signals[0]?.symbol;
  if (first && !TV.shown) { TV.shown = true; openSymbol(first); }
}

function renderTvList() {
  const f = ($('#tvSearch').value || '').toUpperCase(), L = TV.list; if (!L) return;
  const sigMap = Object.fromEntries(L.signals.map(s => [s.symbol, s]));
  const item = (s, right) => s.includes(f) ? `<div class="tv-item ${s === TV.sym ? 'on' : ''}" data-s="${esc(s)}"><b>${esc(s)}</b>${right || ''}</div>` : '';
  const grp = (t, rows) => rows.trim() ? `<div class="tv-group">${t}</div>${rows}` : '';
  const ver = L.signals.filter(s => s.verified && s.action !== 'BUY' && !L.positions.includes(s.symbol));
  const rej = L.signals.filter(s => !s.verified);
  $('#tvList').innerHTML =
    grp('Holding now', L.positions.map(s => item(s, '<span class="pill b">HELD</span>')).join('')) +
    grp('Traded before', L.traded.filter(s => !L.positions.includes(s)).map(s => item(s, pillFor(sigMap[s]?.action))).join('')) +
    grp('Verified signals', ver.map(s => item(s.symbol, `<span class="muted">${s.passed}/${s.total}</span>`)).join('')) +
    grp('Rejected signals', rej.map(s => item(s.symbol, `<span class="muted">${s.passed}/${s.total}</span>`)).join('')) ||
    '<div class="empty">No signals yet — run a scan.</div>';
  document.querySelectorAll('.tv-item').forEach(el => el.onclick = () => openSymbol(el.dataset.s));
}
$('#tvSearch').addEventListener('input', renderTvList);
$('#tvSearch').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.value.trim()) openSymbol(e.target.value.trim().toUpperCase()); });

function checksList(ch) {
  if (!ch || !ch.length) return '<div class="empty">No signal recorded for this stock.</div>';
  return `<div class="chk">${ch.map(c => `<div>${c.pass ? '✅' : '❌'}</div><div><b>${esc(c.name)}</b> — ${esc(c.detail)}</div>`).join('')}</div>`;
}

async function openSymbol(sym) {
  TV.sym = sym; renderTvList();
  $('#tvTitle').textContent = sym; $('#tvSub').textContent = 'Loading…'; $('#tvChart').innerHTML = '';
  const d = await get('/api/chart?symbol=' + encodeURIComponent(sym));
  if (d.error) { $('#tvSub').textContent = d.error; return; }
  const last = d.candles[d.candles.length - 1];
  const pills = [];
  if (d.protected) pills.push('<span class="pill r">PROTECTED · never traded</span>');
  if (d.position) pills.push('<span class="pill b">HELD</span>');
  if (d.signal_at_entry) pills.push(pillFor(d.signal_at_entry.action));
  $('#tvPills').innerHTML = pills.join(' ');
  const gap = last.h52 ? ((last.h52 / last.c - 1) * 100).toFixed(1) : '—';
  $('#tvSub').innerHTML = `Close ${last.c.toFixed(2)} · SMA${d.fast} ${last.f?.toFixed(2)} · SMA${d.slow} ${last.s?.toFixed(2)} · 52w high ${last.h52?.toFixed(2)} (${gap}% above close)` +
    (d.last_bullish_cross ? ` · last bullish cross <b>${d.last_bullish_cross}</b>` : '') + ` · data: ${esc(d.source)}`;
  $('#tvLegend').innerHTML = `<span><i style="background:var(--series-1)"></i>Close</span><span><i style="background:var(--series-2)"></i>SMA ${d.fast}</span>` +
    `<span><i style="background:var(--series-3)"></i>SMA ${d.slow}</span><span><i class="dash"></i>52-week high (sell level)</span>` +
    `<span>● bullish cross</span><span>▲ algo buy · ▼ algo sell</span>`;
  tvChart($('#tvChart'), d);
  const s = d.signal_at_entry;
  $('#tvSigWhen').textContent = s ? `cross evaluated on ${s.signal_date} candle → ${s.action}` : '';
  $('#tvChecksSig').innerHTML = checksList(s?.checks);
  $('#tvNowWhen').textContent = `${d.checks_now.date} close · ${d.checks_now.verified ? 'would BUY now' : 'would not buy now'}`;
  $('#tvChecksNow').innerHTML = checksList(d.checks_now.checks);
  $('#tvTrades').innerHTML = !d.trades.length ? '<div class="empty">The algo has not traded this stock.</div>' :
    `<table><tr><th>Time</th><th>Mode</th><th>Side</th><th class="n">Qty</th><th class="n">Price</th><th class="n">P&amp;L</th><th>Reason</th></tr>` +
    d.trades.map(t => `<tr><td>${esc(t.ts.slice(0, 16).replace('T', ' '))}</td><td>${esc(t.mode)}</td><td>${pillFor(t.side === 'BUY' ? 'BUY' : 'SELL')}</td><td class="n">${t.qty}</td><td class="n">${t.fill_price.toFixed(2)}</td><td class="n ${cls(t.pnl)}">${t.pnl == null ? '' : inr(t.pnl)}</td><td class="muted">${esc(t.reason)}</td></tr>`).join('') + '</table>';
}

function tvChart(el, d) {
  const C = d.candles, W = el.clientWidth || 900, H = el.clientHeight || 380, m = { l: 58, r: 16, t: 14, b: 26 };
  const vals = C.flatMap(c => [c.c, c.f, c.s, c.h52]).filter(v => v != null);
  d.trades.forEach(t => vals.push(t.fill_price));
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
  const X = i => m.l + i / (C.length - 1) * (W - m.l - m.r), Y = v => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
  const path = k => C.map((c, i) => c[k] == null ? null : `${X(i).toFixed(1)},${Y(c[k]).toFixed(1)}`).reduce((a, p) => p ? a + (a && !a.endsWith('M') ? 'L' : '') + p : a + (a ? ' M' : ''), 'M');
  let grid = '';
  for (let i = 0; i <= 4; i++) { const v = lo + (hi - lo) * i / 4; grid += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${v.toFixed(0)}</text>`; }
  const xt = [0, Math.floor(C.length / 3), Math.floor(2 * C.length / 3), C.length - 1].map(i => `<text x="${X(i)}" y="${H - 6}" text-anchor="${i === 0 ? 'start' : i === C.length - 1 ? 'end' : 'middle'}">${C[i].d}</text>`).join('');
  const idx = Object.fromEntries(C.map((c, i) => [c.d, i]));
  const crosses = C.map((c, i) => c.x === 1 && c.s != null ? `<circle cx="${X(i)}" cy="${Y(c.s)}" r="5" fill="var(--series-3)" stroke="var(--surface-1)" stroke-width="2"><title>Bullish cross ${c.d}</title></circle>` : '').join('');
  const trades = d.trades.map(t => {
    const i = idx[t.ts.slice(0, 10)] ?? C.length - 1, x = X(i), y = Y(t.fill_price), up = t.side === 'BUY';
    const pts = up ? `${x},${y + 4} ${x - 7},${y + 15} ${x + 7},${y + 15}` : `${x},${y - 4} ${x - 7},${y - 15} ${x + 7},${y - 15}`;
    return `<polygon points="${pts}" fill="var(--text-primary)" stroke="var(--surface-1)" stroke-width="1.5"/><text x="${x > W - 80 ? x + 8 : x}" y="${up ? y + 27 : y - 19}" text-anchor="${x > W - 80 ? 'end' : 'middle'}" style="fill:var(--text-primary);font-weight:600">${up ? 'BUY' : 'SELL'} ${t.fill_price.toFixed(0)}</text>`;
  }).join('');
  const lastI = C.length - 1, l = C[lastI];
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(d.symbol)} price with SMA ${d.fast} and SMA ${d.slow}"><g class="grid">${grid}</g>
    <path d="${path('h52')}" fill="none" stroke="var(--text-secondary)" stroke-width="1.5" stroke-dasharray="5 4"/>
    <text x="${W - m.r}" y="${Y(l.h52) - 6}" text-anchor="end">52w high ${l.h52.toFixed(0)}</text>
    <path d="${path('s')}" fill="none" stroke="var(--series-3)" stroke-width="2" stroke-linejoin="round"/>
    <path d="${path('f')}" fill="none" stroke="var(--series-2)" stroke-width="2" stroke-linejoin="round"/>
    <path d="${path('c')}" fill="none" stroke="var(--series-1)" stroke-width="2" stroke-linejoin="round"/>
    ${crosses}${trades}${xt}
    <line id="tvx" y1="${m.t}" y2="${H - m.b}" stroke="var(--text-secondary)" visibility="hidden"/>
    <rect x="${m.l}" y="0" width="${W - m.l - m.r}" height="${H}" fill="transparent"/></svg>`;
  const svg = el.querySelector('svg'), tip = $('#tip'), xl = svg.querySelector('#tvx');
  svg.onmousemove = e => {
    const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) * W / r.width;
    const i = Math.max(0, Math.min(lastI, Math.round((x - m.l) / (W - m.l - m.r) * lastI))), c = C[i];
    xl.setAttribute('x1', X(i)); xl.setAttribute('x2', X(i)); xl.setAttribute('visibility', 'visible');
    const f = v => v == null ? '—' : v.toFixed(2);
    tip.innerHTML = `<b>${c.d}</b>${c.x === 1 ? ' · <b>bullish cross</b>' : c.x === -1 ? ' · bearish cross' : ''}<br>Close ${f(c.c)}<br>SMA ${d.fast} ${f(c.f)} · SMA ${d.slow} ${f(c.s)}<br><span class="muted">52w high ${f(c.h52)}</span>`;
    tip.style.display = 'block'; tip.style.left = (e.clientX + 14) + 'px'; tip.style.top = (e.clientY - 10) + 'px';
  };
  svg.onmouseleave = () => { tip.style.display = 'none'; xl.setAttribute('visibility', 'hidden'); };
}
