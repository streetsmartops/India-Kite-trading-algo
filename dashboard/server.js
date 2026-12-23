// Local dashboard server for the Kite SMA algo (India). Zero npm dependencies (uses node:sqlite).
// Binds to 127.0.0.1 only.  Start:  node dashboard/server.js   ->  http://localhost:5006
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { DatabaseSync } = require('node:sqlite');
const { paperView } = require('./paper');
const { trainingView, gain } = require('./training');

const ROOT = path.resolve(__dirname, '..');
const DATA = path.join(ROOT, 'data');
const DB = path.join(DATA, 'algo.db');
const WIN = process.platform === 'win32';
const PY = WIN ? path.join(ROOT, '.venv', 'Scripts', 'python.exe') : path.join(ROOT, '.venv', 'bin', 'python');
const PY_ENV = { ...process.env, PYTHONUTF8: '1' };  // settings/.env are UTF-8 (₹); Windows defaults to cp1252
const PORT = Number(process.env.PORT || 5006);
const PAPER_PORT = Number(process.env.PAPER_PORT || 5008);  // the paper-trading app shown on Test run -> Paper trial
const MODEL_DIR = path.resolve(process.env.SIGNAL_MODEL_DIR || path.join(ROOT, '..', 'India-Kite-Signal-Model'));  // Training Model tab
const PUB = path.join(__dirname, 'public');

// settings.json = your private settings; config.json = legacy name; template as last resort
const cfg = () => {
  const f = ['settings.json', 'config.json', 'settings.template.json'].map(n => path.join(ROOT, n)).find(fs.existsSync);
  return JSON.parse(fs.readFileSync(f, 'utf8'));
};
function q(sql, ...args) {
  if (!fs.existsSync(DB)) return [];
  const db = new DatabaseSync(DB);
  try { return db.prepare(sql).all(...args); } finally { db.close(); }
}
const meta = () => Object.fromEntries(q('SELECT key, value FROM meta').map(r => [r.key, r.value]));

