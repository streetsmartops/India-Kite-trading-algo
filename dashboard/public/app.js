const $ = s => document.querySelector(s);
const inr = (x, d = 0) => x == null || isNaN(x) ? '—' : '₹' + Number(x).toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: d });
const pct = x => x == null || isNaN(x) ? '—' : (x >= 0 ? '+' : '') + Number(x).toFixed(2) + '%';
const cls = x => x > 0 ? 'up' : x < 0 ? 'down' : '';
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const get = u => fetch(u).then(r => r.json());
let S = null;
const smaLbl = () => S ? `${S.config.strategy.fast_sma}/${S.config.strategy.slow_sma}` : '6/30';
const SET = { data: null, tags: [], dirty: false };  // Settings tab state

function toast(msg, ms = 4000) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('on'), ms); }

// ---------- tabs
document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x.id === b.dataset.tab));
  try { localStorage.setItem('tab', b.dataset.tab); } catch {}
  load(b.dataset.tab);
  if (b.dataset.tab === 'settings' && !SET.dirty) loadSettings();  // not on the 30 s refresh, so a review isn't wiped
});

// ---------- line chart with crosshair tooltip (single series → no legend; the card title names it)
function lineChart(el, pts, { baseline, baseLabel = 'start' } = {}) {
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
    <text x="${W - m.r}" y="${Y(baseline) - 5}" text-anchor="end">${baseLabel} ${inr(baseline)}</text>` : '';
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

const CAPL = { large: 'Large', mid: 'Mid', small: 'Small' };
const capBadge = c => c ? `<span class="capb">${CAPL[c]}</span>` : '';  // size class next to a symbol
const min52 = exit => exit?.high_52w_check_minutes === undefined ? 90 : exit.high_52w_check_minutes || 0;  // 0 = off
function times52(every) {  // when the 52-week-high checks fall, e.g. 10:45, 12:15, 13:45, 15:15 for 90
  const t = [];
  for (let m = 555 + every; every >= 5 && m < 930; m += every) t.push(`${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`);
  return t.length > 6 ? `${t[0]}, ${t[1]} … ${t[t.length - 1]}` : t.join(', ');
}
function exitInfo(p) {  // the size-class profit target, or the 52-week high if that is on and nearer
  const h52 = min52(S?.config.exit) ? p.high_52w || p.high_52w_at_entry : null;
  const t = S?.config.exit?.profit_target_pct || { large: 4.98, mid: 9.98, small: 19.98 };
  const pct = t[p.cap_class || 'small'];
  const tgt = pct ? p.avg_price * (1 + pct / 100) : null;
  const useT = tgt && (!h52 || tgt < h52);
  return { price: useT ? tgt : h52, kind: useT ? `+${pct}% target` : h52 ? '52w high' : 'no target set', h52, tgt, pct };
}
function tile(k, v, s = '', c = '') { return `<div class="tile"><div class="k">${k}</div><div class="v ${c}">${v}</div><div class="s">${s}</div></div>`; }

let sqSym = null;  // the stock picked in the Square off column; kept while the table refreshes
function sqCell(p) {
  const prot = (S?.config.protected_symbols || []).some(s => String(s).trim().toUpperCase() === p.symbol.toUpperCase());
  if (prot) return '<span class="muted">Protected</span>';
  return `<input type="radio" name="sq" value="${esc(p.symbol)}" aria-label="Square off ${esc(p.symbol)}"${p.symbol === sqSym ? ' checked' : ''}>`;
}
function sqButton() {
  const b = $('#btnSquare'), busy = S?.exitToday?.running;
  b.disabled = !sqSym || busy;
  b.textContent = busy ? 'Selling…' : sqSym ? `Square off ${sqSym}` : 'Square off';
}

function posTable(pos, full) {
  if (!pos.length) return `<div class="empty">No open positions. The algo buys when a verified ${smaLbl()} SMA crossover appears.</div>`;
  return `<table><tr><th>Symbol</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Last</th><th class="n">P&amp;L</th>${full ? '<th class="n">Sells at</th><th>Progress to exit</th><th>Since</th><th class="c">Square off</th>' : '<th>To exit</th>'}</tr>` +
    pos.map(p => {
      const last = p.last_price || p.avg_price, pnl = (last - p.avg_price) * p.qty;
      const ex = exitInfo(p), tgt = ex.price, prog = tgt ? Math.max(0, Math.min(100, (last - p.avg_price) / (tgt - p.avg_price) * 100)) : 0;
      const gap = tgt ? (tgt / last - 1) * 100 : null;
      const both = ex.tgt && ex.h52 ? ` · 52w ${ex.h52.toFixed(0)}` : '';
      const toGo = gap != null ? gap.toFixed(1) + '% to go' : '';
      return `<tr>
        <td><b>${esc(p.symbol)}</b>${capBadge(p.cap_class)}</td>
        <td class="n">${p.qty}</td>
        <td class="n">${p.avg_price.toFixed(2)}</td>
        <td class="n">${last.toFixed(2)}</td>
        <td class="n ${cls(pnl)}">${inr(pnl)} <span class="muted">${pct((last / p.avg_price - 1) * 100)}</span></td>` +
      (full ? `
        <td class="n">${tgt ? tgt.toFixed(2) : '—'} <div class="muted">${esc(ex.kind)}${both}</div></td>
        <td><div class="bar" title="${prog.toFixed(0)}%"><i style="width:${prog}%"></i></div><span class="muted">${toGo}</span></td>
        <td>${esc(p.entry_date)}</td>
        <td class="c">${sqCell(p)}</td>`
            : `<td class="muted">${gap != null ? gap.toFixed(1) + '%' : '—'}</td>`) + '</tr>';
    }).join('') + '</table>';
}

async function loadState() {
  S = await get('/api/state');
  const k = S.kpi, m = S.meta, mk = S.market;
  if (S.version) $('#ver').textContent = 'v' + S.version;
  $('#smaSub').textContent = smaLbl();
  const tmTab = document.querySelector('#tabs button[data-tab="training"]');
  tmTab.hidden = S.config.features?.training_model !== true;
  if (tmTab.hidden && tmTab.classList.contains('on')) document.querySelector('#tabs button').click();  // switched off while open
  const mode = (m.mode || S.config.mode || 'paper').toUpperCase();
  $('#badges').innerHTML = [
    `<span class="badge"><span class="dot ${mode === 'LIVE' ? 'r' : 'y'}"></span>${mode === 'LIVE' ? 'LIVE — real orders' : mode === 'LIVE-MONITOR' ? 'LIVE (monitor only)' : 'PAPER trading'}</span>`,
    `<span class="badge"><span class="dot ${mk.open ? 'g' : ''}"></span>Market ${mk.open ? 'open' : mk.tradingDay ? 'closed' : 'holiday/weekend'} · ${esc(mk.ist)} IST</span>`,
    `<span class="badge"><span class="dot ${S.kite.loggedIn ? 'g' : ''}"></span>Kite ${S.kite.loggedIn ? 'connected ' + esc(S.kite.user || '') : S.kite.apiKeyConfigured ? 'not logged in today' : 'API key not set'}</span>`,
    S.paused ? '<span class="badge"><span class="dot r"></span>PAUSED</span>' : '',
    buyBlockBadge(m.buy_block),
    `<span class="badge">Data: ${esc(m.data_source || '—')} · ${esc(m.universe_size || '—')} stocks</span>`,
  ].join('');
  $('#btnPause').textContent = S.paused ? 'Resume' : 'Pause';
  const x = S.exitToday, xb = $('#btnExit');  // absent until the dashboard server is restarted after an update
  xb.hidden = !x;
  if (x) {
    xb.disabled = x.running || !x.count;
    xb.textContent = x.running ? 'Exiting…' : `Exit all trades except Protected${x.count ? ` (${x.count})` : ''}`;
    xb.title = x.count ? 'Pause trading and sell every position the algo holds, except protected stocks' : 'The algo holds nothing it can sell (protected stocks are never sold)';
  }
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
  if (!S.positions.some(p => p.symbol === sqSym)) sqSym = null;  // sold meanwhile
  $('#posFull').innerHTML = posTable(S.positions, true);
  sqButton();
  $('#eqNote').textContent = m.last_cycle ? 'last scan ' + m.last_cycle.replace('T', ' ').slice(0, 16) : 'no scans yet';
}

// Yellow badge while buys are stopped (no money, or Kite refused an order). Hover shows why.
function buyBlockBadge(raw) {
  let b;
  try { b = raw && JSON.parse(raw); } catch {}
  if (!b) return '';
  const why = `${esc(b.why)} (as of ${esc(b.at.replace('T', ' '))}). Sells still run.`;
  return `<span class="badge" title="${why}"><span class="dot y"></span>Buys stopped: ${b.kind === 'rejected' ? 'order refused' : 'no margin'}</span>`;
}

async function loadOverview() {
  const [eq, ev] = await Promise.all([get('/api/equity'), get('/api/events')]);
  lineChart($('#eqChart'), eq.map(e => ({ x: e.ts, y: e.equity })), { baseline: S?.kpi.start });
  $('#events').innerHTML = ev.map(e => `<div class="${e.level}">${esc(e.ts.slice(5, 16).replace('T', ' '))}  ${esc(e.msg)}</div>`).join('') || '<div class="empty">No events yet</div>';
}

async function loadSignals() {
  const sg = await get('/api/signals');
  if (!sg.length) { $('#sigTable').innerHTML = '<div class="empty">No crossover signals yet.</div>'; return; }
  const st = S?.config.strategy;
  $('#sigTable').innerHTML = `<table><tr><th>Seen</th><th>Symbol</th><th>Cross date</th><th class="n">Close</th>
    <th class="n">SMA${st?.fast_sma ?? ''}</th><th class="n">SMA${st?.slow_sma ?? ''}</th><th class="n">52w high</th><th>Checks</th><th>Result</th></tr>` +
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

// ---------- Test run -> Paper trial: a view of the separate paper-trading app. It never sends anything but reads.
document.querySelectorAll('#btTabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#btTabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('#backtest .sub').forEach(x => x.classList.toggle('on', x.id === b.dataset.sub));
  load('backtest');
});
const PAPER_STRATS = { sma_crossover: 'SMA crossover', ichimoku: 'Ichimoku Cloud', rsi: 'RSI pullback', momentum: '6-month momentum' };
async function loadPaper() {
  let d;
  try { d = await get('/api/paper'); } catch (e) { d = { ok: false, error: String(e) }; }
  $('#ppBody').hidden = !d.ok;
  $('#ppMsg').innerHTML = d.ok ? '' : `<div class="msg w">${esc(d.error)} Your live app is not affected.</div>`;
  $('#ppOpenApp').hidden = !d.ok;
  if (!d.ok) { $('#ppNote').textContent = 'A separate app trading with pretend money.'; return; }
  $('#ppOpenApp').href = `http://localhost:${Number(d.port)}`;
  const k = d.kpi, c = d.config, st = c.strategy, t = c.exit.profit_target_pct || {}, when = s => s ? String(s).slice(0, 16).replace('T', ' ') : 'none yet';
  $('#ppNote').textContent = `${PAPER_STRATS[st.name] || st.name} · pretend money, separate app v${d.version} · last scan ${when(d.lastScan)}` + (d.paused ? ' · PAUSED' : '');
  $('#ppRules').textContent = (["sma_crossover", "momentum"].includes(st.name) ? `SMA ${st.fast_sma}/${st.slow_sma}` : PAPER_STRATS[st.name] || st.name)
    + (st.name === 'momentum' && st.momentum ? `, biggest ${st.momentum.gain_days}-day gain first` + (st.momentum.market_sma ? `, Nifty 50 above its ${st.momentum.market_sma}-day average` : '') : '')
    + ` · targets ${['large', 'mid', 'small'].map(x => t[x] ?? 'off').join('/')}%` + (c.exit.sell_at_52w_high ? ' or 52w high' : '') + (c.stop_loss_pct ? ` · stop-loss −${c.stop_loss_pct}%` : ' · no stop-loss');
  $('#ppTiles').innerHTML = [
    tile('Paper equity', inr(k.equity), `from ${inr(k.start)}`),
    tile('Return', pct(k.returnPct), 'open positions included', cls(k.returnPct)),
    tile('Unrealized P&L', inr(k.unrealized), 'on open positions', cls(k.unrealized)),
    tile('Realized P&L', inr(k.realized), `${k.closedTrades} closed trades`, cls(k.realized)),
    tile('Positions', `${k.openPositions} / ${c.max_positions}`, `cash ${inr(k.cash)}`),
    tile('Win rate', k.winRate == null ? '—' : k.winRate.toFixed(0) + '%', 'closed trades only'),
  ].join('');
  if (d.equity.length > 1) lineChart($('#ppChart'), d.equity.map(e => ({ x: e.ts.slice(0, 16).replace('T', ' '), y: e.equity })), { baseline: k.start });
  else $('#ppChart').innerHTML = '<div class="empty">No equity history yet.</div>';
  $('#ppPos').innerHTML = !d.positions.length ? '<div class="empty">The paper app holds nothing.</div>' :
    '<table><tr><th>Symbol</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Last</th><th class="n">P&amp;L</th><th class="n">Target</th><th>Since</th><th>Bought by</th></tr>' + d.positions.map(p => {
      const last = p.last_price || p.avg_price, pnl = (last - p.avg_price) * p.qty, tp = t[p.cap_class || 'small'];
      return `<tr><td><b>${esc(p.symbol)}</b>${capBadge(p.cap_class)}</td><td class="n">${p.qty}</td><td class="n">${p.avg_price.toFixed(2)}</td><td class="n">${last.toFixed(2)}</td>
        <td class="n ${cls(pnl)}">${inr(pnl)} <span class="muted">${pct((last / p.avg_price - 1) * 100)}</span></td><td class="n">${tp ? (p.avg_price * (1 + tp / 100)).toFixed(2) : '—'}</td>
        <td>${esc(p.entry_date)}</td><td class="muted">${esc(PAPER_STRATS[p.strategy] || p.strategy || '')}</td></tr>`;
    }).join('') + '</table>';
  $('#ppOrders').innerHTML = !d.orders.length ? '<div class="empty">No paper orders yet.</div>' :
    '<table><tr><th>Time</th><th>Side</th><th>Symbol</th><th class="n">Qty</th><th class="n">Fill</th><th class="n">P&amp;L</th></tr>' + d.orders.map(x =>
      `<tr title="${esc(x.reason)}"><td>${esc(when(x.ts))}</td><td><span class="pill ${x.side === 'BUY' ? 'b' : 'g'}">${esc(x.side)}</span></td><td><b>${esc(x.symbol)}</b></td>
        <td class="n">${x.qty}</td><td class="n">${x.fill_price ? x.fill_price.toFixed(2) : '—'}</td><td class="n ${cls(x.pnl)}">${x.pnl == null ? '' : inr(x.pnl)}</td></tr>`).join('') + '</table>';
  $('#ppLog').innerHTML = '<table>' + d.events.map(e => `<tr><td class="muted" style="white-space:nowrap">${esc(when(e.ts))}</td><td>${esc(e.msg)}</td></tr>`).join('') + '</table>';
}

// ---------- Training Model: a view of the separate signal-model project (feature flag training_model)
const TM_FEAT = { gain_21: '1-month gain', gain_126: '6-month gain', gain_252: '1-year gain', rel_gain_126: '6-month gain compared with the Nifty',
  pct_of_high: 'Distance from the 52-week high', above_low: 'Height above the 52-week low', spread: 'Crossover strength', above_slow: 'Price above the slow average',
  vol_20: 'Price swings, 1 month', vol_60: 'Price swings, 3 months', range_14: 'Daily range', volume_ratio: 'Recent volume', turnover_log: 'Money traded per day',
  signals_today: 'Signals that day', nifty_vs_50: 'Nifty against its 50-day average', nifty_gain_21: 'Nifty 1-month gain', nifty_gain_126: 'Nifty 6-month gain',
  nifty_vol_20: 'Nifty price swings', target: 'Size of the target' };
function showModelAccount(a, cmp) {
  $('#tmAcctCard').hidden = !a;
  if (!a) return;
  $('#tmAcctNote').textContent = `Buys the model's picks at the next open: ${a.per_position_pct}% each, up to ${a.max_positions} stocks, sold at your usual targets. No real orders.`;
  const row = (name, c) => c && c.value != null
    ? `<tr><td>${name}</td><td class="n">${inr(c.capital)}</td><td class="n">${inr(c.value)}</td><td class="n ${cls(c.profit)}">${inr(c.profit)}</td><td class="n ${cls(c.pct)}">${pct(c.pct)}</td></tr>`
    : `<tr><td>${name}</td><td class="muted" colspan="4">No figures for these days</td></tr>`;
  $('#tmCompare').innerHTML = a.start === a.as_of ? `<div class="msg">Started with ${inr(a.capital)} at the close on ${esc(a.start)}. After the next trading day, a table here compares it with this app and the paper trial.</div>` : `<table><tr><th>Close on ${esc(a.start)} to ${esc(a.as_of)}</th><th class="n">Capital</th><th class="n">Worth</th><th class="n">Gain since the start</th><th class="n">Return</th></tr>`
    + row('<b>Model</b> (pretend)', { capital: a.capital, value: a.value, profit: a.value - a.capital, pct: a.return_pct })
    + row(cmp?.own?.live ? 'This app (live)' : 'This app (paper)', cmp?.own) + row('Paper trial', cmp?.paper) + '</table>';
  $('#tmNext').innerHTML = `<div class="msg">${a.next.length ? `To buy at the next open: <b>${esc(a.next.join(', '))}</b>`
    : a.positions.length >= a.max_positions ? 'Nothing to buy: every place is taken.'
      : a.last_signals ? `Nothing to buy at the next open: the model expects no profit from the ${a.last_signals} new signal${a.last_signals > 1 ? 's' : ''}. It buys only what it expects to gain.`
        : 'Nothing to buy at the next open: no new signals.'}</div>`;
  $('#tmPos').innerHTML = !a.positions.length ? `<div class="empty">Holding nothing. Cash ${inr(a.cash)}.</div>`
    : `<table><tr><th>Holding · cash ${inr(a.cash)}</th><th>Bought</th><th class="n">Qty</th><th class="n">Buy price</th><th class="n">Close</th><th class="n">Target</th><th class="n">Gain</th></tr>` + a.positions.map(p =>
      `<tr><td><b>${esc(p.symbol)}</b>${capBadge(p.size)}</td><td>${esc(p.bought)}</td><td class="n">${p.qty}</td><td class="n">${p.buy.toFixed(2)}</td><td class="n">${p.price.toFixed(2)}</td><td class="n">${p.target.toFixed(2)}</td><td class="n ${cls(p.profit)}">${inr(p.profit)}</td></tr>`).join('') + '</table>';
  $('#tmTrades').innerHTML = !a.trades.length ? '' : `<table><tr><th>Sold · ${a.trades.length} in all</th><th>Bought</th><th>Sold on</th><th class="n">Qty</th><th class="n">Buy price</th><th class="n">Sell price</th><th class="n">Profit</th></tr>` + a.trades.slice(-20).reverse().map(t =>
    `<tr><td><b>${esc(t.symbol)}</b>${capBadge(t.size)}</td><td>${esc(t.bought)}</td><td>${esc(t.sold)}</td><td class="n">${t.qty}</td><td class="n">${t.buy.toFixed(2)}</td><td class="n">${t.sell.toFixed(2)}</td><td class="n ${cls(t.profit)}">${inr(t.profit)}</td></tr>`).join('') + '</table>';
}
async function loadTraining() {
  let d;
  try { d = await get('/api/training'); } catch (e) { d = { ok: false, error: String(e) }; }
  const m = d.model, day = d.day;
  $('#tmBody').hidden = !d.ok;
  $('#tmMsg').innerHTML = !d.ok ? `<div class="msg w">${esc(d.error)} Your live app is not affected.</div>`
    : d.late ? `<div class="msg w"><b>Behind:</b> no result yet for ${esc(d.due)}. It needs that day's Kite login and the Mac awake at 16:15 or 20:15. Prices are filled in after your next login; signals from missed days are not scored.</div>` : '';
  if (!d.ok) return;
  $('#tmNote').innerHTML = `A separate project that scores new buy signals · v${esc(d.version)} · <a href="${esc(d.repo)}" target="_blank" rel="noopener">${esc(d.repo.replace('https://', ''))}</a>`;
  showModelAccount(d.account, d.compare);
  const rec = day?.record || { saved: 0, finished: 0 };
  $('#tmTiles').innerHTML = [
    tile('Status', d.late ? 'Behind' : 'Up to date', day ? `last run covers ${esc(day.day)}` : 'no daily run yet', d.late ? 'down' : 'up'),
    ...(d.account ? [tile('Pretend account', inr(d.account.value), `${pct(d.account.return_pct)} on ${inr(d.account.capital)}`, cls(d.account.return_pct))] : []),
    tile('Last trained', m ? esc(m.trained) : '—', m ? `next on or after ${esc(m.next)}` : 'not trained yet'),
    tile('Learned from', m ? m.rows.toLocaleString('en-IN') : '—', m ? `signals, ${esc(m.from.slice(0, 7))} to ${esc(m.to.slice(0, 7))}` : ''),
    tile('New signals', day ? day.signals : '—', day ? `scored for ${esc(day.lastSession)}` : ''),
    tile('Forecasts', `${rec.finished} / ${rec.saved}`, 'finished / saved'),
    ...(rec.avg_net_pct != null ? [tile('Real result', pct(rec.avg_net_pct), `per finished signal · better half ${pct(rec.better_half_net_pct)}`, cls(rec.avg_net_pct))] : []),
  ].join('');
  if (m) {
    const lost = Object.entries(m.beats).filter(([, v]) => !v).map(([k]) => k);
    $('#tmTest').textContent = 'Past prices, on years it had not seen · per trade, after charges';
    $('#tmVerdict').innerHTML = `<div class="msg ${lost.length ? 'w' : 'ok'}">${lost.length ? `Not clearly better than: <b>${esc(lost.join(', '))}</b>. No case for using it with real money yet.` : 'Clearly better than every simple rule on past prices. The saved forecasts still have to confirm it.'}</div>`;
    $('#tmRules').innerHTML = '<table><tr><th>How signals are chosen</th><th class="n">Average profit</th><th class="n">Reached target</th><th class="n">Days held</th><th class="n">Trades</th></tr>' + m.rules.map(r =>
      `<tr><td>${r.rule.startsWith('Model') ? `<b>${esc(r.rule)}</b>` : esc(r.rule)}</td><td class="n ${cls(r.avg_net_pct)}">${pct(r.avg_net_pct)}</td><td class="n">${r.hit_pct}%</td><td class="n">${r.avg_days}</td><td class="n">${r.trades.toLocaleString('en-IN')}</td></tr>`).join('') + '</table>';
    $('#tmFeat').innerHTML = '<table>' + m.features.map(x => { const i = x.lastIndexOf(' '), k = x.slice(0, i); return `<tr><td>${esc(TM_FEAT[k] || k)}</td><td class="n">${esc(x.slice(i + 1))}</td></tr>`; }).join('') + '</table>';
  } else {
    $('#tmTest').textContent = $('#tmVerdict').innerHTML = $('#tmFeat').innerHTML = '';
    $('#tmRules').innerHTML = '<div class="empty">Not trained yet.</div>';
  }
  $('#tmSignals').innerHTML = !d.forecasts.length ? '<div class="empty">No signals scored yet.</div>' :
    '<table><tr><th>Date</th><th>Symbol</th><th class="n">Close</th><th class="n">Expected profit</th><th class="n">Chance of target</th><th class="n">6-month gain</th></tr>' + d.forecasts.map(f =>
      `<tr><td>${esc(f.date)}</td><td><b>${esc(f.symbol)}</b>${capBadge(f.size)}</td><td class="n">${f.close.toFixed(2)}</td><td class="n ${cls(f.expected_net_pct)}">${pct(f.expected_net_pct)}</td>
        <td class="n">${(f.chance * 100).toFixed(0)}%</td><td class="n">${pct(f.gain_126)}</td></tr>`).join('') + '</table>';
  $('#tmLog').innerHTML = !d.log.length ? '<div class="empty">Nothing logged yet.</div>' : '<table>' + d.log.map(l => `<tr><td>${esc(l)}</td></tr>`).join('') + '</table>';
}

async function loadReports() {
  const r = await get('/api/reports');
  $('#repList').innerHTML = !r.length ? '<div class="empty">No reports yet. One is generated automatically after the last session of each week.</div>' :
    `<table><tr><th>Week</th><th>Dates</th><th>Mode</th><th class="n">Equity</th><th class="n">Week return</th></tr>` +
    r.map(x => `<tr class="click" data-f="${esc(x.file)}">
      <td><b>${esc(x.week)}</b></td><td>${esc(x.from)} → ${esc(x.to)}</td><td>${esc(x.mode)}</td>
      <td class="n">${inr(x.equity)}</td><td class="n ${cls(x.ret)}">${pct(x.ret)}</td></tr>`).join('') + '</table>';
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
    tile('Avg hold', (b.avg_hold_days ?? '—') + ' days', 'entry → exit'),
    tile('Still open', b.open_positions.length, 'no exit reached yet'),
    ...(b.exits_by ? [tile('Exits', [b.exits_by.target, b.exits_by['52w_high'], b.exits_by.stop_loss].filter(x => x != null).join(' / '),
      'profit target' + (b.exits_by['52w_high'] != null ? ' / 52w high' : '') + (b.exits_by.stop_loss != null ? ' / stop-loss' : ''))] : []),
  ].join('');
  const bp = b.params;
  const targets = (bp?.profit_target_pct ? ` · targets L/M/S ${['large', 'mid', 'small'].map(c => bp.profit_target_pct[c] ?? 'off').join('/')}%` : '')
    + (bp?.stop_loss_pct ? ` · stop-loss −${bp.stop_loss_pct}%` : '');
  const used = bp ? ` · SMA ${bp.fast_sma}/${bp.slow_sma}${targets} · ${bp.max_positions} positions · run ${String(b.ran_at || '').replace('T', ' ')}` : '';
  $('#btNote').textContent = `${b.symbols_tested} stocks · charges included` + used;
  lineChart($('#btChart'), b.curve.map(c => ({ x: c.date, y: c.equity })), { baseline: b.starting_capital });
  $('#btTrades').innerHTML = `<table><tr><th>Symbol</th><th>Entry</th><th>Exit</th><th>Why</th><th class="n">Days</th><th class="n">P&amp;L</th></tr>` +
    b.trades.slice().reverse().map(t => `<tr>
      <td><b>${esc(t.symbol)}</b>${capBadge(t.cap)}</td><td>${t.entry}</td><td>${t.exit}</td>
      <td class="muted">${{ target: 'target', stop_loss: 'stop-loss', same_day: 'same day' }[t.exit_reason] || (t.exit_reason ? '52w high' : '')}</td>
      <td class="n">${t.days}</td><td class="n ${cls(t.pnl)}">${inr(t.pnl)}</td></tr>`).join('') + '</table>';
  $('#btOpen').innerHTML = `<table><tr><th>Symbol</th><th>Entry</th><th class="n">Entry px</th><th class="n">Last</th><th class="n">Sells at</th><th class="n">Unrealized</th></tr>` +
    b.open_positions.map(p => {
      const sellsAt = !p.target_px && !p.target_52w ? '—' : p.target_px && (!p.target_52w || p.target_px < p.target_52w) ? p.target_px + ' <span class="muted">target</span>'
                                                                : p.target_52w + ' <span class="muted">52w</span>';
      return `<tr>
        <td><b>${esc(p.symbol)}</b>${capBadge(p.cap)}</td><td>${p.entry}</td>
        <td class="n">${p.entry_px}</td><td class="n">${p.last}</td><td class="n">${sellsAt}</td>
        <td class="n ${cls(p.unrealized)}">${inr(p.unrealized)}</td></tr>`;
    }).join('') + '</table>';
}

