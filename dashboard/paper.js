// Read-only view of a second app running in paper mode on this computer (the strategy project, port 5008),
// for the Test run -> Paper trial tab. Only GET requests to 127.0.0.1 are ever sent, and nothing here
// reads or changes this app's own trades or settings.
const http = require('node:http');

function getJson(port, path, { timeout = 4000, max = 5_000_000 } = {}) {
  return new Promise((resolve, reject) => {
    const r = http.get({ host: '127.0.0.1', port, path }, res => {
      let b = '';
      res.setEncoding('utf8');
      res.on('data', d => { b += d; if (b.length > max) r.destroy(new Error('answer too large')); });
      res.on('error', reject);
      res.on('end', () => {
        if (res.statusCode !== 200) return reject(new Error('answered ' + res.statusCode));
        try { resolve(JSON.parse(b)); } catch { reject(new Error('did not answer with data')); }
      });
    });
    const timer = setTimeout(() => r.destroy(new Error('took too long to answer')), timeout);
    r.on('close', () => clearTimeout(timer));
    r.on('error', reject);
  });
}

// { ok: true, ...what the tab shows } or { ok: false, port, error }
async function paperView(port, ownPort) {
  const fail = error => ({ ok: false, port, error });
  if (port === ownPort) return fail('The paper app\'s port is this app\'s own port. Set PAPER_PORT to the paper app\'s port.');
  try {
    const s = await getJson(port, '/api/state');
    if (!s || !s.config || !s.kpi) return fail(`The program on port ${port} is not a Kite algo app.`);
    // Never show real trades as a paper trial
    if (s.config.mode !== 'paper') return fail(`The app on port ${port} is not in paper mode, so it is not shown here.`);
    const [orders, equity, events] = await Promise.all(['/api/orders', '/api/equity', '/api/events'].map(p => getJson(port, p)));
    const c = s.config, st = c.strategy || {};
    return {
      ok: true, port, version: s.version, paused: s.paused, kpi: s.kpi, positions: s.positions,
      lastScan: s.meta?.last_cycle || null, stocks: s.meta?.universe_size || null,
      config: { max_positions: c.max_positions, exit: { profit_target_pct: c.exit?.profit_target_pct, sell_at_52w_high: c.exit?.sell_at_52w_high !== false },
                stop_loss_pct: c.execution?.stop_loss_pct ?? null,
                strategy: { name: st.name || 'sma_crossover', fast_sma: st.fast_sma, slow_sma: st.slow_sma, momentum: st.momentum } },
      orders: orders.slice(0, 100), equity: equity.map(e => ({ ts: e.ts, equity: e.equity, capital: e.capital ?? null })), events: events.slice(0, 15),
    };
  } catch (e) {
    return fail(e.code === 'ECONNREFUSED' ? `No paper app is running on port ${port}.` : `The paper app on port ${port} ${e.message}.`);
  }
}
module.exports = { paperView };