function istNow() { return new Date(Date.now() + (330 + new Date().getTimezoneOffset()) * 60000); }
function marketStatus() {
  const n = istNow(), d = n.getDay(), m = n.getHours() * 60 + n.getMinutes();
  let hol = [];
  try { hol = JSON.parse(fs.readFileSync(path.join(DATA, 'holidays.json'), 'utf8')); } catch {}
  const iso = `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}-${String(n.getDate()).padStart(2, '0')}`;
  const tradingDay = d >= 1 && d <= 5 && !hol.includes(iso);
  return { tradingDay, open: tradingDay && m >= 555 && m <= 930, ist: `${iso} ${String(n.getHours()).padStart(2, '0')}:${String(n.getMinutes()).padStart(2, '0')}` };
}
// The last trading day that should have an evening result by now. Its second run is at 20:15 IST.
function lastFinishedDay() {
  const n = istNow();
  let hol = [];
  try { hol = JSON.parse(fs.readFileSync(path.join(DATA, 'holidays.json'), 'utf8')); } catch {}
  if (n.getHours() < 21) n.setDate(n.getDate() - 1);
  for (let i = 0; i < 15; i++, n.setDate(n.getDate() - 1)) {
    const iso = `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}-${String(n.getDate()).padStart(2, '0')}`;
    if (n.getDay() % 6 && !hol.includes(iso)) return iso;
  }
  return '';
}
function tokenStatus() {
  try {
    const t = JSON.parse(fs.readFileSync(path.join(DATA, 'kite_token.json'), 'utf8'));
    const n = istNow();
    const today = `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}-${String(n.getDate()).padStart(2, '0')}`;
    return { loggedIn: t.date === today || n.getHours() < 6, user: t.user_id, date: t.date };
  } catch { return { loggedIn: false }; }
}
function envHasKey() {
  if (process.env.KITE_API_KEY) return true;  // set as an environment variable instead of .env
  try { return /^\s*(export\s+)?KITE_API_KEY\s*=\s*["']?[^\s"']+/m.test(fs.readFileSync(path.join(ROOT, '.env'), 'utf8')); } catch { return false; }
}

let running = null;
function runPy(args) {
  return new Promise((resolve) => {
    if (running) return resolve({ ok: false, out: 'Another engine command is running: ' + running });
    running = args.join(' ');
    const p = spawn(PY, ['-W', 'ignore', '-m', 'engine.cli', ...args], { cwd: ROOT, env: PY_ENV });
    let out = '';
    p.stdout.on('data', d => out += d); p.stderr.on('data', d => out += d);
    p.on('close', code => { running = null; resolve({ ok: code === 0, out: out.slice(-4000) }); });
  });
}

function runPyFree(args) {  // read-only commands that may run alongside a scan
  return new Promise((resolve) => {
    const p = spawn(PY, ['-W', 'ignore', '-m', 'engine.cli', ...args], { cwd: ROOT, env: PY_ENV });
    let out = '';
    p.stdout.on('data', d => out += d); p.stderr.on('data', d => out += d);
    p.on('close', code => resolve({ ok: code === 0, out }));
  });
}

function runPyIn(args, input) {  // engine command that reads JSON on stdin (settings)
  return new Promise((resolve) => {
    const p = spawn(PY, ['-W', 'ignore', '-m', 'engine.cli', ...args], { cwd: ROOT, env: PY_ENV });
    let out = '';
    p.stdout.on('data', d => out += d); p.stderr.on('data', d => out += d);
    p.on('close', code => resolve({ ok: code === 0, out }));
    p.stdin.end(input);
  });
}
let exiting = false;  // "Exit today's trades" may run alongside a scan, but only once at a time
const lastJson = out => JSON.parse(out.trim().split('\n').pop());
function readBody(req, max = 20000) {
  return new Promise((resolve, reject) => {
    let b = '';
    req.on('data', d => { b += d; if (b.length > max) { reject(new Error('body too large')); req.destroy(); } });
    req.on('end', () => resolve(b));
  });
}

function state() {
  const m = meta(), c = cfg();
  const pos = q('SELECT * FROM positions ORDER BY entry_date');
  const cash = Number(m.cash || c.starting_capital);
  const mv = pos.reduce((s, p) => s + p.qty * (p.last_price || p.avg_price), 0);
  const invested = pos.reduce((s, p) => s + p.qty * p.avg_price, 0);
  const realized = q("SELECT COALESCE(SUM(pnl),0) v FROM orders WHERE side='SELL' AND status='COMPLETE'")[0]?.v || 0;
  const sells = q("SELECT pnl FROM orders WHERE side='SELL' AND status='COMPLETE'");
  const start = Number(m.starting_capital || c.starting_capital);
  const prot = new Set((c.protected_symbols || []).map(s => String(s).trim().toUpperCase()));
  const sellable = pos.filter(p => !prot.has(String(p.symbol).toUpperCase())).length;
  let version = '';
  try { version = fs.readFileSync(path.join(ROOT, 'VERSION'), 'utf8').trim(); } catch {}
  return {
    version, config: c, meta: m, market: marketStatus(), kite: { ...tokenStatus(), apiKeyConfigured: envHasKey() },
    // N on the kill-switch buttons: positions that would be sold (protected stocks are never sold)
    exitToday: { count: sellable, running: exiting },
    exitAll: { count: sellable, running: exiting },
    paused: fs.existsSync(path.join(DATA, 'PAUSED')), busy: running,
    kpi: { start, cash, invested, marketValue: mv, equity: cash + mv, unrealized: mv - invested, realized,
           returnPct: ((cash + mv) / start - 1) * 100, openPositions: pos.length,
           closedTrades: sells.length, winRate: sells.length ? sells.filter(s => s.pnl > 0).length / sells.length * 100 : null },
    positions: pos,
  };
}

function send(res, code, body, type = 'application/json') {
  res.writeHead(code, { 'Content-Type': type, 'Cache-Control': 'no-store' });
  res.end(type === 'application/json' ? JSON.stringify(body) : body);
}
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json' };

http.createServer(async (req, res) => {
  const u = new URL(req.url, `http://${req.headers.host}`);
  const p = u.pathname;
  try {
    if (req.method === 'POST' && req.headers.origin && !/^http:\/\/(localhost|127\.0\.0\.1):/.test(req.headers.origin))
      return send(res, 403, { error: 'forbidden' });
    // Only answer requests addressed to this machine (blocks DNS-rebinding tricks from web pages)
    if (!/^(localhost|127\.0\.0\.1)(:\d+)?$/.test(req.headers.host || '')) return send(res, 403, { error: 'forbidden host' });
    if (p === '/api/settings' && req.method === 'GET') {
      const r = await runPyFree(['settings-get']);
      try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { error: r.out.slice(-500) }); }
    }
    if ((p === '/api/settings' || p === '/api/settings/check') && req.method === 'POST') {
      if (!/^application\/json/.test(req.headers['content-type'] || '')) return send(res, 415, { error: 'JSON only' });
      let body;
      try { body = JSON.parse(await readBody(req)); } catch { return send(res, 400, { error: 'bad JSON' }); }
      const r = await runPyIn([p === '/api/settings' ? 'settings-set' : 'settings-check'], JSON.stringify(body));
      try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { ok: false, errors: [r.out.slice(-500)] }); }
    }
    if (p === '/api/reset' && req.method === 'GET') {
      const r = await runPyFree(['reset-preview']);
      try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { error: r.out.slice(-500) }); }
    }
    if (p === '/api/reset' && req.method === 'POST') {
      if (!/^application\/json/.test(req.headers['content-type'] || '')) return send(res, 415, { error: 'JSON only' });
      let body;
      try { body = JSON.parse(await readBody(req)); } catch { return send(res, 400, { error: 'bad JSON' }); }
      const r = await runPyIn(['reset'], JSON.stringify({ confirm_text: String(body.confirm_text || '') }));
      try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { ok: false, errors: [r.out.slice(-500)] }); }
    }
    if (p === '/api/protected' && req.method === 'GET') {  // read-only: your protected stocks from Kite holdings
      const r = await runPyFree(['protected']);
      try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { error: r.out.slice(-500) }); }
    }
    if (p === '/api/protected/since' && req.method === 'POST') {
      if (!/^application\/json/.test(req.headers['content-type'] || '')) return send(res, 415, { error: 'JSON only' });
      let body;
      try { body = JSON.parse(await readBody(req)); } catch { return send(res, 400, { error: 'bad JSON' }); }
      const r = await runPyIn(['protected-since'], JSON.stringify({ symbol: String(body.symbol || ''), date: String(body.date || '') }));
      try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { ok: false, errors: [r.out.slice(-500)] }); }
    }
    if (p === '/api/square-off') {  // sell one position, picked on Positions -> Open positions
      const symOk = s => /^[A-Z0-9&_-]{1,30}$/.test(s);
      if (req.method === 'GET') {
        const sym = u.searchParams.get('symbol') || '';
        if (!symOk(sym)) return send(res, 400, { error: 'bad symbol' });
        const r = await runPyFree(['square-off-preview', sym]);
        try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { error: r.out.slice(-500) }); }
      }
      if (req.method !== 'POST') return send(res, 405, { error: 'GET or POST only' });
      if (!/^application\/json/.test(req.headers['content-type'] || '')) return send(res, 415, { error: 'JSON only' });
      let body;
      try { body = JSON.parse(await readBody(req)); } catch { return send(res, 400, { error: 'bad JSON' }); }
      if (!symOk(String(body.symbol || ''))) return send(res, 400, { ok: false, errors: ['bad symbol'] });
      if (exiting) return send(res, 409, { ok: false, errors: ['Another exit is already running. Try again when it ends.'] });
      exiting = true;
      try {
        const r = await runPyIn(['square-off', body.symbol], JSON.stringify({ confirmed: body.confirmed === true }));
        try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { ok: false, errors: [r.out.slice(-500)] }); }
      } finally { exiting = false; }
    }
    const exitCmd = { '/api/exit-today': 'exit-today', '/api/exit-all': 'exit-all' }[p];  // same rules; "all" also sells older positions
    if (exitCmd && req.method === 'GET') {
      const r = await runPyFree([exitCmd + '-preview']);
      try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { error: r.out.slice(-500) }); }
    }
    if (exitCmd && req.method === 'POST') {
      if (!/^application\/json/.test(req.headers['content-type'] || '')) return send(res, 415, { error: 'JSON only' });
      let body;
      try { body = JSON.parse(await readBody(req)); } catch { return send(res, 400, { error: 'bad JSON' }); }
      if (exiting) return send(res, 409, { ok: false, errors: ['An exit is already running.'] });
      exiting = true;
      try {
        const r = await runPyIn([exitCmd], JSON.stringify({ confirm_text: String(body.confirm_text || '') }));
        try { return send(res, 200, lastJson(r.out)); } catch { return send(res, 500, { ok: false, errors: [r.out.slice(-500)] }); }
      } finally { exiting = false; }
    }
    if (req.method === 'POST' && p === '/api/backtest/run') return send(res, 200, await runPy(['backtest', '3']));
    if (p === '/api/state') return send(res, 200, state());
    if (p === '/api/equity') return send(res, 200, q('SELECT * FROM equity ORDER BY ts'));
    if (p === '/api/orders') return send(res, 200, q('SELECT * FROM orders ORDER BY id DESC LIMIT 300'));
    if (p === '/api/signals') return send(res, 200, q('SELECT * FROM signals ORDER BY id DESC LIMIT 300'));
    if (p === '/api/events') return send(res, 200, q('SELECT * FROM events ORDER BY id DESC LIMIT 200'));
    if (p === '/api/paper' && req.method === 'GET') return send(res, 200, await paperView(PAPER_PORT, PORT));  // view only
    if (p === '/api/training' && req.method === 'GET') {  // view only; nothing is read while the flag is off
      if (cfg().features?.training_model !== true) return send(res, 200, { ok: false, off: true, error: 'The Training Model tab is switched off in Settings.' });
      const t = trainingView(MODEL_DIR, lastFinishedDay()), a = t.account;
      if (a) {  // this app and the paper trial over the same days
        const paper = await paperView(PAPER_PORT, PORT);
        t.compare = { own: { live: cfg().mode === 'live', ...gain(q('SELECT ts, equity, capital FROM equity ORDER BY ts'), a.start, a.as_of) },
                      paper: paper.ok ? { ...gain(paper.equity, a.start, a.as_of) } : null };
      }
      return send(res, 200, t);
    }
    if (p === '/api/backtest') {
      const f = path.join(DATA, 'backtest.json');
      return send(res, 200, fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null);
    }
    if (p === '/api/reports') {
      const files = fs.readdirSync(path.join(DATA, 'reports')).filter(f => f.endsWith('.json')).sort().reverse();
      return send(res, 200, files.map(f => {
        const d = JSON.parse(fs.readFileSync(path.join(DATA, 'reports', f), 'utf8'));
        return { file: f.replace('.json', '.html'), week: d.week, from: d.from, to: d.to, equity: d.equity_end, ret: d.week_return_pct, mode: d.mode };
      }));
    }
    if (p.startsWith('/reports/')) {
      const f = path.join(DATA, 'reports', path.basename(p));
      return fs.existsSync(f) ? send(res, 200, fs.readFileSync(f), 'text/html; charset=utf-8') : send(res, 404, 'not found', 'text/plain');
    }
    if (req.method === 'POST' && p === '/api/scan') {
      // In live mode a manual scan still respects the entry time window (no --force).
      return send(res, 200, await runPy(cfg().mode === 'live' ? ['scan'] : ['scan', '--force']));
    }
    if (p === '/api/tv/list') {
      const pos = q('SELECT symbol FROM positions').map(r => r.symbol);
      const traded = q("SELECT symbol, MAX(ts) ts FROM orders WHERE status='COMPLETE' GROUP BY symbol ORDER BY ts DESC").map(r => r.symbol);
      const sig = q(`SELECT s.symbol, s.action, s.verified, s.signal_date, s.checks FROM signals s
                     JOIN (SELECT symbol, MAX(id) id FROM signals GROUP BY symbol) m ON m.id = s.id ORDER BY s.id DESC`);
      return send(res, 200, { positions: pos, traded, signals: sig.map(s => {
        const ch = JSON.parse(s.checks || '[]');
        return { symbol: s.symbol, action: s.action, verified: !!s.verified, date: s.signal_date, passed: ch.filter(c => c.pass).length, total: ch.length };
      }) });
    }
    if (p === '/api/chart') {
      const sym = (u.searchParams.get('symbol') || '').toUpperCase();
      if (!/^[A-Z0-9&_-]{1,20}$/.test(sym)) return send(res, 400, { error: 'bad symbol' });
      const r = await runPyFree(['chart', sym]);
      try { return send(res, 200, JSON.parse(r.out.trim().split('\n').pop())); } catch { return send(res, 500, { error: r.out.slice(-500) }); }
    }
    if (p === '/api/kite/check') {
      const r = await runPy(['kite-check', '--json']);
      try { return send(res, 200, JSON.parse(r.out.trim().split('\n').pop())); } catch { return send(res, 500, { ok: false, error: r.out }); }
    }
    if (req.method === 'POST' && p === '/api/report') return send(res, 200, await runPy(['report']));
    if (req.method === 'POST' && p === '/api/pause') return send(res, 200, await runPy(['pause']));
    if (req.method === 'POST' && p === '/api/resume') return send(res, 200, await runPy(['resume']));
    if (p === '/api/kite/login') {
      const r = await runPy(['login-url']);
      if (!r.ok) return send(res, 400, '<p>Add KITE_API_KEY / KITE_API_SECRET to .env first.</p>', 'text/html');
      res.writeHead(302, { Location: r.out.trim().split('\n').pop() }); return res.end();
    }
    if (p === '/api/kite/callback') {
      const tok = u.searchParams.get('request_token');
      if (!tok || !/^[A-Za-z0-9]+$/.test(tok)) return send(res, 400, 'missing request_token', 'text/plain');
      const r = await runPy(['exchange-token', tok]);
      res.writeHead(302, { Location: '/?kite=' + (r.ok ? 'ok' : 'fail') }); return res.end();
    }
    const f = path.join(PUB, p === '/' ? 'index.html' : path.normalize(p).replace(/^(\.\.[/\\])+/, ''));
    if (!f.startsWith(PUB) || !fs.existsSync(f)) return send(res, 404, 'not found', 'text/plain');
    return send(res, 200, fs.readFileSync(f), MIME[path.extname(f)] || 'application/octet-stream');
  } catch (e) { return send(res, 500, { error: String(e) }); }
}).listen(PORT, '127.0.0.1', () => console.log(`Kite SMA Algo (India) dashboard → http://localhost:${PORT}`));