function loadSetup() {
  const c = S?.config || {};
  $('#setupBody').innerHTML = `
  <h3>How the algo trades</h3>
  <ul><li><b>Universe:</b> ${esc(S?.meta.universe_size || '')} stocks — NSE lists: ${esc((c.universe?.indices || []).join(', '))}, minus protected holdings.</li>
  <li><b>Buy:</b> SMA ${c.strategy?.fast_sma} crosses above SMA ${c.strategy?.slow_sma} on a <i>completed</i> daily candle, and passes every verification check (fresh data, recomputed SMAs agree, spread ≥ ${c.verification?.min_sma_spread_pct}%, close and live price above SMA${c.strategy?.slow_sma}, liquidity ≥ ₹${c.verification?.min_avg_turnover_cr} Cr/day, price ≤ ${c.verification?.max_pct_of_52w_high}% of 52w high).</li>
  <li><b>Sell:</b> live price reaches its profit target: large cap +${c.exit?.profit_target_pct?.large ?? 4.98}%, mid cap +${c.exit?.profit_target_pct?.mid ?? 9.98}%, small cap +${c.exit?.profit_target_pct?.small ?? 19.98}% above the buy price (large = Nifty 100, mid = Midcap 150, small = Smallcap 250 and others; fixed at purchase).${min52(c.exit) ? ` Also at the 52-week high, checked every ${min52(c.exit)} minutes (${times52(min52(c.exit))}).` : ''}${c.execution?.stop_loss_pct ? ` Also when it falls ${c.execution.stop_loss_pct}% below the buy price (stop-loss).` : ' No stop-loss.'}</li>
  <li><b>Protected CORE holdings (never bought, never sold):</b> ${esc((c.protected_symbols || []).join(', ') || 'none')}</li>
  <li><b>Sizing:</b> up to ${c.max_positions} positions, ${c.per_position_pct}% of equity each (max ₹${c.execution?.max_order_value}), CNC delivery, limit orders ±${c.execution?.limit_buffer_pct}% around last price.</li>
  <li><b>Schedule:</b> weekdays 09:15–15:30 IST, scans every ${c.execution?.scan_interval_minutes} min${(c.execution?.watch_seconds ?? 10) ? `, held stocks checked against their target every ${Math.max(3, c.execution?.watch_seconds ?? 10)} s in between` : ''}; entries ${esc((c.execution?.entry_window_ist || []).join('–'))}. Holidays from <code>data/holidays.json</code>.</li></ul>
  <h3>Going live (you do these steps)</h3>
  <ol><li>Create a Kite Connect app at <b>developers.kite.trade</b>. Set its redirect URL to <code>http://127.0.0.1:5006/api/kite/callback</code>.</li>
  <li>Copy <code>.env.example</code> to <code>.env</code>, fill <code>KITE_API_KEY</code> and <code>KITE_API_SECRET</code>.</li>
  <li>Register your static IP with Zerodha if their API order rules require it for your account.</li>
  <li>Set <code>"mode": "live"</code> in <code>settings.json</code> and <code>KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK</code> in <code>.env</code>. Both are required.</li>
  <li>Each trading morning click <b>Log in to Kite</b> (Kite sessions expire daily ~6 AM).</li></ol>
  <p>Change capital, limits, SMA lengths, index lists and protected holdings in the <b>Settings</b> tab. They are saved to <code>settings.json</code> in the project folder (your private copy of <code>settings.template.json</code>). Paper/live mode is only changed in the file. Check hand edits with <code>.venv/bin/python -m engine.cli settings</code>.</p>
  <p class="warn">Paper mode is the default. Pause stops all new orders instantly (positions are kept). The algo only ever sells shares it bought itself. Guides: <code>docs/kite-setup/</code> and <code>docs/runbook/</code> in the project folder.</p>`;
}

