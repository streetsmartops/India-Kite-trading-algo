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
  <li>Set <code>"mode": "live"</code> in <code>config.json</code> and <code>KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK</code> in <code>.env</code>. Both are required.</li>
  <li>Each trading morning click <b>Log in to Kite</b> (Kite sessions expire daily ~6 AM).</li></ol>
  <p class="warn">Paper mode is the default. Pause stops all new orders instantly (positions are kept). The algo only ever sells shares it bought itself. Full runbook: <code>RUNBOOK.md</code> in the project folder.</p>`;
}

async function load(tab) {
  await loadState();
  if (tab === 'overview') await loadOverview();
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
$('#btnReport').onclick = e => act(e.target, '/api/report', 'Generating…');

const kp = new URLSearchParams(location.search).get('kite');
if (kp) { toast(kp === 'ok' ? '✓ Logged in to Kite for today' : '⚠ Kite login failed'); history.replaceState(null, '', '/'); }
let start = 'overview'; try { start = localStorage.getItem('tab') || 'overview'; } catch {}
(document.querySelector(`#tabs button[data-tab="${start}"]`) || document.querySelector('#tabs button')).click();
setInterval(() => load(cur()), 30000);
window.addEventListener('resize', () => { if (cur() === 'overview' || cur() === 'backtest') load(cur()); });