async function load(tab) {
  await loadState();
  if (tab === 'overview') await loadOverview();
  if (tab === 'trading') await loadTrading();
  if (tab === 'signals') await loadSignals();
  if (tab === 'orders') await loadOrders();
  if (tab === 'reports') await loadReports();
  if (tab === 'backtest') await ($('#btPaper').classList.contains('on') ? loadPaper() : loadBacktest());
  if (tab === 'setup') loadSetup();
  if (tab === 'training') await loadTraining();
}
const cur = () => document.querySelector('#tabs button.on').dataset.tab;

async function act(btn, url, label) {
  btn.disabled = true; const t = btn.textContent; btn.textContent = label;
  try { const r = await fetch(url, { method: 'POST' }).then(r => r.json()); toast((r.ok ? '✓ ' : '⚠ ') + (r.out || '').trim().split('\n').slice(-3).join('\n')); }
  finally { btn.disabled = false; btn.textContent = t; load(cur()); }
}
$('#btnScan').onclick = e => act(e.target, '/api/scan', 'Scanning…');
$('#btnPause').onclick = e => act(e.target, S?.paused ? '/api/resume' : '/api/pause', '…');

// ---------- kill switch (top button): pause, then sell every algo position except protected stocks
$('#btnExit').onclick = async () => {
  const d = $('#exitDlg'), box = $('#exitBody');
  const closeRow = '<div class="reset-row"><button type="button" id="exitClose">Close</button></div>';
  const wireClose = () => { $('#exitClose').onclick = () => d.close(); };
  box.innerHTML = '<div class="empty">Checking what the algo holds…</div>';
  d.showModal();
  let p;
  try { p = await get('/api/exit-today'); } catch (e) { p = { error: String(e) }; }
  if (p.error) { box.innerHTML = `<div class="msg e">${esc(p.error)}</div>` + closeRow; return wireClose(); }
  const live = p.mode === 'live', val = p.sell.reduce((s, r) => s + r.qty * r.last_price, 0), pnl = p.sell.reduce((s, r) => s + r.qty * (r.last_price - r.avg_price), 0);
  const skip = p.skip.map(s => `<div class="msg w"><b>${esc(s.symbol)}</b> will not be sold: ${esc(s.why)}.</div>`).join('');
  box.innerHTML = (p.sell.length ? `<div class="scroll"><table><tr><th>Stock</th><th>Bought</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Last scan price</th><th class="n">P&amp;L</th></tr>`
    + p.sell.map(r => {
      const g = (r.last_price - r.avg_price) * r.qty;
      return `<tr><td><b>${esc(r.symbol)}</b></td><td>${esc(r.entry_date || '')}</td><td class="n">${r.qty}</td><td class="n">${r.avg_price.toFixed(2)}</td>
        <td class="n">${r.last_price.toFixed(2)}</td><td class="n ${cls(g)}">${inr(g)}</td></tr>`;
    }).join('')
    + `<tr><td colspan="4"><b>About ${inr(val)}</b></td><td></td><td class="n ${cls(pnl)}"><b>${inr(pnl)}</b></td></tr></table></div>` : '')
    + skip + p.blockers.map(b => `<div class="msg e">${esc(b)}</div>`).join('')
    + (p.allowed ? `<ul><li>${live ? '<b>Real sell orders go to Kite.</b> This cannot be undone.' : 'Paper mode: no real orders.'}</li>
      <li>Trading is paused first and <b>stays paused</b> until you click Resume.</li>
      <li>Protected stocks and shares you bought yourself in Kite are never sold.</li>
      ${live ? '<li>Limit orders, up to 2% below the live price. It can take about 2 minutes.</li>' : ''}</ul>
      <div class="reset-row"><button type="button" id="exitClose" autofocus>Cancel</button><button type="button" class="danger" id="exitGo">${live ? 'Sell' : 'Paper-sell'} ${p.sell.length} stock${p.sell.length > 1 ? 's' : ''} now</button></div>` : closeRow);
  wireClose();
  if (!p.allowed) return;
  $('#exitGo').onclick = async () => {
    $('#exitGo').disabled = $('#exitClose').disabled = true; $('#exitGo').textContent = 'Selling…';
    let r;
    try { r = await postJson('/api/exit-today', { confirm_text: 'EXIT' }); }
    catch { r = { errors: ['The dashboard stopped answering. The exit may still be running: check the Orders tab and Kite.'] }; }
    box.innerHTML = `<div class="msg ${r.ok ? 'ok' : 'e'}">${esc(r.message || (r.errors || ['Exit failed']).join(' '))}</div>`
      + (r.rows?.length ? `<table><tr><th>Stock</th><th class="n">Sold</th><th class="n">Value</th><th>Note</th></tr>`
        + r.rows.map(o => `<tr><td><b>${esc(o.symbol)}</b></td>
            <td class="n ${o.sold >= o.qty ? 'up' : 'down'}">${o.sold} / ${o.qty}</td>
            <td class="n">${o.value ? inr(o.value) : '—'}</td><td>${esc(o.why)}</td></tr>`).join('') + '</table>' : '')
      + closeRow;
    wireClose(); await loadState(); load(cur());
  };
};
// ---------- square off one stock (Positions → Open positions): sell it, trading carries on
$('#posFull').addEventListener('change', e => { if (e.target.name === 'sq') { sqSym = e.target.value; sqButton(); } });
$('#btnSquare').onclick = async () => {
  const sym = sqSym, d = $('#sqDlg'), box = $('#sqBody');
  if (!sym) return;
  const closeRow = '<div class="reset-row"><button type="button" id="sqClose">Close</button></div>';
  const wireClose = () => { $('#sqClose').onclick = () => d.close(); };
  $('#sqTitle').textContent = `Square off ${sym}`;
  box.innerHTML = '<div class="empty">Checking…</div>';
  d.showModal();
  let p;
  try { p = await get('/api/square-off?symbol=' + encodeURIComponent(sym)); } catch (e) { p = { error: String(e) }; }
  if (p.error || !p.allowed) {
    box.innerHTML = (p.error ? [p.error] : p.blockers).map(b => `<div class="msg e">${esc(b)}</div>`).join('') + closeRow;
    return wireClose();
  }
  const r = p.sell[0], live = p.mode === 'live', g = (r.last_price - r.avg_price) * r.qty;
  box.innerHTML = `<div class="scroll"><table><tr><th>Stock</th><th>Bought</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Last scan price</th><th class="n">P&amp;L</th></tr>
      <tr><td><b>${esc(r.symbol)}</b></td><td>${esc(r.entry_date || '')}</td><td class="n">${r.qty}</td><td class="n">${r.avg_price.toFixed(2)}</td>
      <td class="n">${r.last_price.toFixed(2)}</td><td class="n ${cls(g)}">${inr(g)}</td></tr></table></div>
    <ul><li>${live ? '<b>A real sell order goes to Kite.</b> This cannot be undone.' : 'Paper mode: no real order.'}</li>
      ${live ? '<li>Limit order, up to 2% below the live price. It can take about a minute.</li>' : ''}
      <li>${p.paused ? 'Trading is paused, so nothing new is bought until you click Resume.' : `Trading carries on: the next scan can use about ${inr(r.qty * r.last_price)} for another stock${live ? ', as far as Kite has released it as margin' : ''}.`}</li>
      <li>This sale, and today's buy of ${esc(r.symbol)} if there was one, don't count towards Max orders per day.</li></ul>
    <div class="reset-row"><button type="button" id="sqClose" autofocus>Cancel</button><button type="button" class="danger" id="sqGo">${live ? 'Sell' : 'Paper-sell'} ${r.qty} ${esc(r.symbol)} now</button></div>`;
  wireClose();
  $('#sqGo').onclick = async () => {
    $('#sqGo').disabled = $('#sqClose').disabled = true; $('#sqGo').textContent = 'Selling…';
    let o;
    try { o = await postJson('/api/square-off', { symbol: sym, confirmed: true }); }
    catch { o = { errors: ['The dashboard stopped answering. The sale may still be running: check the Orders tab and Kite.'] }; }
    const why = o.rows?.[0]?.why;
    box.innerHTML = `<div class="msg ${o.ok ? 'ok' : 'e'}">${esc(o.message || (o.errors || ['Square off failed']).join(' '))}${why ? '<br>' + esc(why) : ''}</div>` + closeRow;
    wireClose(); await loadState();
  };
};
// ---------- kill switch: pause, then sell EVERYTHING the algo holds (Positions → Exit all trades except Protected)
document.querySelectorAll('#posTabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#posTabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('#positions .sub').forEach(x => x.classList.toggle('on', x.id === b.dataset.sub));
  if (b.dataset.sub === 'posExit') loadExitAll();
  if (b.dataset.sub === 'posProt') loadProtected();
});
$('#exitAllRefresh').onclick = () => loadExitAll();
async function loadExitAll() {
  const box = $('#exitAllBody');
  box.innerHTML = '<div class="empty">Checking what the algo holds…</div>';
  let p;
  try { p = await get('/api/exit-all'); } catch (e) { p = { error: String(e) }; }
  if (p.error) { box.innerHTML = `<div class="msg e">${esc(p.error)}</div>`; return; }
  const live = p.mode === 'live', val = p.sell.reduce((s, r) => s + r.qty * r.last_price, 0), pnl = p.sell.reduce((s, r) => s + r.qty * (r.last_price - r.avg_price), 0);
  box.innerHTML = (p.sell.length ? `<div class="scroll"><table><tr><th>Stock</th><th>Bought</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Last scan price</th><th class="n">P&amp;L</th></tr>`
    + p.sell.map(r => {
      const g = (r.last_price - r.avg_price) * r.qty;
      return `<tr><td><b>${esc(r.symbol)}</b></td><td>${esc(r.entry_date || '')}</td><td class="n">${r.qty}</td><td class="n">${r.avg_price.toFixed(2)}</td>
        <td class="n">${r.last_price.toFixed(2)}</td><td class="n ${cls(g)}">${inr(g)}</td></tr>`;
    }).join('')
    + `<tr><td colspan="4"><b>${p.sell.length} stock${p.sell.length > 1 ? 's' : ''}, about ${inr(val)}</b></td><td></td><td class="n ${cls(pnl)}"><b>${inr(pnl)}</b></td></tr></table></div>` : '')
    + p.skip.map(s => `<div class="msg w"><b>${esc(s.symbol)}</b> will not be sold: ${esc(s.why)}.</div>`).join('')
    + p.blockers.map(b => `<div class="msg e">${esc(b)}</div>`).join('')
    + (p.allowed ? `<ul><li>${live ? '<b>Real sell orders go to Kite for every stock above.</b> This cannot be undone.' : 'Paper mode: no real orders.'}</li>
      <li>Trading is paused first and <b>stays paused</b> until you click Resume.</li>
      ${live ? '<li>Each sale is capped at what Kite shows in your account, so shares you sold by hand or bought yourself are safe.</li><li>Limit orders, up to 2% below the live price. It can take about 2 minutes.</li><li>Stocks bought before today are sold from your holdings: Kite may ask for CDSL authorisation (TPIN) unless you have DDPI, as for normal sells.</li>' : ''}</ul>
      <div class="reset-row"><input id="exitAllText" placeholder="Type EXIT ALL" autocomplete="off"><button type="button" class="danger" id="exitAllGo" disabled>${live ? 'Sell' : 'Paper-sell'} all ${p.sell.length} stock${p.sell.length > 1 ? 's' : ''} now</button></div>` : '');
  if (!p.allowed) return;
  const txt = $('#exitAllText'), go = $('#exitAllGo');
  txt.oninput = () => { go.disabled = txt.value.trim().toUpperCase() !== 'EXIT ALL'; };
  go.onclick = async () => {
    go.disabled = txt.disabled = $('#exitAllRefresh').disabled = true; go.textContent = 'Selling…';
    let r;
    try { r = await postJson('/api/exit-all', { confirm_text: txt.value }); }
    catch { r = { errors: ['The dashboard stopped answering. The exit may still be running: check the Orders tab and Kite.'] }; }
    $('#exitAllRefresh').disabled = false;
    box.innerHTML = `<div class="msg ${r.ok ? 'ok' : 'e'}">${esc(r.message || (r.errors || ['Exit failed']).join(' '))}</div>`
      + (r.rows?.length ? `<table><tr><th>Stock</th><th class="n">Sold</th><th class="n">Value</th><th>Note</th></tr>`
        + r.rows.map(o => `<tr><td><b>${esc(o.symbol)}</b></td>
            <td class="n ${o.sold >= o.qty ? 'up' : 'down'}">${o.sold} / ${o.qty}</td>
            <td class="n">${o.value ? inr(o.value) : '—'}</td><td>${esc(o.why)}</td></tr>`).join('') + '</table>' : '');
    await loadState();
  };
}
// ---------- Positions → Protected stocks: your own Kite holdings on the protected list (read-only)
$('#protRefresh').onclick = () => loadProtected();
const pctTxt = v => v == null ? '' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`;
async function loadProtected() {
  $('#protStatus').textContent = 'Reading your holdings from Kite…';
  let d;
  try { d = await get('/api/protected'); } catch (e) { d = { error: String(e), rows: [], totals: {}, history: [], protected: [] }; }
  if (d.error && !d.rows) { $('#protStatus').textContent = d.error; return; }
  const t = d.totals || {};
  $('#protStatus').innerHTML = !d.protected.length ? 'No protected stocks yet: add them on the Settings tab.'
    : d.live ? `Live from Kite · read ${esc((d.as_of || '').slice(11, 16))} IST`
    : d.as_of ? `${d.logged_in ? esc(d.error || 'Kite did not answer') : 'Kite not logged in today'}: showing the last read, ${esc(d.as_of.slice(0, 16).replace('T', ' '))}`
    : 'Log in to Kite to read your protected stocks.';
  const missing = (d.not_held || []).map(s => `<div class="msg w"><b>${esc(s)}</b> is on your protected list but not in your Kite holdings.</div>`).join('');
  $('#protTable').innerHTML = (!d.rows.length ? '<div class="empty">Nothing to show yet.</div>' :
    `<div class="scroll"><table><tr><th>Stock</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Last</th><th class="n">Day change</th><th class="n">Total P&amp;L</th><th>Held since · days</th></tr>`
    + d.rows.map(r => `<tr><td><b>${esc(r.symbol)}</b></td><td class="n">${r.qty}</td><td class="n">${r.avg_price.toFixed(2)}</td><td class="n">${r.last_price.toFixed(2)}</td>
        <td class="n ${cls(r.day_change)}">${inr(r.day_change)}<br><small>${pctTxt(r.day_change_pct)}</small></td>
        <td class="n ${cls(r.pnl)}">${inr(r.pnl)}<br><small>${pctTxt(r.pnl_pct)}</small></td>
        <td><input type="date" data-sym="${esc(r.symbol)}" value="${esc(r.held_since || '')}" max="${new Date().toISOString().slice(0, 10)}" aria-label="${esc(r.symbol)} held since">
          <br><small>${r.days_held == null ? '<span class="muted">set the date to count days</span>' : `<b>${r.days_held.toLocaleString('en-IN')}</b> days held`}</small></td></tr>`).join('')
    + `<tr><td colspan="4"><b>${t.stocks} stock${t.stocks === 1 ? '' : 's'}</b></td><td class="n ${cls(t.day_change)}"><b>${inr(t.day_change)}</b><br><small>${pctTxt(t.day_change_pct)}</small></td>
        <td class="n ${cls(t.pnl)}"><b>${inr(t.pnl)}</b><br><small>${pctTxt(t.pnl_pct)}</small></td><td></td></tr></table></div>`) + missing;
  document.querySelectorAll('#protTable input[type=date]').forEach(inp => inp.onchange = async () => {
    let r;
    try { r = await postJson('/api/protected/since', { symbol: inp.dataset.sym, date: inp.value }); } catch (e) { r = { errors: [String(e)] }; }
    toast(r.ok ? `✓ ${inp.dataset.sym}: held since ${r.held_since || 'cleared'}` : '⚠ ' + (r.errors || ['Not saved']).join(' '));
    loadProtected();
  });
  $('#protTiles').innerHTML = [
    tile('Current value', inr(t.value), `${t.stocks || 0} protected stock${t.stocks === 1 ? '' : 's'}`),
    tile('Invested', inr(t.invested), 'at your average buy prices'),
    tile('Total P&amp;L', inr(t.pnl), pctTxt(t.pnl_pct), cls(t.pnl)),
    tile('Day change', inr(t.day_change), pctTxt(t.day_change_pct), cls(t.day_change)),
  ].join('');
  const hist = (d.history || []).map(h => ({ x: h.date, y: h.value }));
  if (hist.length) lineChart($('#protChart'), hist, { baseline: t.invested || undefined, baseLabel: 'invested' });
  else $('#protChart').innerHTML = '<div class="empty">Builds up from the first day this tab reads Kite.</div>';
  $('#protAlloc').innerHTML = !d.rows.length || !t.value ? '<div class="empty">—</div>' : '<div class="alloc">' + d.rows.map(r => {
    const w = r.value / t.value * 100;
    return `<b>${esc(r.symbol)}</b><div class="track"><div class="bar" style="width:${w.toFixed(1)}%"></div></div><span class="n">${w.toFixed(1)}%</span>`;
  }).join('') + '</div>';
}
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
$('#btnBacktest').onclick = e => { toast('Test run started — downloading 3 years of candles can take a few minutes…', 8000); act(e.target, '/api/backtest/run', 'Running test…'); };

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
  if (d.cap_class) pills.push(`<span class="pill">${CAPL[d.cap_class]} cap</span>`);
  if (d.signal_at_entry) pills.push(pillFor(d.signal_at_entry.action));
  $('#tvPills').innerHTML = pills.join(' ');
  const gap = last.h52 ? ((last.h52 / last.c - 1) * 100).toFixed(1) : '—';
  $('#tvSub').innerHTML = `Close ${last.c.toFixed(2)} · SMA${d.fast} ${last.f?.toFixed(2)} · SMA${d.slow} ${last.s?.toFixed(2)}`
    + ` · 52w high ${last.h52?.toFixed(2)} (${gap}% above close)`
    + (d.target ? ` · <b>profit target ${d.target.price.toFixed(2)}</b> (+${d.target.pct}% on buy)` : '') +
    (d.last_bullish_cross ? ` · last bullish cross <b>${d.last_bullish_cross}</b>` : '') + ` · data: ${esc(d.source)}`;
  $('#tvLegend').innerHTML = `<span><i style="background:var(--series-1)"></i>Close</span><span><i style="background:var(--series-2)"></i>SMA ${d.fast}</span>` +
    `<span><i style="background:var(--series-3)"></i>SMA ${d.slow}</span><span><i class="dash"></i>52-week high${d.sells_at_52w_high ? ' (sell level)' : ''}</span>` +
    (d.target ? '<span><i style="border-top:2px dotted var(--good);height:0;background:none"></i>Profit target (sell level)</span>' : '') +
    `<span>● bullish cross</span><span>▲ algo buy · ▼ algo sell</span>`;
  tvChart($('#tvChart'), d);
  const s = d.signal_at_entry;
  $('#tvSigWhen').textContent = s ? `cross evaluated on ${s.signal_date} candle → ${s.action}` : '';
  $('#tvChecksSig').innerHTML = checksList(s?.checks);
  $('#tvNowWhen').textContent = `${d.checks_now.date} close · ${d.checks_now.verified ? 'would BUY now' : 'would not buy now'}`;
  $('#tvChecksNow').innerHTML = checksList(d.checks_now.checks);
  $('#tvTrades').innerHTML = !d.trades.length ? '<div class="empty">The algo has not traded this stock.</div>' :
    `<table><tr><th>Time</th><th>Mode</th><th>Side</th><th class="n">Qty</th><th class="n">Price</th><th class="n">P&amp;L</th><th>Reason</th></tr>` +
    d.trades.map(t => `<tr><td>${esc(t.ts.slice(0, 16).replace('T', ' '))}</td><td>${esc(t.mode)}</td>
      <td>${pillFor(t.side === 'BUY' ? 'BUY' : 'SELL')}</td><td class="n">${t.qty}</td><td class="n">${t.fill_price.toFixed(2)}</td>
      <td class="n ${cls(t.pnl)}">${t.pnl == null ? '' : inr(t.pnl)}</td><td class="muted">${esc(t.reason)}</td></tr>`).join('') + '</table>';
}

function tvChart(el, d) {
  const C = d.candles, W = el.clientWidth || 900, H = el.clientHeight || 380, m = { l: 58, r: 16, t: 14, b: 26 };
  const vals = C.flatMap(c => [c.c, c.f, c.s, c.h52]).filter(v => v != null);
  d.trades.forEach(t => vals.push(t.fill_price));
  if (d.target) vals.push(d.target.price);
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
    const nearRight = x > W - 80;  // keep the label inside the chart
    return `<polygon points="${pts}" fill="var(--text-primary)" stroke="var(--surface-1)" stroke-width="1.5"/>`
      + `<text x="${nearRight ? x + 8 : x}" y="${up ? y + 27 : y - 19}" text-anchor="${nearRight ? 'end' : 'middle'}"`
      + ` style="fill:var(--text-primary);font-weight:600">${up ? 'BUY' : 'SELL'} ${t.fill_price.toFixed(0)}</text>`;
  }).join('');
  const lastI = C.length - 1, l = C[lastI];
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(d.symbol)} price with SMA ${d.fast} and SMA ${d.slow}"><g class="grid">${grid}</g>
    <path d="${path('h52')}" fill="none" stroke="var(--text-secondary)" stroke-width="1.5" stroke-dasharray="5 4"/>
    <text x="${W - m.r}" y="${Y(l.h52) - 6}" text-anchor="end">52w high ${l.h52.toFixed(0)}</text>
    ${d.target ? `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(d.target.price)}" y2="${Y(d.target.price)}" stroke="var(--good)" stroke-width="1.5" stroke-dasharray="2 3"/>
    <text x="${m.l + 6}" y="${Y(d.target.price) - 6}" style="fill:var(--good)">+${d.target.pct}% target ${d.target.price.toFixed(0)}</text>` : ''}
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

// ---------- Settings tab
const NUMS = ['starting_capital', 'max_positions', 'max_orders_per_day', 'max_order_value', 'fast_sma', 'slow_sma', 'target_large', 'target_mid', 'target_small', 'high_52w_check_minutes'];
const fmtV = v => v == null || v === false ? 'off' : v === true ? 'on' : Array.isArray(v) ? (v.length ? v.join(', ') : 'none') : typeof v === 'number' ? v.toLocaleString('en-IN') : esc(v);

function show52Times() {
  const n = Number($('#setForm').elements.high_52w_check_minutes.value);
  $('#set52wTimes').textContent = n >= 5 ? `Checks at ${times52(n)}` : n ? 'At least 5' : 'Off: sold only at the targets above';
}

async function loadSettings() {
  const d = await get('/api/settings');
  if (d.error) { $('#setNotes').innerHTML = `<div class="msg e">${esc(d.error)}</div>`; return; }
  SET.data = d; SET.tags = d.values.protected_symbols.slice(); SET.dirty = false;
  const f = $('#setForm');
  NUMS.forEach(k => { f.elements[k].value = d.values[k] ?? ''; f.elements[k].classList.remove('bad'); });
  show52Times();
  // Stop-loss: the "No stop-loss" tick-box switches it off (saved as null) and greys out the number
  f.elements.stop_loss_pct.value = d.values.stop_loss_pct ?? '';
  $('#setNoStop').checked = d.values.stop_loss_pct == null;
  f.elements.stop_loss_pct.disabled = d.values.stop_loss_pct == null;
  $('#idxBox').innerHTML = Object.entries(d.index_options).map(([k, label]) => {
    const base = k === d.base_index, n = (d.index_symbols[k] || []).length;
    return `<label class="flag"><span><span class="t">${esc(label)}</span><div class="d">${n ? n + ' stocks' : 'list not downloaded yet'}${base ? ' · default, always on' : k === 'NIFTY100' ? ' · = Nifty 50 + Next 50' : ''}</div></span>
      <span class="sw"><input type="checkbox" name="idx" value="${esc(k)}" ${d.values.indices.includes(k) || base ? 'checked' : ''} ${base ? 'disabled' : ''} aria-label="Scan ${esc(label)}"><i></i></span></label>`;
  }).join('');
  uniCount();
  $('#flagBox').innerHTML = Object.entries(d.flags).map(([f, x]) =>
    `<label class="flag"><span><span class="t">${esc(x.label)}</span><div class="d">${f === 'training_model' ? (d.values[f] ? 'Shown next to Setup & help' : 'Hidden') : d.values[f] ? 'Editable on this tab' : '🔒 Locked'}</div></span>
      <span class="sw"><input type="checkbox" data-flag="${esc(f)}" ${d.values[f] ? 'checked' : ''} aria-label="${f === 'training_model' ? 'Show the' : 'Allow editing'} ${esc(x.label)}"><i></i></span></label>`).join('');
  $('#flagBox').querySelectorAll('input[data-flag]').forEach(i => i.onchange = () => toggleFlag(i));
  applyLocks();
  renderTags();
  loadReset();
  const a = d.account;
  $('#setAcct').textContent = a.capital == null ? 'No trades yet' : `cash ${inr(a.cash)} · invested ${inr(a.invested)}`;
  $('#setMode').innerHTML = d.mode === 'live'
    ? `<span class="badge"><span class="dot r"></span>LIVE${d.live_enabled ? '' : ' (monitor only)'} — changes affect real money</span>`
    : '<span class="badge"><span class="dot y"></span>PAPER — no real money</span>';
  $('#setFile').textContent = `Saved in ${d.file} · changes apply at the next scan (within 5 minutes) · paper/live mode is not changed here.`;
  $('#setNotes').innerHTML = d.notes.map(n => `<div class="msg w">${esc(n)}</div>`).join('');
  $('#setReviewBody').innerHTML = 'Edit any setting above, then click <b>Review changes</b>. Nothing is saved until you confirm.';
}

function uniCount() {
  const d = SET.data; if (!d) return;
  const on = [...$('#setForm').querySelectorAll('input[name=idx]')].filter(x => x.checked).map(x => x.value);
  const all = new Set(on.flatMap(k => d.index_symbols[k] || []));
  const prot = SET.tags.filter(s => all.has(s)).length;
  $('#uniCount').textContent = `${all.size - prot} stocks to scan` + (prot ? ` (${prot} protected removed)` : '');
}
function applyLocks() {
  const v = SET.data.values;
  document.querySelectorAll('#settings [data-group]').forEach(el => {
    const locked = !v[el.dataset.group];
    el.classList.toggle('locked', locked);
    el.querySelectorAll('input:not([data-flag])').forEach(i => { if (!(i.name === 'idx' && i.value === SET.data.base_index)) i.disabled = locked; });
    el.querySelectorAll('.tag button').forEach(b => b.disabled = locked);
    const lk = el.querySelector('.lock'); if (lk) lk.textContent = locked ? '🔒 locked by feature flag' : '';
  });
}
async function toggleFlag(input) {
  if (SET.dirty) { input.checked = !input.checked; toast('Save or undo your other edits first, then change feature flags.'); return; }
  input.disabled = true;
  const values = { ...SET.data.values, [input.dataset.flag]: input.checked };
  const r = await postJson('/api/settings', { values, confirmed: true });
  if (r.saved) { toast('✓ ' + (r.summary || 'Saved')); await loadSettings(); loadState(); }
  else { input.checked = !input.checked; input.disabled = false; toast('⚠ ' + (r.errors || ['Not saved']).join('\n')); }
}
async function loadReset() {
  const r = await get('/api/reset'), box = $('#resetBody');
  if (r.error) { box.innerHTML = `<div class="msg e">${esc(r.error)}</div>`; return; }
  $('#resetLock').textContent = r.flag ? '' : '🔒 locked by feature flag';
  $('#resetCard').classList.toggle('locked', !r.flag);
  const c = r.counts, n = c.positions + c.orders + c.signals + c.equity + c.events;
  const reports = r.reports ? ` · <b>${r.reports}</b> weekly reports` : '';
  box.innerHTML = `<div>Will archive: <b>${c.orders}</b> orders · <b>${c.positions}</b> open positions · <b>${c.signals}</b> signals`
    + ` · <b>${c.equity}</b> equity points · <b>${c.events}</b> log lines${reports}. Cash goes from ${inr(r.cash)} to ${inr(r.starting_capital)}.</div>`
    + (r.mode === 'live' ? '<div class="msg w">LIVE mode: this only resets the algo\'s own records. Shares in your Kite account are not sold or touched.</div>' : '')
    + r.blockers.map(b => `<div class="msg e">${esc(b)}</div>`).join('')
    + `<div class="reset-row"><label>Type <b>RESET</b> <input id="resetTxt" autocomplete="off" ${r.allowed ? '' : 'disabled'} aria-label="Type RESET to confirm"></label>
       <button type="button" class="danger" id="resetGo" disabled>Reset app and start fresh</button></div>`;
  const t = $('#resetTxt'), go = $('#resetGo');
  t.oninput = () => { go.disabled = !(r.allowed && t.value.trim().toUpperCase() === 'RESET'); };
  go.onclick = async () => {
    if (!confirm(`Archive ${n} rows and start fresh with ${inr(r.starting_capital)}? Trading will be paused.`)) return;
    go.disabled = true; go.textContent = 'Resetting…';
    const x = await postJson('/api/reset', { confirm_text: t.value });
    if (x.ok) { toast('✓ ' + x.message); await loadSettings(); loadState(); }
    else { toast('⚠ ' + (x.errors || ['Reset failed']).join('\n')); go.textContent = 'Reset app and start fresh'; go.disabled = false; }
  };
}
function renderTags() {
  const held = SET.data?.account.held || [];
  $('#tagBox').querySelectorAll('.tag').forEach(t => t.remove());
  const inp = $('#tagIn');
  SET.tags.forEach((s, i) => {
    const t = document.createElement('span');
    t.className = 'tag' + (held.includes(s) ? ' held' : '');
    t.title = held.includes(s) ? 'The algo currently holds this stock' : '';
    t.innerHTML = `${esc(s)}<button type="button" aria-label="Remove ${esc(s)}">×</button>`;
    t.querySelector('button').onclick = () => { SET.tags.splice(i, 1); markDirty(); renderTags(); };
    $('#tagBox').insertBefore(t, inp);
  });
  if (SET.data) { applyLocks(); uniCount(); }
}
function addTags(text) {
  text.toUpperCase().split(/[\s,]+/).filter(Boolean).forEach(s => { if (!SET.tags.includes(s)) SET.tags.push(s); });
  markDirty(); renderTags();
}
function markDirty() { SET.dirty = true; $('#setReviewBody').innerHTML = 'You have unsaved edits. Click <b>Review changes</b>.'; }
$('#tagIn').addEventListener('keydown', e => {
  if ((e.key === 'Enter' || e.key === ',' || e.key === ' ') && e.target.value.trim()) { e.preventDefault(); addTags(e.target.value); e.target.value = ''; }
  else if (e.key === 'Enter') e.preventDefault();
  else if (e.key === 'Backspace' && !e.target.value && SET.tags.length) { SET.tags.pop(); markDirty(); renderTags(); }
});
$('#tagIn').addEventListener('blur', e => { if (e.target.value.trim()) { addTags(e.target.value); e.target.value = ''; } });
$('#tagBox').onclick = e => { if (e.target.id === 'tagBox') $('#tagIn').focus(); };
$('#setForm').addEventListener('input', e => {
  if (e.target.closest('#setReviewBody')) return;  // the confirm checkboxes / CONFIRM box are not setting edits
  if (e.target.id !== 'tagIn') markDirty(); if (e.target.name === 'idx') uniCount();
  if (e.target.name === 'high_52w_check_minutes') show52Times();
});
$('#setReset').onclick = () => loadSettings();
$('#setNoStop').addEventListener('change', () => {
  const sl = $('#setForm').elements.stop_loss_pct;
  sl.disabled = $('#setNoStop').checked;
  if (!sl.disabled && sl.value === '') sl.focus();
});

function formValues() {
  const f = $('#setForm'), v = { ...SET.data.values, protected_symbols: SET.tags.slice() };
  NUMS.forEach(k => v[k] = f.elements[k].value === '' ? null : Number(f.elements[k].value));
  const sl = f.elements.stop_loss_pct;
  v.stop_loss_pct = $('#setNoStop').checked || sl.value === '' ? null : Number(sl.value);
  v.indices = [...f.querySelectorAll('input[name=idx]')].filter(x => x.checked).map(x => x.value);
  return v;
}
const postJson = (u, body) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(r => r.json());

$('#setForm').onsubmit = async e => {
  e.preventDefault();
  const pending = $('#tagIn').value.trim(); if (pending) { addTags(pending); $('#tagIn').value = ''; }
  const values = formValues(), btn = $('#setReview');
  btn.disabled = true;
  try { renderReview(await postJson('/api/settings/check', { values }), values); } finally { btn.disabled = false; }
};

function renderReview(r, values) {
  const box = $('#setReviewBody');
  const errs = r.errors || [], warns = r.warnings || [], conf = r.confirm || [], ch = r.changes || [];
  let h = '';
  if (ch.length) h += '<table><tr><th>Setting</th><th>Now</th><th>New</th></tr>' + ch.map(c =>
    `<tr><td><b>${esc(c.label)}</b>${c.note ? `<div class="muted">${esc(c.note)}</div>` : ''}</td><td>${fmtV(c.from)}</td><td><b>${fmtV(c.to)}</b></td></tr>`).join('') + '</table>';
  else if (!errs.length) h += '<div class="msg ok">Nothing changed.</div>';
  h += errs.map(x => `<div class="msg e">❌ ${esc(x)}</div>`).join('');
  h += warns.map(x => `<div class="msg w">⚠️ ${esc(x)}</div>`).join('');
  if (!errs.length && ch.length) {
    h += conf.map((x, i) => `<div class="msg c"><label><input type="checkbox" class="cf" data-i="${i}"> <span>${esc(x)} <b>I understand.</b></span></label></div>`).join('');
    if (r.live && conf.length) h += '<div class="msg c">LIVE mode — type <b>CONFIRM</b> to save: <input type="text" id="cfText" autocomplete="off"></div>';
    h += '<div class="actions" style="margin-top:10px"><button type="button" class="primary" id="setSave">Save settings</button></div>';
  }
  box.innerHTML = h;
  const save = $('#setSave'); if (!save) return;
  const sync = () => { save.disabled = [...box.querySelectorAll('.cf')].some(c => !c.checked) || (r.live && conf.length && ($('#cfText')?.value.trim().toUpperCase() !== 'CONFIRM')); };
  box.querySelectorAll('.cf').forEach(c => c.onchange = sync); $('#cfText')?.addEventListener('input', sync); sync();
  $('#cfText')?.addEventListener('keydown', e => {  // Enter would submit the form and re-run the review
    if (e.key === 'Enter') { e.preventDefault(); sync(); if (!save.disabled) save.click(); }
  });
  save.onclick = async () => {
    save.disabled = true;
    const res = await postJson('/api/settings', { values, confirmed: conf.length > 0, confirm_text: $('#cfText')?.value || '' });
    if (res.saved) {
      toast('✓ ' + res.message); await loadSettings();
      const stratChanged = (res.changes || []).some(c => c.key === 'fast_sma' || c.key === 'slow_sma' || c.key === 'indices');
      $('#setReviewBody').innerHTML = `<div class="msg ok">✓ Saved: ${esc(res.summary)}</div>` +
        (stratChanged ? '<div class="msg w">The Test run results are from the old settings. <button type="button" id="setBt">Re-run test run now</button></div>' : '');
      $('#setBt')?.addEventListener('click', ev => { toast('Test run started — this can take a few minutes…', 8000); act(ev.target, '/api/backtest/run', 'Running test…'); });
      loadState();
    } else renderReview(res, values);
  };
}
